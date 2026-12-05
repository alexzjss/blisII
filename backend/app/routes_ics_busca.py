from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from . import agent
from .db import get_db
from .models import Company, Contract, Document, Publication, Question, Supplier, User
from .routes_contratos import get_contract
from .routes_datas_alertas import active_dates, alert_configs, deadline_origin, effective_config, notice_deadline
from .routes_recursos import _current_publications, _format_rule_value, _today
from .security import (
    archived_document_ids,
    assigned_company_ids,
    exclude_archived_sources,
    get_current_user,
)

router = APIRouter()

_ICS_DISCLAIMER = "Gerado pelo Klauz — não constitui parecer jurídico"


def _ics_escape(value: str) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\\", "\\\\")
    text = text.replace(";", "\\;")
    text = text.replace(",", "\\,")
    text = text.replace("\n", "\\n")
    return text


def _ics_fold(line: str) -> str:
    encoded = line.encode("utf-8")
    if len(encoded) <= 75:
        return line
    parts: list[str] = []
    current: list[str] = []
    current_bytes = 0
    max_bytes = 75
    for ch in line:
        ch_bytes = len(ch.encode("utf-8"))
        if current_bytes + ch_bytes > max_bytes and current:
            parts.append("".join(current))
            current = [ch]
            current_bytes = ch_bytes
            max_bytes = 74
        else:
            current.append(ch)
            current_bytes += ch_bytes
    if current:
        parts.append("".join(current))
    return "\r\n ".join(parts)


def _ics_sanitize_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "").strip()).strip("-")
    return cleaned or "contrato"


def _visible_evidence_for_ics(db: Session, user: User, contract: Contract, pub: Publication) -> list[dict]:
    archived = archived_document_ids(db, contract.id)
    items = exclude_archived_sources(pub.evidence_json, archived)
    if user.role != "cliente":
        return items
    shared_ids = {
        str(row.id)
        for row in db.query(Document.id).filter_by(
            contract_id=contract.id,
            company_id=contract.company_id,
            visibility="compartilhado",
            archived_at=None,
        )
    }
    return [ev for ev in items if str(ev.get("document_id")) in shared_ids]


def _build_vevent_lines(
    db: Session,
    user: User,
    contract: Contract,
    supplier_name: str,
    pub: Publication | None,
    data_limite: date,
    dtstamp: str,
    manual,
    antecedencias: list[int],
) -> list[str]:
    summary = (
        f"Prazo de aviso — {contract.code} ({supplier_name})"
        if supplier_name
        else f"Prazo de aviso — {contract.code}"
    )

    desc_parts = []
    if manual:
        origin = deadline_origin(manual)
        desc_parts.append(f"Ajuste manual por {origin['autor']}: {origin['justificativa']}")
    elif pub:
        calc = pub.calculation_json if isinstance(pub.calculation_json, dict) else {}
        val = pub.value_json if isinstance(pub.value_json, dict) else {}
        desc_parts.append(f"Regra: Aviso de não renovação — {_format_rule_value(pub.category, val)}")
        if calc.get("data_base"):
            desc_parts.append(f"Data-base: {calc['data_base']}")
        antecedencia = calc.get("antecedencia", val.get("dias", val.get("notice_days")))
        unidade = calc.get("unidade", val.get("unidade", val.get("unit"))) or ""
        if antecedencia is not None:
            desc_parts.append(f"Antecedência: {antecedencia} dias {unidade}".strip())
    desc_parts.append(f"Data-limite: {data_limite.isoformat()}")

    evidence_items = _visible_evidence_for_ics(db, user, contract, pub) if pub and not manual else []
    for ev in evidence_items:
        doc_title = ev.get("document_title") or "Documento"
        page = ev.get("page") or "?"
        clause = ev.get("clause") or ev.get("clause_ref") or "-"
        quote_txt = str(ev.get("quote") or "").strip()
        source_line = f"Fonte: {doc_title}, pág. {page}, {clause}"
        if quote_txt:
            source_line += f' — "{quote_txt}"'
        desc_parts.append(source_line)

    desc_parts.append(_ICS_DISCLAIMER)
    description = "\n".join(desc_parts)

    uid_code = re.sub(r"[^A-Za-z0-9._-]+", "-", contract.code)
    uid = f"klauz-{uid_code}-aviso_nao_renovacao-{data_limite.isoformat()}@klauz"
    dtstart = data_limite.strftime("%Y%m%d")
    dtend = (data_limite + timedelta(days=1)).strftime("%Y%m%d")

    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART;VALUE=DATE:{dtstart}",
        f"DTEND;VALUE=DATE:{dtend}",
        f"SUMMARY:{_ics_escape(summary)}",
        f"DESCRIPTION:{_ics_escape(description)}",
    ]
    for n in antecedencias:
        lines.extend([
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_ics_escape(f'Lembrete: {summary}')}",
            f"TRIGGER:-P{n}D",
            "END:VALARM",
        ])
    return [*lines, "END:VEVENT"]


def _render_ics(
    db: Session,
    user: User,
    contracts: list[Contract],
    *,
    horizonte: int | None,
) -> str:
    hoje = _today()
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    supplier_ids = {c.supplier_id for c in contracts if c.supplier_id is not None}
    suppliers = (
        {s.id: s.name for s in db.query(Supplier).filter(Supplier.id.in_(supplier_ids)).all()}
        if supplier_ids
        else {}
    )

    events: list[tuple[date, str, list[str]]] = []
    configs = alert_configs(db, user)
    for contract in contracts:
        pubs = _current_publications(db, contract.id)
        aviso_pub = pubs.get("aviso_nao_renovacao")
        manual = next(((row, name) for row, name in active_dates(db, contract.id)
                       if row.campo == "data_limite_aviso"), None)
        data_limite = notice_deadline(aviso_pub, manual)
        if data_limite is None:
            continue
        if horizonte is not None and (data_limite - hoje).days > horizonte:
            continue
        config = effective_config(configs, contract.company_id)
        antecedencias = (config["antecedencias"]
                         if config["ativo"] and "aviso_nao_renovacao" in config["categorias"] else [])
        vevent = _build_vevent_lines(
            db,
            user,
            contract,
            suppliers.get(contract.supplier_id, ""),
            aviso_pub,
            data_limite,
            dtstamp,
            manual,
            antecedencias,
        )
        events.append((data_limite, contract.code, vevent))

    events.sort(key=lambda item: (item[0], item[1]))
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Klauz//Prazos Contratuais//PT",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Klauz - Prazos Contratuais",
    ]
    for _, _, vevent in events:
        lines.extend(vevent)
    lines.append("END:VCALENDAR")
    return "\r\n".join(_ics_fold(line) for line in lines) + "\r\n"


@router.get("/api/prazos.ics")
def export_prazos_ics(
    horizonte: int = Query(default=365, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    company_ids = assigned_company_ids(db, user)
    contracts = (
        db.query(Contract)
        .filter(Contract.company_id.in_(company_ids), Contract.archived_at.is_(None))
        .order_by(Contract.code)
        .all()
        if company_ids
        else []
    )
    content = _render_ics(db, user, contracts, horizonte=horizonte)
    return Response(
        content=content.encode("utf-8"),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="klauz-prazos.ics"'},
    )


@router.get("/api/contracts/{contract_id}/prazos.ics")
def export_contract_prazos_ics(
    contract_id: int,
    horizonte: int | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    contract = get_contract(db, user, contract_id)
    content = _render_ics(db, user, [contract], horizonte=horizonte)
    filename = f"klauz-prazos-{_ics_sanitize_filename(contract.code)}.ics"
    return Response(
        content=content.encode("utf-8"),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/busca")
def global_search(
    q: str = Query(..., min_length=2),
    limite: int = Query(default=8, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    term_raw = q.strip()
    if len(term_raw) < 2:
        raise HTTPException(status_code=400, detail="Informe ao menos 2 caracteres para buscar.")
    norm_q = agent._search_normalize(term_raw)

    company_ids = assigned_company_ids(db, user)
    if not company_ids:
        return {"contratos": [], "trechos": [], "duvidas": []}

    companies = {c.id: c.name for c in db.query(Company).filter(Company.id.in_(company_ids)).all()}
    contracts = (
        db.query(Contract)
        .filter(Contract.company_id.in_(company_ids), Contract.archived_at.is_(None))
        .order_by(Contract.code)
        .all()
    )
    contract_by_id = {c.id: c for c in contracts}
    supplier_ids = {c.supplier_id for c in contracts if c.supplier_id is not None}
    suppliers = (
        {s.id: s.name for s in db.query(Supplier).filter(Supplier.id.in_(supplier_ids)).all()}
        if supplier_ids
        else {}
    )

    contratos_out: list[dict] = []
    for contract in contracts:
        supplier_name = suppliers.get(contract.supplier_id, "")
        haystack = " ".join(
            [
                agent._search_normalize(contract.code),
                agent._search_normalize(contract.title or ""),
                agent._search_normalize(supplier_name),
            ]
        )
        if norm_q in haystack:
            contratos_out.append({
                "id": contract.id,
                "codigo": contract.code,
                "titulo": contract.title or "",
                "fornecedor": supplier_name,
                "empresa": companies.get(contract.company_id, ""),
            })
            if len(contratos_out) >= limite:
                break

    doc_results = agent._search_documents(db, user, company_ids, term_raw, limit=limite).get(
        "resultados", []
    )
    doc_ids = {
        int(item["evidence"]["document_id"])
        for item in doc_results
        if isinstance(item.get("evidence"), dict) and str(item["evidence"].get("document_id", "")).isdigit()
    }
    doc_contract_map: dict[int, tuple[int, str]] = {}
    if doc_ids:
        for doc_id, contract_id in db.query(Document.id, Document.contract_id).filter(
            Document.id.in_(doc_ids)
        ):
            contract = contract_by_id.get(contract_id)
            if contract is not None:
                doc_contract_map[doc_id] = (contract.id, contract.code)

    trechos_out: list[dict] = []
    for item in doc_results:
        ev = item.get("evidence") or {}
        doc_id = ev.get("document_id")
        if doc_id not in doc_contract_map:
            continue
        contract_id, codigo = doc_contract_map[doc_id]
        trechos_out.append({
            "evidence_id": ev.get("id"),
            "contrato_id": contract_id,
            "codigo": codigo,
            "documento": item.get("documento"),
            "pagina": ev.get("page"),
            "clausula": ev.get("clause_ref"),
            "trecho": ev.get("quote"),
            "situacao": item.get("situacao"),
        })

    questions = (
        db.query(Question)
        .filter(Question.company_id.in_(company_ids))
        .order_by(Question.id.desc())
        .all()
    )
    duvidas_out: list[dict] = []
    for question in questions:
        if question.contract_id is not None and question.contract_id not in contract_by_id:
            continue
        contract = contract_by_id.get(question.contract_id) if question.contract_id else None
        haystack = " ".join(
            [
                agent._search_normalize(question.text),
                agent._search_normalize(question.answer or ""),
                agent._search_normalize(contract.code if contract else ""),
            ]
        )
        if norm_q in haystack:
            duvidas_out.append({
                "id": question.id,
                "contrato_id": question.contract_id,
                "codigo": contract.code if contract else None,
                "pergunta": question.text,
                "status": question.status,
            })
            if len(duvidas_out) >= limite:
                break

    return {
        "contratos": contratos_out,
        "trechos": trechos_out,
        "duvidas": duvidas_out,
    }
