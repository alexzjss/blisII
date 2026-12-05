from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import tempfile
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .db import get_db
from .models import (
    AgentTrace,
    AuditEvent,
    Company,
    Contract,
    Document,
    Finding,
    LawyerAssignment,
    NegotiationRecord,
    Publication,
    Question,
    Supplier,
    User,
)
from .routes_avaliacao import evaluation
from .routes_contratos import get_contract
from .routes_painel import build_contract_timeline
from .routes_recursos import (
    _audit_resumo,
    _compute_prazos,
    _map_audit_tipo,
    _trace_visible_to,
)
from .security import assigned_company_ids, get_current_user, visible_company
from .storage import storage_backend

router = APIRouter()

CLIENT_TABLES = (
    "contratos", "regras", "prazos", "duvidas", "documentos", "negociacao", "linha_do_tempo",
)
LAWYER_TABLES = CLIENT_TABLES + ("achados", "auditoria", "rastreios_ia")
ADMIN_TABLES = LAWYER_TABLES + ("empresas", "usuarios", "atribuicoes", "avaliacoes")
PDF_LIMIT = 200 * 1024 * 1024

TABLE_COLUMNS = {
    "contratos": ("id", "codigo", "titulo", "fornecedor", "empresa", "etapa", "inicio", "fim"),
    "regras": ("id", "contrato_id", "codigo", "categoria", "valor", "evidencias",
               "calculo", "status", "publicado_em", "publicado_por"),
    "prazos": ("hoje", "itens", "sem_data"),
    "duvidas": ("id", "empresa_id", "contrato_id", "codigo", "autor", "pergunta", "resposta",
                "status", "criado_em", "respondido_em", "respondido_por"),
    "documentos": ("id", "contrato_id", "codigo", "titulo", "arquivo", "tipo", "formal_status",
                   "vigencia", "vigencia_override", "visibilidade", "paginas", "ocr",
                   "hash_sha256", "enviado_em", "status_processamento", "alerta_seguranca"),
    "negociacao": ("id", "contrato_id", "codigo", "data", "tipo", "conteudo", "visibilidade",
                   "autor", "documento_id", "criado_em"),
    "linha_do_tempo": ("contrato_id", "codigo", "etapa", "etapas_validas", "eventos"),
    "achados": ("id", "contrato_id", "codigo", "execucao_id", "categoria", "valor", "status",
                "motivo_lacuna", "evidencias", "ignoradas", "calculo", "criado_em"),
    "auditoria": ("id", "quando", "tipo", "usuario", "contrato", "resumo", "detalhes", "trace_id"),
    "rastreios_ia": ("id", "contrato_id", "empresa_id", "usuario_id", "pergunta", "resposta",
                     "ferramentas", "verificacao", "modelo", "latencia_ms", "criado_em"),
    "empresas": ("id", "nome", "cnpj"),
    "usuarios": ("id", "nome", "email", "perfil", "empresa"),
    "atribuicoes": ("advogado_id", "advogado", "empresa_id", "empresa"),
    "avaliacoes": ("id", "resultado"),
}


def _iso(value):
    return value.isoformat() if value is not None else None


def _json_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _scope_context(db, user, escopo, empresa_id, contrato_id):
    if escopo not in ("carteira", "empresa", "contrato"):
        raise HTTPException(status_code=422, detail="Escopo inválido.")
    assigned = set(assigned_company_ids(db, user))
    contracts = set()
    if escopo == "carteira":
        if empresa_id is not None or contrato_id is not None:
            raise HTTPException(status_code=422, detail="Use empresa_id ou contrato_id no escopo correspondente.")
        companies = assigned
    elif escopo == "empresa":
        if empresa_id is None or contrato_id is not None:
            raise HTTPException(status_code=422, detail="Informe apenas empresa_id para este escopo.")
        visible_company(db, user, empresa_id)
        companies = {empresa_id}
    else:
        if contrato_id is None:
            raise HTTPException(status_code=422, detail="Informe contrato_id para este escopo.")
        contract = get_contract(db, user, contrato_id)
        if empresa_id is not None and empresa_id != contract.company_id:
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        companies = {contract.company_id}
        contracts = {contract.id}
    return companies & assigned, contracts


def _document_id(evidence):
    value = evidence.get("document_id") if isinstance(evidence, dict) else None
    if value is None and isinstance(evidence, dict):
        value = str(evidence.get("id", "")).split(":", 1)[0]
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _build_tables(db, user, company_ids, contract_ids):
    company_ids = set(company_ids)
    contract_query = db.query(Contract).filter(
        Contract.company_id.in_(company_ids), Contract.archived_at.is_(None)
    ) if company_ids else db.query(Contract).filter(Contract.id.is_(None))
    if contract_ids:
        contract_query = contract_query.filter(Contract.id.in_(contract_ids))
    contracts = contract_query.order_by(Contract.code).all()
    contract_by_id = {row.id: row for row in contracts}
    active_contract_ids = set(contract_by_id)
    companies = {
        row.id: row for row in db.query(Company).filter(Company.id.in_(company_ids)).all()
    } if company_ids else {}
    supplier_ids = {row.supplier_id for row in contracts if row.supplier_id is not None}
    suppliers = {
        row.id: row for row in db.query(Supplier).filter(Supplier.id.in_(supplier_ids)).all()
    } if supplier_ids else {}

    tables = {
        "contratos": [{
            "id": row.id,
            "codigo": row.code,
            "titulo": row.title,
            "fornecedor": suppliers[row.supplier_id].name if row.supplier_id in suppliers else None,
            "empresa": companies[row.company_id].name if row.company_id in companies else None,
            "etapa": row.stage,
            "inicio": _iso(row.start_date),
            "fim": _iso(row.end_date),
        } for row in contracts],
    }

    documents = db.query(Document).join(Contract, Document.contract_id == Contract.id).filter(
        Document.contract_id.in_(active_contract_ids), Document.archived_at.is_(None),
        Document.company_id.in_(company_ids), Document.company_id == Contract.company_id,
        Contract.archived_at.is_(None),
    ).order_by(Document.id).all() if active_contract_ids else []
    document_by_id = {row.id: row for row in documents}
    publications = db.query(Publication).filter(
        Publication.contract_id.in_(active_contract_ids),
        Publication.status.in_(("publicado", "historico")),
    ).order_by(Publication.id).all() if active_contract_ids else []

    client_sources = set()
    for publication in publications:
        contract = contract_by_id.get(publication.contract_id)
        if not contract:
            continue
        for evidence in publication.evidence_json or []:
            doc_id = _document_id(evidence)
            document = document_by_id.get(doc_id)
            if (
                document and document.contract_id == publication.contract_id
                and document.company_id == contract.company_id
                and document.visibility == "compartilhado"
                and document.alerta_seguranca is None
            ):
                client_sources.add((publication.contract_id, document.id))

    is_client = user.role == "cliente"
    if is_client:
        documents = [
            document for document in documents
            if document.company_id == user.company_id
            and document.visibility == "compartilhado"
            and document.alerta_seguranca is None
            and any(contract_id == document.contract_id and doc_id == document.id
                    for contract_id, doc_id in client_sources)
        ]
    visible_document_ids = {row.id for row in documents}
    document_by_id = {row.id: row for row in documents}

    def visible_evidence(contract_id, evidence):
        result = []
        for item in evidence or []:
            if not isinstance(item, dict):
                continue
            doc_id = _document_id(item)
            if doc_id is None:
                if not is_client:
                    result.append(item)
                continue
            document = document_by_id.get(doc_id)
            if not document or document.contract_id != contract_id:
                continue
            if is_client and (contract_id, doc_id) not in client_sources:
                continue
            result.append(item)
        return result

    def visible_calculation(contract_id, calculation):
        if not isinstance(calculation, dict):
            return calculation
        result = dict(calculation)
        evidence_ids = result.get("evidence_ids")
        if isinstance(evidence_ids, list):
            allowed_ids = {
                str(item.get("id")) for item in visible_evidence(contract_id, [
                    {"id": evidence_id} for evidence_id in evidence_ids
                ])
            }
            result["evidence_ids"] = [item for item in evidence_ids if str(item) in allowed_ids]
        return result

    pub_by_id = {row.id: row for row in publications}
    publishers = {
        row.id: row for row in db.query(User).filter(
            User.id.in_({pub.published_by for pub in publications})
        ).all()
    } if publications else {}
    tables["regras"] = [{
        "id": publication.id,
        "contrato_id": publication.contract_id,
        "codigo": contract_by_id[publication.contract_id].code,
        "categoria": publication.category,
        "valor": publication.value_json,
        "evidencias": visible_evidence(publication.contract_id, publication.evidence_json),
        "calculo": visible_calculation(publication.contract_id, publication.calculation_json),
        "status": publication.status,
        "publicado_em": _iso(publication.published_at),
        "publicado_por": publishers[publication.published_by].name
        if publication.published_by in publishers else None,
    } for publication in publications]

    deadline_data = _compute_prazos(db, user, 90)
    deadline_data["itens"] = [
        row for row in deadline_data["itens"]
        if row.get("contract_id") in active_contract_ids
    ]
    deadline_data["sem_data"] = [
        row for row in deadline_data["sem_data"]
        if (
            row.get("contract_id") in active_contract_ids
            if row.get("contract_id") is not None
            else any(contract.code == row.get("code") for contract in contracts)
        )
    ]
    tables["prazos"] = [{
        "hoje": deadline_data["hoje"],
        "itens": deadline_data["itens"],
        "sem_data": deadline_data["sem_data"],
    }]

    question_query = db.query(Question).filter(Question.company_id.in_(company_ids)) if company_ids else None
    questions = question_query.order_by(Question.created_at).all() if question_query is not None else []
    questions = [
        row for row in questions
        if row.contract_id is None or row.contract_id in active_contract_ids
    ]
    user_ids = {
        user_id for question in questions
        for user_id in (question.author_id, question.answered_by) if user_id is not None
    }
    question_users = {
        row.id: row for row in db.query(User).filter(User.id.in_(user_ids)).all()
    } if user_ids else {}
    tables["duvidas"] = [{
        "id": row.id,
        "empresa_id": row.company_id,
        "contrato_id": row.contract_id,
        "codigo": contract_by_id[row.contract_id].code if row.contract_id in contract_by_id else None,
        "autor": question_users[row.author_id].name if row.author_id in question_users else None,
        "pergunta": row.text,
        "resposta": row.answer,
        "status": row.status,
        "criado_em": _iso(row.created_at),
        "respondido_em": _iso(row.answered_at),
        "respondido_por": question_users[row.answered_by].name if row.answered_by in question_users else None,
    } for row in questions]

    tables["documentos"] = [{
        "id": row.id,
        "contrato_id": row.contract_id,
        "codigo": contract_by_id[row.contract_id].code,
        "titulo": row.title,
        "arquivo": row.filename,
        "tipo": row.kind,
        "formal_status": row.formal_status,
        "vigencia": _iso(row.effective_date),
        "vigencia_override": row.effective_date_override,
        "visibilidade": row.visibility,
        "paginas": row.pages,
        "ocr": row.ocr,
        "hash_sha256": row.sha256,
        "enviado_em": _iso(row.uploaded_at),
        "status_processamento": row.processing_status,
        "alerta_seguranca": None if is_client else row.alerta_seguranca,
    } for row in documents]

    negotiation_query = db.query(NegotiationRecord).filter(
        NegotiationRecord.contract_id.in_(active_contract_ids),
        NegotiationRecord.company_id.in_(company_ids),
        NegotiationRecord.archived_at.is_(None),
    ) if active_contract_ids else None
    negotiations = negotiation_query.order_by(
        NegotiationRecord.occurred_on, NegotiationRecord.id
    ).all() if negotiation_query is not None else []
    if is_client:
        negotiations = [row for row in negotiations if row.visibility == "compartilhado"]
    authors = {
        row.id: row for row in db.query(User).filter(
            User.id.in_({item.author_id for item in negotiations})
        ).all()
    } if negotiations else {}
    tables["negociacao"] = [{
        "id": row.id,
        "contrato_id": row.contract_id,
        "codigo": contract_by_id[row.contract_id].code,
        "data": _iso(row.occurred_on),
        "tipo": row.kind,
        "conteudo": row.content,
        "visibilidade": row.visibility,
        "autor": authors[row.author_id].name if row.author_id in authors else None,
        "documento_id": row.document_id if row.document_id in visible_document_ids else None,
        "criado_em": _iso(row.created_at),
    } for row in negotiations]

    tables["linha_do_tempo"] = [{
        "contrato_id": contract.id,
        "codigo": contract.code,
        **build_contract_timeline(db, user, contract),
    } for contract in contracts]

    allowed_tables = CLIENT_TABLES if user.role == "cliente" else (
        ADMIN_TABLES if user.role == "admin" else LAWYER_TABLES
    )
    if user.role != "cliente":
        findings = db.query(Finding).filter(
            Finding.contract_id.in_(active_contract_ids)
        ).order_by(Finding.id).all() if active_contract_ids else []
        tables["achados"] = [{
            "id": row.id,
            "contrato_id": row.contract_id,
            "codigo": contract_by_id[row.contract_id].code,
            "execucao_id": row.run_id,
            "categoria": row.category,
            "valor": row.value_json,
            "status": row.status,
            "motivo_lacuna": row.gap_reason,
            "evidencias": visible_evidence(row.contract_id, row.evidence_json),
            "ignoradas": visible_evidence(row.contract_id, row.ignored_json),
            "calculo": visible_calculation(row.contract_id, row.calculation_json),
            "criado_em": _iso(row.created_at),
        } for row in findings]

        table_contract_ids = set(active_contract_ids)
        assigned_ids = set(assigned_company_ids(db, user))
        full_company_scope = bool(assigned_ids) and assigned_ids.issubset(company_ids)
        all_findings = {row.id for row in findings}
        all_publication_ids = set(pub_by_id)
        question_ids = {row.id for row in questions}
        negotiation_ids = {row.id for row in negotiations}
        active_doc_ids = set(visible_document_ids)
        all_users = {
            row.id: row for row in db.query(User).all()
        }
        audit_rows = []
        for event in db.query(AuditEvent).order_by(AuditEvent.created_at, AuditEvent.id).all():
            data = event.data_json or {}
            event_contract_id = data.get("contract_id")
            if event_contract_id is None and event.entity == "contract":
                event_contract_id = event.entity_id
            event_company_id = data.get("company_id")
            if event_company_id is None and event_contract_id in contract_by_id:
                event_company_id = contract_by_id[event_contract_id].company_id
            if event_contract_id is not None and event_contract_id not in table_contract_ids:
                continue
            if event_company_id is not None and event_company_id not in company_ids:
                continue
            if event.entity == "contract" and event.entity_id not in table_contract_ids:
                continue
            if event.entity == "document" and event.entity_id not in active_doc_ids:
                continue
            if event.entity in ("negotiation", "negociacao") and event.entity_id not in negotiation_ids:
                continue
            if event.entity == "publication" and event.entity_id not in all_publication_ids:
                continue
            if event.entity == "finding" and event.entity_id not in all_findings:
                continue
            if event.entity == "question" and event.entity_id not in question_ids:
                continue
            event_company_ids = set(data.get("company_ids") or [])
            if event_company_ids and not event_company_ids.issubset(company_ids):
                continue
            if (
                event_contract_id is None and event_company_id is None
                and not event_company_ids and (user.role != "admin" or not full_company_scope)
            ):
                continue
            tipo = _map_audit_tipo(event.entity, event.action)
            contract = contract_by_id.get(event_contract_id)
            actor = all_users.get(event.actor_id)
            audit_rows.append({
                "id": f"audit-{event.id}",
                "quando": _iso(event.created_at),
                "tipo": tipo,
                "usuario": actor.name if actor else None,
                "contrato": contract.code if contract else data.get("contract_code"),
                "resumo": _audit_resumo(event, tipo, pub_by_id),
                "detalhes": data,
                "trace_id": data.get("trace_id"),
            })
        tables["auditoria"] = audit_rows
        tables["auditoria"].sort(key=lambda row: row.get("quando") or "", reverse=True)

        traces = db.query(AgentTrace).order_by(AgentTrace.created_at, AgentTrace.id).all()
        trace_rows = []
        for trace in traces:
            if trace.contract_id is not None and trace.contract_id not in table_contract_ids:
                continue
            scope = set(trace.scope_company_ids_json or [])
            if scope and not scope.issubset(company_ids):
                continue
            if trace.company_id is not None and trace.company_id not in company_ids:
                continue
            if (
                trace.contract_id is None and trace.company_id is None and not scope
                and not (user.role == "admin" and full_company_scope)
            ):
                continue
            if not _trace_visible_to(db, user, trace, company_ids=company_ids):
                continue
            trace_rows.append({
                "id": trace.id,
                "contrato_id": trace.contract_id,
                "empresa_id": trace.company_id,
                "usuario_id": trace.user_id,
                "pergunta": trace.question,
                "resposta": trace.answer,
                "ferramentas": trace.tool_calls_json,
                "verificacao": trace.verification_json,
                "modelo": trace.model_id,
                "latencia_ms": trace.duration_ms,
                "criado_em": _iso(trace.created_at),
            })
        tables["rastreios_ia"] = trace_rows

    if user.role == "admin":
        tables["empresas"] = [{
            "id": row.id, "nome": row.name, "cnpj": row.cnpj,
        } for row in companies.values()]
        company_name = {row.id: row.name for row in companies.values()}
        assigned_lawyers = {
            row.lawyer_id for row in db.query(LawyerAssignment).filter(
                LawyerAssignment.company_id.in_(company_ids)
            ).all()
        } if company_ids else set()
        tables["usuarios"] = [{
            "id": row.id,
            "nome": row.name,
            "email": row.email,
            "perfil": row.role,
            "empresa": company_name.get(row.company_id),
        } for row in db.query(User).order_by(User.id).all()
          if full_company_scope or row.company_id in company_ids or row.id in assigned_lawyers]
        assignment_rows = db.query(LawyerAssignment).filter(
            LawyerAssignment.company_id.in_(company_ids)
        ).all() if company_ids else []
        tables["atribuicoes"] = [{
            "advogado_id": row.lawyer_id,
            "advogado": db.query(User).filter_by(id=row.lawyer_id).first().name,
            "empresa_id": row.company_id,
            "empresa": company_name.get(row.company_id),
        } for row in assignment_rows]
        try:
            latest_evaluation = evaluation.latest() if full_company_scope else None
        except Exception:
            latest_evaluation = None
        tables["avaliacoes"] = (
            [{"id": latest_evaluation.get("id"), "resultado": latest_evaluation}]
            if latest_evaluation else []
        )

    return {name: _json_value(tables.get(name, [])) for name in allowed_tables}, documents, contract_by_id


def _csv_bytes(table, rows):
    output = io.StringIO(newline="")
    fields = TABLE_COLUMNS[table]
    writer = csv.DictWriter(output, fieldnames=fields, delimiter=";", extrasaction="ignore",
                            lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({
            field: json.dumps(_json_value(row.get(field)), ensure_ascii=False, separators=(",", ":"))
            if isinstance(row.get(field), (dict, list, tuple))
            else _json_value(row.get(field))
            for field in fields
        })
    return ("\ufeff" + output.getvalue()).encode("utf-8")


def _safe_path_part(value):
    value = Path(str(value or "")).name
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")
    return value or "documento"


def _audit_export(db, user, escopo, filters, tables, pdfs, company_ids, formato):
    db.add(AuditEvent(
        entity="exportacao",
        entity_id=user.id,
        action="exportacao",
        actor_id=user.id,
        data_json={
            "formato": formato,
            "escopo": escopo,
            "filtros": filters,
            "company_ids": sorted(company_ids),
            "tabelas": list(tables),
            "registros": {name: len(rows) for name, rows in tables.items()},
            "pdfs": pdfs or 0,
        },
    ))
    db.commit()


def _zip_response(db, user, escopo, filters, tables, documents, contract_by_id, incluir_pdfs,
                  company_ids, generated):
    spool = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    file_metadata = []
    omitted = []
    pdf_count = 0
    pdf_bytes = 0

    def write_entry(archive, path, content, records):
        archive.writestr(path, content)
        file_metadata.append({
            "caminho": path,
            "sha256": hashlib.sha256(content).hexdigest(),
            "bytes": len(content),
            "registros": records,
        })

    readme = (
        "Exportação de dados do Klauz\n\n"
        f"Perfil: {user.role}\nEscopo: {escopo}\n"
        f"Os dados tabulares estão em dados.json; os CSVs exportados são: "
        f"{', '.join(tables)}.\n"
        "Quando incluídos, os PDFs estão organizados por código do contrato em documentos/.\n"
        "Para verificar a integridade, compare o tamanho e o SHA-256 de cada arquivo "
        "listado em manifest.json.\n"
        "Arquivos ausentes, ilegíveis ou excedentes ao limite de tamanho são listados em "
        "manifest.json no campo omitidos.\n"
    ).encode("utf-8")
    with zipfile.ZipFile(spool, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        write_entry(archive, "LEIA-ME.txt", readme, 1)
        data_json = json.dumps(tables, ensure_ascii=False, indent=2).encode("utf-8")
        write_entry(archive, "dados.json", data_json, sum(len(rows) for rows in tables.values()))
        for name, rows in tables.items():
            write_entry(archive, f"csv/{name}.csv", _csv_bytes(name, rows), len(rows))

        if incluir_pdfs:
            storage = storage_backend()
            for document in documents:
                contract = contract_by_id.get(document.contract_id)
                code = _safe_path_part(contract.code if contract else "contrato")
                filename = _safe_path_part(document.filename or document.title)
                if not filename.lower().endswith(".pdf"):
                    filename += ".pdf"
                path = f"documentos/{code}/{document.id}-{filename}"
                try:
                    content = storage.get(document.storage_key)
                    if not isinstance(content, bytes):
                        content = bytes(content)
                except Exception:
                    omitted.append({"caminho": path, "motivo": "arquivo ausente ou ilegível"})
                    continue
                if pdf_bytes + len(content) > PDF_LIMIT:
                    omitted.append({"caminho": path, "motivo": "limite de tamanho"})
                    continue
                write_entry(archive, path, content, 1)
                pdf_bytes += len(content)
                pdf_count += 1

        manifest = {
            "gerado_em": generated.isoformat(),
            "usuario": {"id": user.id, "nome": user.name, "perfil": user.role},
            "escopo": escopo,
            "filtros": filters,
            "arquivos": file_metadata,
            "omitidos": omitted,
            "aviso": (
                "Exportação gerada pelo Klauz — dados sintéticos de demonstração; "
                "não constitui parecer jurídico."
            ),
        }
        archive.writestr(
            "manifest.json",
            json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        )

    _audit_export(db, user, escopo, filters, tables, pdf_count, company_ids, "zip")
    spool.seek(0)

    def stream():
        try:
            while chunk := spool.read(64 * 1024):
                yield chunk
        finally:
            spool.close()

    filename = f"klauz-exportacao-{user.role}-{generated.strftime('%Y%m%d-%H%M')}.zip"
    return StreamingResponse(
        stream(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _export(
    db, user, escopo, empresa_id, contrato_id, incluir_pdfs, table=None,
):
    permitted = CLIENT_TABLES if user.role == "cliente" else (
        ADMIN_TABLES if user.role == "admin" else LAWYER_TABLES
    )
    if table is not None and table not in permitted:
        raise HTTPException(status_code=404, detail="Tabela não encontrada.")
    company_ids, contract_ids = _scope_context(db, user, escopo, empresa_id, contrato_id)
    tables, documents, contract_by_id = _build_tables(db, user, company_ids, contract_ids)
    if table is not None:
        rows = tables[table]
        content = _csv_bytes(table, rows)
        filters = {"empresa_id": empresa_id, "contrato_id": contrato_id}
        _audit_export(db, user, escopo, filters, {table: rows}, 0, company_ids, "csv")
        return StreamingResponse(
            iter([content]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{table}.csv"'},
        )
    generated = datetime.now(timezone.utc)
    filters = {
        "empresa_id": empresa_id,
        "contrato_id": contrato_id,
        "incluir_pdfs": incluir_pdfs,
    }
    return _zip_response(
        db, user, escopo, filters, tables, documents, contract_by_id, incluir_pdfs,
        company_ids, generated,
    )


@router.get("/api/exportacao")
def export_zip(
    escopo: str = Query(default="carteira"),
    empresa_id: int | None = Query(default=None),
    contrato_id: int | None = Query(default=None),
    incluir_pdfs: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _export(db, user, escopo, empresa_id, contrato_id, incluir_pdfs)


@router.get("/api/exportacao/{tabela}.csv")
def export_csv(
    tabela: str,
    escopo: str = Query(default="carteira"),
    empresa_id: int | None = Query(default=None),
    contrato_id: int | None = Query(default=None),
    incluir_pdfs: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _export(db, user, escopo, empresa_id, contrato_id, incluir_pdfs, table=tabela)
