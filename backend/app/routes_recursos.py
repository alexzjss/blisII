from __future__ import annotations

import io
import json
import os
import re
from datetime import date, datetime, timezone
from xml.sax.saxutils import escape

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from .db import get_db
from .models import (
    AgentTrace,
    AmendmentLink,
    AnalysisRun,
    AuditEvent,
    Company,
    Contract,
    Document,
    DocumentFact,
    Finding,
    Publication,
    Question,
    Supplier,
    User,
)
from .resolver import CATEGORIES, _evidence as resolver_evidence, resolve
from .routes_datas_alertas import active_dates, active_notice_override, alert_items, deadline_origin, notice_deadline
from .security import archived_document_ids, assigned_company_ids, exclude_archived_sources, get_current_user, require_role

router = APIRouter()

CATEGORY_LABELS = {
    "vigencia": "Vigência",
    "renovacao": "Renovação",
    "aviso_nao_renovacao": "Aviso de não renovação",
    "rescisao": "Rescisão",
    "limitacao_responsabilidade": "Limitação de responsabilidade",
}


def _today() -> date:
    override = os.getenv("KLAUZ_HOJE", "").strip()
    if override:
        try:
            return date.fromisoformat(override[:10])
        except ValueError:
            pass
    return date.today()


def _get_contract(db: Session, user: User, contract_id: int) -> Contract:
    contract = db.query(Contract).filter_by(id=contract_id, archived_at=None).first()
    if not contract or contract.company_id not in assigned_company_ids(db, user):
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    return contract


def _current_publications(db: Session, contract_id: int) -> dict[str, Publication]:
    rows = (
        db.query(Publication)
        .filter_by(contract_id=contract_id, status="publicado")
        .order_by(Publication.published_at.desc(), Publication.id.desc())
        .all()
    )
    out: dict[str, Publication] = {}
    for row in rows:
        if row.category not in out:
            out[row.category] = row
    return out


def _latest_findings(db: Session, contract_id: int) -> dict[str, Finding]:
    latest_run = (
        db.query(AnalysisRun)
        .filter_by(contract_id=contract_id)
        .order_by(AnalysisRun.seq.desc())
        .first()
    )
    if not latest_run:
        return {}
    return {
        finding.category: finding
        for finding in db.query(Finding)
        .filter_by(contract_id=contract_id, run_id=latest_run.id)
        .all()
    }


def _normalize_evidence(item: dict) -> dict:
    out = dict(item)
    clause = out.get("clause") or out.get("clause_ref")
    if clause is not None:
        out["clause"] = clause
        out["clause_ref"] = out.get("clause_ref") or clause
    return out


def _faixa(dias_restantes: int) -> str:
    if dias_restantes < 0:
        return "vencido"
    if dias_restantes <= 30:
        return "30"
    if dias_restantes <= 60:
        return "60"
    if dias_restantes <= 90:
        return "90"
    return ">90"


def _compute_prazos(db: Session, user: User, horizonte: int, *, include_end_dates=False) -> dict:
    hoje = _today()
    company_ids = assigned_company_ids(db, user)
    if not company_ids:
        return {"hoje": hoje.isoformat(), "itens": [], "sem_data": []}

    contracts = (
        db.query(Contract)
        .filter(Contract.company_id.in_(company_ids), Contract.archived_at.is_(None))
        .order_by(Contract.code)
        .all()
    )
    companies = {c.id: c.name for c in db.query(Company).filter(Company.id.in_(company_ids)).all()}
    supplier_ids = {c.supplier_id for c in contracts}
    suppliers = (
        {s.id: s.name for s in db.query(Supplier).filter(Supplier.id.in_(supplier_ids)).all()}
        if supplier_ids
        else {}
    )

    itens: list[dict] = []
    sem_data: list[dict] = []
    is_internal = user.role in ("advogado", "admin")

    for contract in contracts:
        pubs = _current_publications(db, contract.id)
        aviso_pub = pubs.get("aviso_nao_renovacao")
        renov_pub = pubs.get("renovacao")
        findings = _latest_findings(db, contract.id) if is_internal else {}
        overrides = {row.campo: (row, author) for row, author in active_dates(db, contract.id)}

        has_pending = is_internal and any(
            cat in ("renovacao", "aviso_nao_renovacao", "vigencia")
            and f.status in ("aguardando_revisao", "revisao_necessaria")
            for cat, f in findings.items()
        )

        manual = overrides.get("data_limite_aviso")
        data_limite = notice_deadline(aviso_pub, manual)
        base_item = {
            "contract_id": contract.id,
            "code": contract.code,
            "title": contract.title,
            "supplier": suppliers.get(contract.supplier_id, ""),
            "company": companies.get(contract.company_id, ""),
            "empresa_id": contract.company_id,
        }

        if data_limite is not None:
            dias_restantes = (data_limite - hoje).days
            if dias_restantes <= horizonte:
                val = aviso_pub.value_json if aviso_pub and isinstance(aviso_pub.value_json, dict) else {}
                evidence_ids = []
                if not manual and aviso_pub:
                    calc = aviso_pub.calculation_json
                    evidence_ids = list(
                        dict.fromkeys(
                            (calc.get("evidence_ids") if isinstance(calc, dict) else None)
                            or [e.get("id") for e in (aviso_pub.evidence_json or []) if e.get("id")]
                        )
                    )
                    archived = archived_document_ids(db, contract.id)
                    evidence_ids = [item for item in evidence_ids if str(item).split(":", 1)[0] not in archived]
                itens.append({
                    **base_item,
                    "categoria": "aviso_nao_renovacao",
                    **deadline_origin(manual),
                    "data_limite": data_limite.isoformat(),
                    "dias_restantes": dias_restantes,
                    "faixa": _faixa(dias_restantes),
                    "aviso": {
                        "dias": val.get("dias", val.get("notice_days")),
                        "unidade": val.get("unidade", val.get("unit")),
                    },
                    "status": "atualizacao_em_revisao" if has_pending else "publicado",
                    "evidence_ids": evidence_ids,
                })
        else:
            renov_val = (renov_pub.value_json or {}) if renov_pub else {}
            auto_renew = renov_val.get("renovacao_automatica", renov_val.get("auto_renewal"))
            if auto_renew is False:
                motivo = "Sem renovação automática"
            elif is_internal:
                aviso_finding = findings.get("aviso_nao_renovacao")
                renov_finding = findings.get("renovacao")
                if aviso_finding and aviso_finding.gap_reason:
                    motivo = aviso_finding.gap_reason
                elif renov_finding and renov_finding.gap_reason:
                    motivo = renov_finding.gap_reason
                elif aviso_pub is None:
                    motivo = "Regra de aviso aguardando revisão/publicação"
                else:
                    motivo = "Prazo sem data-limite calculada"
            else:
                if aviso_pub is None:
                    motivo = "Regra de aviso ainda não publicada pelo escritório"
                else:
                    motivo = "Prazo sem data-limite calculada"
            sem_data.append({
                "contract_id": contract.id,
                "code": contract.code,
                "motivo": motivo,
            })

        if include_end_dates:
            term_manual = overrides.get("termino_vigencia")
            vigencia = pubs.get("vigencia")
            end_value = vigencia.value_json.get("data_termino") if vigencia and isinstance(vigencia.value_json, dict) else None
            try:
                end_date = term_manual[0].valor if term_manual else date.fromisoformat(str(end_value)[:10])
            except ValueError:
                end_date = None
            if end_date is not None and (remaining := (end_date - hoje).days) <= horizonte:
                itens.append({
                    **base_item,
                    "categoria": "termino_vigencia",
                    "data_limite": end_date.isoformat(),
                    "dias_restantes": remaining,
                    "faixa": _faixa(remaining),
                    **deadline_origin(term_manual),
                })

    itens.sort(key=lambda row: (row["dias_restantes"], row["code"]))
    sem_data.sort(key=lambda row: row["code"])
    return {"hoje": hoje.isoformat(), "itens": itens, "sem_data": sem_data}


# --- Item 3: Prazos e riscos ---


@router.get("/api/prazos")
def list_prazos(
    horizonte: int = Query(default=90, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _compute_prazos(db, user, horizonte)


@router.post("/api/prazos/alertas/simular")
def simular_alertas(
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("advogado", "admin")),
):
    try:
        horizonte = int(payload.get("horizonte", 365))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Horizonte inválido.")
    if horizonte < 0:
        raise HTTPException(status_code=400, detail="Horizonte inválido.")

    enviados: list[dict] = []

    for item in alert_items(db, user, channel="email_simulado", horizonte=horizonte):
        company_id = item["empresa_id"]
        recipients = [
            u.email
            for u in db.query(User)
            .filter_by(company_id=company_id, role="cliente")
            .order_by(User.id)
            .all()
        ]
        if not recipients:
            recipients = [f"contato@empresa-{company_id}.demo"]

        dt_parts = item["data_limite"].split("-")
        data_br = f"{dt_parts[2]}/{dt_parts[1]}/{dt_parts[0]}" if len(dt_parts) == 3 else item["data_limite"]
        aviso = item.get("aviso") or {}
        dias_aviso = aviso.get("dias")
        unidade = aviso.get("unidade") or "corridos"
        faixa_label = "VENCIDO" if item["faixa"] == "vencido" else f"faixa {item['faixa']} dias"
        evento = "prazo de aviso de não renovação" if item["categoria"] == "aviso_nao_renovacao" else "término da vigência"
        detalhe = f"; antecedência contratual de {dias_aviso} dias {unidade}" if dias_aviso is not None else ""
        if item["origem"] == "manual":
            detalhe = f"; ajuste manual por {item['autor']}: {item['justificativa']}"

        assunto = f"[Klauz] Alerta de prazo ({faixa_label}): {item['code']} — {item['title']}"
        corpo = (
            f"Olá,\n\n"
            f"O contrato {item['code']} ({item['title']} — {item['supplier']}) da empresa {item['company']} "
            f"tem {evento} em {data_br} "
            f"({item['dias_restantes']} dia(s) restante(s){detalhe}).\n\n"
            f"Alerta simulado pelo Klauz — não constitui parecer jurídico."
        )

        for recipient in recipients:
            enviados.append({
                "para": recipient,
                "assunto": assunto,
                "corpo": corpo,
                "contract_code": item["code"],
                "categoria": item["categoria"],
                "antecedencia_aplicada": item["antecedencia_aplicada"],
                **{key: item[key] for key in ("origem", "justificativa", "autor") if key in item},
            })
            db.add(
                AuditEvent(
                    entity="contract",
                    entity_id=item["contract_id"],
                    action="alerta_simulado",
                    actor_id=user.id,
                    data_json={
                        "contract_id": item["contract_id"],
                        "contract_code": item["code"],
                        "company_id": company_id,
                        "para": recipient,
                        "horizonte": horizonte,
                        "data_limite": item["data_limite"],
                        "dias_restantes": item["dias_restantes"],
                        "antecedencia_aplicada": item["antecedencia_aplicada"],
                    },
                )
            )

    db.commit()
    return {"enviados": enviados}


def _format_rule_value(category: str, value: dict | None) -> str:
    if not value:
        return "Não informado"
    if category == "vigencia":
        inicio = value.get("data_inicio") or value.get("start_date") or "-"
        termino = value.get("data_termino") or value.get("end_date") or "-"
        meses = value.get("prazo_meses") or value.get("term_months")
        base = f"Início: {inicio} | Término: {termino}"
        return f"{base} ({meses} meses)" if meses else base
    if category == "renovacao":
        auto = value.get("renovacao_automatica", value.get("auto_renewal"))
        if auto is True:
            periodo = value.get("periodo_renovacao_meses") or value.get("renewal_months")
            return f"Automática ({periodo} meses)" if periodo else "Automática"
        if auto is False:
            return "Não automática"
    if category == "aviso_nao_renovacao":
        dias = value.get("dias", value.get("notice_days"))
        unidade = value.get("unidade", value.get("unit")) or ""
        if dias is not None:
            return f"{dias} dias {unidade}".strip()
        if value.get("marco"):
            return str(value["marco"])
    if isinstance(value, dict) and value.get("resumo"):
        return str(value["resumo"])
    return json.dumps(value, ensure_ascii=False)


def _build_contract_pdf(
    contract: Contract,
    company_name: str,
    supplier_name: str,
    publications: dict[str, Publication],
    documents: list[Document],
    hoje: date,
    manual_notice=None,
) -> bytes:
    buffer = io.BytesIO()
    visible_document_ids = {str(document.id) for document in documents}
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title=f"Relatório Klauz — {contract.code}",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "KlauzTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#111827"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "KlauzH2",
        parent=styles["Heading2"],
        fontSize=11.5,
        textColor=colors.HexColor("#1f2937"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "KlauzBody",
        parent=styles["BodyText"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#111827"),
    )
    quote_style = ParagraphStyle(
        "KlauzQuote",
        parent=styles["BodyText"],
        fontSize=8.5,
        leading=11.5,
        leftIndent=10,
        textColor=colors.HexColor("#374151"),
    )

    story = [
        Paragraph(escape(f"Relatório Contratual — {contract.code}"), title_style),
        Paragraph(escape(contract.title or contract.code), body_style),
        Spacer(1, 4),
    ]

    aviso_pub = publications.get("aviso_nao_renovacao")
    deadline = notice_deadline(aviso_pub, manual_notice)
    deadline_str = deadline.isoformat() if deadline else "Sem data calculada"
    if manual_notice:
        deadline_str += " (manual)"

    meta_rows = [
        ["Empresa", company_name, "Fornecedor", supplier_name],
        [
            "Vigência",
            f"{contract.start_date.isoformat() if contract.start_date else '-'} a "
            f"{contract.end_date.isoformat() if contract.end_date else '-'}",
            "Data-limite aviso",
            deadline_str,
        ],
        ["Data do relatório", hoje.isoformat(), "Regras publicadas", str(len(publications))],
    ]
    meta_table = Table(meta_rows, colWidths=[32 * mm, 55 * mm, 35 * mm, 52 * mm])
    meta_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f4f6")),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f3f4f6")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("PADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.append(meta_table)
    if manual_notice:
        origin = deadline_origin(manual_notice)
        story.append(Paragraph(escape(f"Ajuste manual por {origin['autor']}: {origin['justificativa']}"), body_style))

    story.append(Paragraph("Regras Publicadas e Evidências Literais", h2_style))
    if not publications:
        story.append(Paragraph("Nenhuma regra publicada para este contrato.", body_style))
    else:
        for category in CATEGORIES:
            pub = publications.get(category)
            if not pub:
                continue
            label = CATEGORY_LABELS.get(category, category)
            val_text = _format_rule_value(category, pub.value_json)
            story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(val_text)}", body_style))
            if (not manual_notice or category != "aviso_nao_renovacao") and (
                isinstance(pub.calculation_json, dict) and pub.calculation_json.get("resultado")
            ):
                calc = pub.calculation_json
                story.append(
                    Paragraph(
                        escape(
                            f"Cálculo: data-base {calc.get('data_base')} - "
                            f"{calc.get('antecedencia')} dias {calc.get('unidade')} = {calc.get('resultado')}"
                        ),
                        quote_style,
                    )
                )
            for ev in pub.evidence_json or []:
                if str(ev.get("document_id")) not in visible_document_ids:
                    continue
                doc_title = ev.get("document_title") or "Documento"
                page = ev.get("page") or "?"
                clause = ev.get("clause") or ev.get("clause_ref") or "-"
                quote_txt = ev.get("quote") or ""
                story.append(
                    Paragraph(
                        f'<i>"{escape(str(quote_txt))}"</i> '
                        f"({escape(str(doc_title))}, pág. {escape(str(page))}, {escape(str(clause))})",
                        quote_style,
                    )
                )
            story.append(Spacer(1, 4))

    story.append(Paragraph("Cadeia Documental", h2_style))
    if not documents:
        story.append(Paragraph("Nenhum documento disponível no escopo.", body_style))
    else:
        doc_rows = [["Documento", "Tipo", "Status formal", "Vigência", "Págs."]]
        for d in documents:
            doc_rows.append([
                d.title,
                d.kind,
                d.formal_status,
                d.effective_date.isoformat() if d.effective_date else "-",
                str(d.pages),
            ])
        doc_table = Table(doc_rows, colWidths=[72 * mm, 24 * mm, 30 * mm, 28 * mm, 20 * mm])
        doc_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("PADDING", (0, 0), (-1, -1), 4),
            ])
        )
        story.append(doc_table)

    def _draw_footer(canvas_obj, _doc):
        canvas_obj.saveState()
        canvas_obj.setFont("Helvetica", 8)
        canvas_obj.setFillColor(colors.HexColor("#6b7280"))
        canvas_obj.drawString(
            18 * mm,
            12 * mm,
            "Gerado pelo Klauz — não constitui parecer jurídico",
        )
        canvas_obj.drawRightString(
            A4[0] - 18 * mm,
            12 * mm,
            f"Página {canvas_obj.getPageNumber()}",
        )
        canvas_obj.restoreState()

    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return buffer.getvalue()


@router.get("/api/contracts/{contract_id}/relatorio.pdf")
def contract_relatorio_pdf(
    contract_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    contract = _get_contract(db, user, contract_id)
    company = db.query(Company).filter_by(id=contract.company_id).first()
    supplier = db.query(Supplier).filter_by(id=contract.supplier_id).first()
    publications = _current_publications(db, contract.id)

    all_docs = (
        db.query(Document)
        .filter_by(contract_id=contract.id, archived_at=None)
        .order_by(Document.effective_date.asc().nullslast(), Document.id.asc())
        .all()
    )
    if user.role == "cliente":
        all_pubs = db.query(Publication).filter_by(contract_id=contract.id).all()
        cited_ids = {
            str(ev.get("document_id"))
            for pub in all_pubs
            for ev in (pub.evidence_json or [])
        }
        visible_docs = [
            d for d in all_docs if d.visibility == "compartilhado" and str(d.id) in cited_ids
        ]
    else:
        visible_docs = all_docs

    pdf_bytes = _build_contract_pdf(
        contract=contract,
        company_name=company.name if company else "",
        supplier_name=supplier.name if supplier else "",
        publications=publications,
        documents=visible_docs,
        hoje=_today(),
        manual_notice=active_notice_override(db, contract.id),
    )
    safe_code = re.sub(r"[^A-Za-z0-9._-]", "_", contract.code)
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="relatorio-{safe_code}.pdf"'},
    )


# --- Item 4: Comparação de versões ---


def _doc_ignore_reason(doc: Document, resolver_reason: str | None) -> str | None:
    if doc.processing_status != "concluido":
        return f"Processamento {doc.processing_status}"
    if resolver_reason is None:
        return None
    if doc.kind == "minuta" or doc.formal_status == "minuta":
        return "Minuta não assinada — ignorada"
    return resolver_reason


def _stable_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _published_rows(db: Session):
    return db.query(Publication).filter(Publication.status.in_(("publicado", "historico")))


def _published_comparison(db: Session, contract: Contract, documents: list[Document]) -> dict:
    shared = {str(doc.id): doc for doc in documents if doc.visibility == "compartilhado"}
    publications = _published_rows(db).filter_by(contract_id=contract.id).order_by(
        Publication.published_at, Publication.id
    ).all()
    current = {row.category: row for row in publications if row.status == "publicado"}
    cited_ids = set()
    applied_ids = set()
    categories = []
    for category in CATEGORIES:
        latest = current.get(category)
        if latest is None:
            continue
        versions = []
        for publication in publications:
            if publication.category != category:
                continue
            visible = [
                item for item in publication.evidence_json or []
                if str(item.get("document_id")) in shared
            ]
            if not visible:
                continue
            cited_ids.update(str(item["document_id"]) for item in visible)
            applied = publication.id == latest.id
            if applied:
                applied_ids.update(str(item["document_id"]) for item in visible)
            source = visible[0]
            versions.append({
                "document_id": shared[str(source["document_id"])].id,
                "valor": publication.value_json,
                "evidence": _normalize_evidence(source),
                "aplicada": applied,
                "motivo": None if applied else "Publicação anterior",
            })
        categories.append({
            "categoria": category,
            "alterada": len({_stable_json(row["valor"]) for row in versions}) > 1,
            "versoes": versions,
        })
    return {
        "documentos": [{
            "document_id": doc.id,
            "title": doc.title,
            "kind": doc.kind,
            "formal_status": doc.formal_status,
            "effective_date": doc.effective_date.isoformat() if doc.effective_date else None,
            "aplicado": key in applied_ids,
            "motivo": None if key in applied_ids else "Publicação anterior",
        } for key, doc in shared.items() if key in cited_ids],
        "categorias": categories,
    }


@router.get("/api/contracts/{contract_id}/comparacao")
def contract_comparacao(
    contract_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    contract = _get_contract(db, user, contract_id)
    all_docs = (
        db.query(Document)
        .filter_by(contract_id=contract.id, company_id=contract.company_id, archived_at=None)
        .order_by(Document.effective_date.asc().nullslast(), Document.id.asc())
        .all()
    )

    if user.role == "cliente":
        return _published_comparison(db, contract, all_docs)

    docs = all_docs
    doc_ids = [d.id for d in docs]
    facts = (
        db.query(DocumentFact).filter(DocumentFact.document_id.in_(doc_ids)).all()
        if doc_ids
        else []
    )
    links = (
        db.query(AmendmentLink).filter(AmendmentLink.document_id.in_(doc_ids)).all()
        if doc_ids
        else []
    )

    resolved = resolve(contract, docs, facts, links)

    # Extract resolver's ignored map without reimplementing precedence
    sample_rule = next(iter(resolved.values()))
    ignored_map = {item["document_id"]: item["reason"] for item in sample_rule.ignored}
    doc_by_id = {d.id: d for d in docs}
    doc_motivos: dict[int, str | None] = {}

    documentos_out = []
    for doc in docs:
        motivo = _doc_ignore_reason(doc, ignored_map.get(doc.id))
        doc_motivos[doc.id] = motivo
        documentos_out.append({
            "document_id": doc.id,
            "title": doc.title,
            "kind": doc.kind,
            "formal_status": doc.formal_status,
            "effective_date": doc.effective_date.isoformat() if doc.effective_date else None,
            "aplicado": motivo is None,
            "motivo": motivo,
        })

    facts_by_doc_cat: dict[tuple[int, str], list[DocumentFact]] = {}
    for fact in facts:
        facts_by_doc_cat.setdefault((fact.document_id, fact.category), []).append(fact)

    categorias_out = []
    for category in CATEGORIES:
        rule = resolved[category]
        # rule.evidence is ordered newest (winning) first by resolver.py
        applied_doc_ids = list(dict.fromkeys(e["document_id"] for e in reversed(rule.evidence)))
        winning_doc_id = rule.evidence[0]["document_id"] if rule.evidence else None
        winner_doc = doc_by_id.get(winning_doc_id)

        other_doc_ids = [
            d.id
            for d in docs
            if d.id not in applied_doc_ids and (d.id, category) in facts_by_doc_cat
        ]
        ordered_doc_ids = [did for did in applied_doc_ids if (did, category) in facts_by_doc_cat] + other_doc_ids

        versoes = []
        applied_values = set()
        for did in ordered_doc_ids:
            doc = doc_by_id[did]
            cat_facts = sorted(
                facts_by_doc_cat[(did, category)],
                key=lambda f: (int(f.page or 1), str(f.clause_ref or "")),
            )
            chosen = cat_facts[-1]
            ev = _normalize_evidence(resolver_evidence(doc, chosen))
            if did == winning_doc_id and doc_motivos.get(did) is None:
                aplicada = True
                motivo = None
                applied_values.add(_stable_json(chosen.value_json))
            elif doc_motivos.get(did) is not None:
                aplicada = False
                motivo = doc_motivos[did]
            elif did in applied_doc_ids:
                aplicada = False
                applied_values.add(_stable_json(chosen.value_json))
                if winner_doc:
                    eff = (
                        f" (vigência {winner_doc.effective_date.isoformat()})"
                        if winner_doc.effective_date
                        else ""
                    )
                    motivo = f"Substituída por {winner_doc.title}{eff}"
                else:
                    motivo = "Substituída por versão posterior"
            else:
                aplicada = False
                motivo = doc_motivos.get(did) or "Não aplicada"

            versoes.append({
                "document_id": did,
                "valor": chosen.value_json,
                "evidence": ev,
                "aplicada": aplicada,
                "motivo": motivo,
            })

        categorias_out.append({
            "categoria": category,
            "alterada": len(applied_values) > 1,
            "versoes": versoes,
        })

    return {"documentos": documentos_out, "categorias": categorias_out}


# --- Item 5: Trilha de auditoria + Agent trace detail ---


def _map_audit_tipo(entity: str, action: str) -> str:
    if action == "exportacao":
        return "exportacao"
    if action in ("voz_tts", "voz_stt"):
        return action
    if action in ("etapa", "negociacao", "negociacao_removida"):
        return "negociacao" if action.startswith("negociacao") else "etapa"
    if entity == "mcp" or action == "mcp":
        return "mcp"
    if action == "documento_removido":
        return action
    if action == "alerta_simulado":
        return "alerta_simulado"
    if action in ("reset", "reset_demo"):
        return "reset"
    if action == "pergunta_ia":
        return "pergunta_ia"
    if entity == "question" or action in ("resposta_escritorio", "answered"):
        return "resposta_escritorio"
    if entity == "document" and action == "uploaded":
        return "upload"
    if entity == "document" or action in ("processed", "processamento", "alerta_seguranca"):
        return "processamento"
    if entity == "finding" or action in ("confirmar", "corrigir", "manter_pendente"):
        return "revisao"
    if entity == "publication" or action in ("published", "seed_published"):
        return "publicacao"
    return action


def _audit_resumo(ev: AuditEvent, tipo: str, pub_by_id: dict[int, Publication]) -> str:
    data = ev.data_json or {}
    if tipo == "exportacao":
        return f"Exportou dados ({data.get('escopo', 'carteira')})"
    if tipo == "etapa":
        return f"Etapa: {data.get('de')} → {data.get('para')}"
    if tipo == "negociacao":
        return f"Registro de negociação ({data.get('kind', 'registro')})"
    if tipo == "upload":
        return f"Enviou documento {data.get('filename', '')}".strip()
    if tipo == "revisao":
        just = data.get("justification", "")
        return f"Revisão ({ev.action}): {just}".strip(": ")
    if tipo == "publicacao":
        pub = pub_by_id.get(ev.entity_id)
        if pub:
            cat = CATEGORY_LABELS.get(pub.category, pub.category)
            val = _format_rule_value(pub.category, pub.value_json)
            return f"Publicou {cat}: {val}"
        return "Publicou regra"
    if tipo == "alerta_simulado":
        para = data.get("para", "")
        code = data.get("contract_code", "")
        dias = data.get("dias_restantes")
        return f"Alerta simulado para {para} ({code}, {dias}d)"
    if tipo == "resposta_escritorio":
        return f"Respondeu dúvida #{ev.entity_id}"
    if tipo == "reset":
        return "Reiniciou base de demonstração"
    if tipo == "processamento":
        if ev.action == "processamento":
            if data.get("status") == "erro":
                return f"Falha ao processar documento #{ev.entity_id}"
            if data.get("status") == "concluido":
                return f"Processou documento #{ev.entity_id} · {data.get('facts', 0)} fato(s)"
        return f"Processamento ({ev.action})"
    if tipo == "mcp":
        tool = data.get("tool", "")
        contrato = data.get("contrato") or data.get("contract_code")
        return f"Consulta MCP ({tool} — {contrato})" if contrato else f"Consulta MCP ({tool})"
    return f"{ev.entity}: {ev.action}"


@router.get("/api/auditoria")
def list_auditoria(
    contract_id: int | None = Query(default=None),
    limite: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("advogado", "admin")),
):
    if contract_id is not None:
        _get_contract(db, user, contract_id)

    company_ids = set(assigned_company_ids(db, user))
    contracts = db.query(Contract).filter(Contract.company_id.in_(company_ids)).all() if company_ids else []
    contract_by_id = {c.id: c for c in contracts}
    users = {u.id: u for u in db.query(User).all()}

    events = db.query(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).all()
    pub_ids = [ev.entity_id for ev in events if ev.entity == "publication"]
    pub_by_id = (
        {p.id: p for p in db.query(Publication).filter(Publication.id.in_(pub_ids)).all()}
        if pub_ids
        else {}
    )

    entries: list[tuple[str, dict]] = []
    for ev in events:
        data = ev.data_json or {}
        ev_contract_id = data.get("contract_id")
        if ev_contract_id is None and ev.entity == "contract":
            ev_contract_id = ev.entity_id
        ev_company_id = data.get("company_id")
        if ev_company_id is None and ev_contract_id in contract_by_id:
            ev_company_id = contract_by_id[ev_contract_id].company_id
        ev_company_ids = set(data.get("company_ids") or [])

        if contract_id is not None and ev_contract_id != contract_id:
            continue
        if ev_contract_id is not None and ev_contract_id not in contract_by_id:
            continue
        if ev_contract_id is None and ev_company_id is not None and ev_company_id not in company_ids:
            continue
        if ev_company_ids and not ev_company_ids.issubset(company_ids):
            continue
        if (
            ev_contract_id is None and ev_company_id is None
            and not ev_company_ids and user.role != "admin"
        ):
            continue

        tipo = _map_audit_tipo(ev.entity, ev.action)
        actor = users.get(ev.actor_id) if ev.actor_id else None
        contract = contract_by_id.get(ev_contract_id) if ev_contract_id else None
        quando = ev.created_at.isoformat() if ev.created_at else ""
        entries.append((
            quando,
            {
                "id": f"audit-{ev.id}",
                "quando": quando or None,
                "tipo": tipo,
                "usuario": actor.name if actor else None,
                "contrato": contract.code if contract else data.get("contract_code"),
                "resumo": _audit_resumo(ev, tipo, pub_by_id),
                "detalhes": data,
                "trace_id": data.get("trace_id"),
            },
        ))

    traces = db.query(AgentTrace).order_by(AgentTrace.created_at.desc(), AgentTrace.id.desc()).all()
    for trace in traces:
        if contract_id is not None and trace.contract_id != contract_id:
            continue
        if not _trace_visible_to(db, user, trace, company_ids=company_ids):
            continue

        author = users.get(trace.user_id)
        contract = contract_by_id.get(trace.contract_id) if trace.contract_id else None
        quando = trace.created_at.isoformat() if trace.created_at else ""
        tools = [
            call.get("name") or call.get("nome")
            for call in (trace.tool_calls_json or [])
            if isinstance(call, dict)
        ]
        entries.append((
            quando,
            {
                "id": f"trace-{trace.id}",
                "quando": quando or None,
                "tipo": "pergunta_ia",
                "usuario": author.name if author else None,
                "contrato": contract.code if contract else None,
                "resumo": f"Pergunta à IA: {trace.question[:120]}",
                "detalhes": {
                    "modelo": trace.model_id,
                    "duracao_ms": trace.duration_ms,
                    "ferramentas": tools,
                },
                "trace_id": trace.id,
            },
        ))

    entries.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in entries[:limite]]


def _extract_trace_citations(trace: AgentTrace) -> list[dict]:
    stored = getattr(trace, "citations_json", None)
    if isinstance(stored, list):
        return stored

    index: dict[str, dict] = {}

    def _walk(node):
        if isinstance(node, dict):
            if node.get("id") and (node.get("quote") or node.get("external")):
                index[str(node["id"])] = node
            for val in node.values():
                _walk(val)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    for call in trace.tool_calls_json or []:
        if isinstance(call, dict):
            _walk(call.get("result") if "result" in call else call.get("resultado"))

    citations = []
    seen = set()
    for eid in re.findall(r"\[\[fonte:([^\]]+)\]\]", trace.answer or ""):
        if eid in index and eid not in seen:
            seen.add(eid)
            citations.append(index[eid])
    return citations


def _trace_visible_to(db: Session, user: User, trace: AgentTrace, *, company_ids=None) -> bool:
    if user.role == "admin":
        return True
    if user.role == "cliente" and (
        trace.user_id != user.id or trace.company_id != user.company_id or user.company_id is None
    ):
        return False
    if company_ids is None:
        company_ids = set(assigned_company_ids(db, user))
    scope = trace.scope_company_ids_json
    if scope is None:
        if trace.company_id is None:
            return False
        author = db.query(User).filter_by(id=trace.user_id).first()
        if not author or author.role != "cliente":
            return False
        scope = [trace.company_id]
    if not scope:
        return trace.user_id == user.id
    return set(scope).issubset(company_ids)


@router.get("/api/agent/traces/{trace_id}")
def get_agent_trace(
    trace_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    trace = db.query(AgentTrace).filter_by(id=trace_id).first()
    if not trace or not _trace_visible_to(db, user, trace):
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    author = db.query(User).filter_by(id=trace.user_id).first()
    ferramentas = []
    for call in trace.tool_calls_json or []:
        if not isinstance(call, dict):
            continue
        ferramentas.append({
            "nome": call.get("name") or call.get("nome"),
            "argumentos": call.get("args") if "args" in call else call.get("argumentos", {}),
            "resultado": call.get("result") if "result" in call else call.get("resultado"),
        })
    verificacao = (
        getattr(trace, "verificacao_json", None)
        or getattr(trace, "verification_json", None)
        or getattr(trace, "verificacao", None)
    )
    return {
        "id": trace.id,
        "quando": trace.created_at.isoformat() if trace.created_at else None,
        "usuario": author.name if author else None,
        "pergunta": trace.question,
        "modelo": trace.model_id,
        "duracao_s": round(trace.duration_ms / 1000.0, 2) if trace.duration_ms is not None else None,
        "ferramentas": ferramentas,
        "resposta": trace.answer,
        "citacoes": _extract_trace_citations(trace),
        "verificacao": verificacao,
    }


# --- Item 7: Pergunta ao escritório ---


@router.get("/api/questions")
def list_questions(
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    company_ids = assigned_company_ids(db, user)
    if not company_ids:
        return []
    query = db.query(Question).filter(Question.company_id.in_(company_ids))
    if status in ("aberta", "respondida"):
        query = query.filter(Question.status == status)
    rows = query.order_by(Question.id.desc()).all()

    company_map = {c.id: c.name for c in db.query(Company).filter(Company.id.in_(company_ids)).all()}
    contract_ids = {q.contract_id for q in rows if q.contract_id is not None}
    contract_map = (
        {c.id: c.code for c in db.query(Contract).filter(Contract.id.in_(contract_ids), Contract.archived_at.is_(None)).all()}
        if contract_ids
        else {}
    )
    user_ids = {q.author_id for q in rows} | {q.answered_by for q in rows if q.answered_by is not None}
    user_map = (
        {u.id: u.name for u in db.query(User).filter(User.id.in_(user_ids)).all()}
        if user_ids
        else {}
    )
    visible_by_contract = {}

    def question_evidence(question):
        evidence = question.evidence_json or []
        if question.contract_id is not None and question.contract_id not in contract_map:
            return []
        if user.role != "cliente":
            archived = archived_document_ids(db, question.contract_id)
            return [_normalize_evidence(item) for item in exclude_archived_sources(evidence, archived)]
        if not evidence:
            return []
        if question.contract_id not in visible_by_contract:
            visible_by_contract[question.contract_id] = _client_visible_evidence_index(
                db, question.company_id, question.contract_id
            )
        visible = visible_by_contract[question.contract_id]
        return [visible[str(item["id"])] for item in evidence if str(item.get("id")) in visible]

    return [
        {
            "id": q.id,
            "contract_id": q.contract_id,
            "contract_code": contract_map.get(q.contract_id) if q.contract_id else None,
            "company": company_map.get(q.company_id, ""),
            "autor": user_map.get(q.author_id, ""),
            "text": q.text,
            "status": q.status,
            "criada_em": q.created_at.isoformat() if q.created_at else None,
            "answer": q.answer,
            "answered_by_name": user_map.get(q.answered_by) if q.answered_by else None,
            "answered_at": q.answered_at.isoformat() if q.answered_at else None,
            "evidence": question_evidence(q),
            "agent_trace_id": q.agent_trace_id,
            "from_chat": q.from_chat,
        }
        for q in rows
    ]


@router.post("/api/questions")
def create_question(
    payload: dict,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    raw_contract_id = payload.get("contract_id")
    contract = _get_contract(db, user, int(raw_contract_id)) if raw_contract_id is not None else None
    company_id = contract.company_id if contract else (
        user.company_id if user.role == "cliente" else None
    )
    if not company_id:
        raise HTTPException(status_code=400, detail="Selecione um contrato para a dúvida.")
    question_text = str(payload.get("text", "")).strip()
    if not question_text:
        raise HTTPException(status_code=400, detail="Escreva sua dúvida.")

    raw_trace_id = payload.get("agent_trace_id")
    trace_id: int | None = None
    if raw_trace_id is not None:
        try:
            trace_id = int(raw_trace_id)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="agent_trace_id inválido.")
        trace = db.query(AgentTrace).filter_by(id=trace_id).first()
        if not trace or not _trace_visible_to(db, user, trace):
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")

    question = Question(
        company_id=company_id,
        contract_id=contract.id if contract else None,
        author_id=user.id,
        text=question_text,
        from_chat=bool(payload.get("from_chat")),
        chat_context_json=payload.get("chat_context"),
        agent_trace_id=trace_id,
        evidence_json=[],
    )
    db.add(question)
    db.commit()
    db.refresh(question)
    return {"id": question.id, "status": question.status, "agent_trace_id": question.agent_trace_id}


def _client_visible_evidence_index(db: Session, company_id: int, contract_id: int | None) -> dict[str, dict]:
    doc_query = db.query(Document.id, Document.contract_id).filter_by(
        company_id=company_id, visibility="compartilhado", archived_at=None
    )
    pub_query = _published_rows(db).join(Contract).filter(
        Contract.company_id == company_id, Contract.archived_at.is_(None)
    )
    if contract_id is not None:
        doc_query = doc_query.filter_by(contract_id=contract_id)
        pub_query = pub_query.filter(Publication.contract_id == contract_id)
    shared_doc_contracts = {str(row.id): row.contract_id for row in doc_query}

    index: dict[str, dict] = {}
    for pub in pub_query.order_by(Publication.published_at.desc(), Publication.id.desc()):
        for ev in pub.evidence_json or []:
            if ev.get("id") and shared_doc_contracts.get(str(ev.get("document_id"))) == pub.contract_id:
                index.setdefault(str(ev["id"]), _normalize_evidence(ev))

    return index


@router.post("/api/questions/{question_id}/answer")
def answer_question(
    question_id: int,
    payload: dict,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("advogado")),
):
    question = db.query(Question).filter_by(id=question_id).first()
    if not question or question.company_id not in assigned_company_ids(db, user):
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")

    answer_text = str(payload.get("answer", "")).strip()
    if not answer_text:
        raise HTTPException(status_code=400, detail="Escreva a resposta.")

    raw_evidence_ids = payload.get("evidence_ids")
    if raw_evidence_ids is None:
        raw_evidence_ids = []
    if not isinstance(raw_evidence_ids, list):
        raise HTTPException(status_code=400, detail="evidence_ids deve ser uma lista.")

    resolved_evidence: list[dict] = []
    if raw_evidence_ids:
        visible_index = _client_visible_evidence_index(db, question.company_id, question.contract_id)
        seen = set()
        for raw_id in raw_evidence_ids:
            eid = str(raw_id)
            if eid not in visible_index:
                raise HTTPException(
                    status_code=400,
                    detail="Evidência inválida ou não compartilhada com o cliente.",
                )
            if eid not in seen:
                seen.add(eid)
                resolved_evidence.append(visible_index[eid])

    question.answer = answer_text
    question.answered_by = user.id
    question.answered_at = datetime.now(timezone.utc)
    question.status = "respondida"
    question.evidence_json = resolved_evidence

    db.add(
        AuditEvent(
            entity="question",
            entity_id=question.id,
            action="resposta_escritorio",
            actor_id=user.id,
            data_json={
                "contract_id": question.contract_id,
                "company_id": question.company_id,
                "evidence_ids": [e["id"] for e in resolved_evidence],
            },
        )
    )
    db.commit()
    return {
        "id": question.id,
        "status": question.status,
        "evidence": question.evidence_json,
        "answered_at": question.answered_at.isoformat(),
    }
