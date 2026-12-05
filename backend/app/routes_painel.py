from __future__ import annotations

import os
from datetime import date, datetime, time, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import Session

from .db import get_db
from .models import (
    AgentTrace, AnalysisRun, AuditEvent, Clause, Company, Contract, Document,
    Finding, NegotiationRecord, Publication, Question, User,
)
from .routes_contratos import CONTRACT_STAGES, _audit, get_contract
from .routes_recursos import _audit_resumo, _compute_prazos, _map_audit_tipo
from .security import assigned_company_ids, get_current_user, require_role

router = APIRouter()
KINDS = ("proposta", "reuniao", "aprovacao", "registro")
VISIBILITIES = ("interno", "compartilhado")
Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class NegotiationCreate(BaseModel):
    occurred_on: date
    kind: Literal["proposta", "reuniao", "aprovacao", "registro"]
    content: Content
    visibility: Literal["interno", "compartilhado"]
    document_id: int | None = None


def _active_contracts(db: Session, company_ids: set[int]) -> list[Contract]:
    if not company_ids:
        return []
    return db.query(Contract).filter(
        Contract.company_id.in_(company_ids), Contract.archived_at.is_(None)
    ).all()


def _when(value):
    return value.isoformat() if value else None


@router.get("/api/painel")
def painel(
    db: Session = Depends(get_db),
    user: User = Depends(require_role("advogado", "admin")),
):
    company_ids = set(assigned_company_ids(db, user))
    companies = {
        row.id: row for row in db.query(Company).filter(Company.id.in_(company_ids)).all()
    } if company_ids else {}
    contracts = _active_contracts(db, company_ids)
    by_id = {row.id: row for row in contracts}
    pending = []
    prazos = _compute_prazos(db, user, 90)["itens"]
    counts = {
        cid: {"atrasados": 0, "30": 0, "60": 0, "90": 0}
        for cid in company_ids
    }
    for item in prazos:
        contract = by_id.get(item["contract_id"])
        if not contract:
            continue
        band = "atrasados" if item["faixa"] == "vencido" else item["faixa"]
        if band in counts[contract.company_id]:
            counts[contract.company_id][band] += 1
        if item["dias_restantes"] <= 30:
            pending.append((0, item["dias_restantes"], {
                "tipo": "prazo", "contrato_id": contract.id, "codigo": contract.code,
                "empresa": companies[contract.company_id].name,
                "resumo": f"Prazo de aviso até {item['data_limite']}",
                "criado_em": item["data_limite"], "link": f"/contratos/{contract.id}",
                **{key: item[key] for key in ("origem", "justificativa", "autor") if key in item},
            }))
    docs = db.query(Document).filter(
        Document.company_id.in_(company_ids), Document.archived_at.is_(None),
        Document.alerta_seguranca.is_not(None),
        Document.contract_id.in_(by_id),
    ).all() if company_ids and by_id else []
    for doc in docs:
        contract = by_id[doc.contract_id]
        pending.append((1, -(doc.uploaded_at.timestamp() if doc.uploaded_at else 0), {
            "tipo": "alerta_seguranca", "contrato_id": contract.id, "codigo": contract.code,
            "empresa": companies[contract.company_id].name,
            "resumo": doc.alerta_seguranca, "criado_em": _when(doc.uploaded_at),
            "link": f"/contratos/{contract.id}",
        }))
    questions = db.query(Question).filter(
        Question.company_id.in_(company_ids), Question.status == "aberta"
    ).all() if company_ids else []
    for question in questions:
        contract = by_id.get(question.contract_id) if question.contract_id else None
        if question.contract_id and not contract:
            continue
        pending.append((2, -(question.created_at.timestamp() if question.created_at else 0), {
            "tipo": "duvida", "contrato_id": contract.id if contract else None,
            "codigo": contract.code if contract else None,
            "empresa": companies[question.company_id].name,
            "resumo": question.text[:240], "criado_em": _when(question.created_at),
            "link": f"/contratos/{contract.id}" if contract else None,
        }))
    for contract in contracts:
        latest = db.query(AnalysisRun).filter_by(contract_id=contract.id).order_by(
            AnalysisRun.seq.desc()
        ).first()
        if not latest:
            continue
        findings = db.query(Finding).filter(
            Finding.contract_id == contract.id, Finding.run_id == latest.id,
            Finding.status.in_(("aguardando_revisao", "revisao_necessaria")),
        ).all()
        for finding in findings:
            docs_ids = sorted({
                int(item["document_id"]) for item in finding.evidence_json or []
                if isinstance(item, dict) and str(item.get("document_id", "")).isdigit()
            })
            pending.append((3, -(finding.created_at.timestamp() if finding.created_at else 0), {
                "tipo": "revisao", "contrato_id": contract.id, "codigo": contract.code,
                "empresa": companies[contract.company_id].name,
                "resumo": f"{finding.category}: {finding.gap_reason or finding.status}",
                "criado_em": _when(finding.created_at), "link": f"/contratos/{contract.id}",
                "_documentos": docs_ids or [f"contrato:{contract.id}"],
            }))
    next_by_company = {}
    for item in prazos:
        cid = by_id[item["contract_id"]].company_id
        if cid not in next_by_company or item["dias_restantes"] < next_by_company[cid]["dias_restantes"]:
            next_by_company[cid] = item
    result_companies = []
    for cid, company in sorted(companies.items(), key=lambda pair: pair[1].name):
        company_contracts = [c for c in contracts if c.company_id == cid]
        revisions = sum(
            1 for item in pending if item[2]["tipo"] == "revisao" and item[2]["empresa"] == company.name
        )
        pending_documents = len({
            doc_id for item in pending
            if item[2]["tipo"] == "revisao" and item[2]["empresa"] == company.name
            for doc_id in item[2]["_documentos"]
        })
        open_questions = sum(1 for q in questions if q.company_id == cid and (
            q.contract_id is None or q.contract_id in by_id
        ))
        alert_count = sum(1 for doc in docs if doc.company_id == cid)
        deadline = next_by_company.get(cid)
        result_companies.append({
            "id": cid, "nome": company.name, "contratos": len(company_contracts),
            "revisoes_pendentes": revisions, "documentos_pendentes": pending_documents,
            "duvidas_abertas": open_questions,
            "prazos": counts[cid], "alertas_seguranca": alert_count,
            "proximo_prazo": ({
                "contrato_id": deadline["contract_id"], "codigo": deadline["code"],
                "categoria": "aviso_nao_renovacao", "data": deadline["data_limite"],
                "dias_restantes": deadline["dias_restantes"],
            } if deadline else None),
        })
    users = {u.id: u for u in db.query(User).all()}
    events = db.query(AuditEvent).order_by(
        AuditEvent.created_at.desc(), AuditEvent.id.desc()
    ).all()
    activities = []
    for event in events:
        data = event.data_json or {}
        contract_id = data.get("contract_id")
        if contract_id is None and event.entity == "contract":
            contract_id = event.entity_id
        contract = by_id.get(contract_id)
        if contract_id is not None and contract is None:
            continue
        if event.entity == "document" and not db.query(Document.id).filter_by(
            id=event.entity_id, archived_at=None
        ).first():
            continue
        company_id = data.get("company_id") or (contract.company_id if contract else None)
        if company_id is not None and company_id not in company_ids:
            continue
        if contract_id is None and company_id is None and user.role != "admin":
            continue
        actor = users.get(event.actor_id)
        tipo = _map_audit_tipo(event.entity, event.action)
        activities.append({
            "id": f"audit-{event.id}", "quando": _when(event.created_at), "tipo": tipo,
            "usuario": actor.name if actor else None, "contrato": contract.code if contract else None,
            "resumo": _audit_resumo(event, tipo, {}),
            "detalhes": data, "trace_id": data.get("trace_id"),
        })
        if len(activities) == 8:
            break
    pending.sort(key=lambda row: (row[0], row[1]))
    return {
        "empresas": result_companies,
        "pendencias": [{k: v for k, v in row[2].items() if k != "_documentos"} for row in pending[:10]],
        "atividades": activities,
    }


@router.get("/api/valor")
def valor(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    company_ids = set(assigned_company_ids(db, user))
    contracts = _active_contracts(db, company_ids)
    contract_ids = {row.id for row in contracts}
    publications = db.query(Publication).filter(
        Publication.contract_id.in_(contract_ids), Publication.status == "publicado"
    ).all() if contract_ids else []
    published_doc_pairs = {
        (publication.contract_id, int(item["document_id"]))
        for publication in publications for item in publication.evidence_json or []
        if item.get("document_id") is not None
    }
    doc_query = db.query(Document).filter(
        Document.contract_id.in_(contract_ids), Document.archived_at.is_(None),
        Document.processing_status == "concluido",
    ) if contract_ids else db.query(Document).filter(False)
    if user.role == "cliente":
        doc_query = doc_query.filter(Document.visibility == "compartilhado")
    documents = [
        doc for doc in doc_query.all()
        if user.role != "cliente" or (doc.contract_id, doc.id) in published_doc_pairs
    ]
    document_ids = {doc.id for doc in documents}
    clauses = db.query(Clause).filter(Clause.document_id.in_(document_ids)).count() if document_ids else 0
    document_contracts = {doc.id: doc.contract_id for doc in documents}
    verified_citations = sum(
        1 for publication in publications for item in publication.evidence_json or []
        if item.get("quote_verified") is True
        and item.get("document_id") in document_ids
        and document_contracts.get(item.get("document_id")) == publication.contract_id
    )
    questions = db.query(Question).filter(Question.company_id.in_(company_ids)).all() if company_ids else []
    answered = [q for q in questions if q.status == "respondida" and q.answered_at and q.created_at
                and (q.contract_id is None or q.contract_id in contract_ids)]
    answer_hours = [
        max(0.0, (q.answered_at - q.created_at).total_seconds() / 3600)
        for q in answered
    ]
    traces = db.query(AgentTrace).all()
    traces = [
        trace for trace in traces
        if (
            trace.company_id in company_ids
            or trace.contract_id in contract_ids
            or bool(trace.scope_company_ids_json)
            and set(trace.scope_company_ids_json).issubset(company_ids)
        )
        and (user.role != "cliente" or trace.user_id == user.id)
        and (trace.contract_id is None or trace.contract_id in contract_ids)
    ]
    verified_traces = [t for t in traces if isinstance(t.verification_json, dict)]
    verified_pct = (
        100 * sum(t.verification_json.get("status") == "verificada" for t in verified_traces)
        / len(verified_traces) if verified_traces else None
    )
    runs = db.query(AnalysisRun).filter(
        AnalysisRun.contract_id.in_(contract_ids), AnalysisRun.status == "concluido",
        AnalysisRun.started_at.is_not(None), AnalysisRun.finished_at.is_not(None),
    ).all() if contract_ids else []
    durations = [
        elapsed for r in runs
        if (elapsed := (r.finished_at - r.started_at).total_seconds()) > 0.05
    ]
    avg_seconds = sum(durations) / len(durations) if durations else None
    prazo_items = _compute_prazos(db, user, 365000)["itens"]
    minutes = float(os.getenv("KLAUZ_MINUTOS_REVISAO_MANUAL", "30"))
    hours_manual = len(documents) * minutes / 60
    hours_klauz = len(documents) * avg_seconds / 3600 if avg_seconds is not None else None
    hours_saved = max(0, hours_manual - hours_klauz) if hours_klauz is not None else hours_manual
    premise = (
        f"Estimativa: {minutes:g} min de revisão manual por documento (parâmetro ajustável), "
        "comparada ao tempo medido de análise do Klauz."
    )
    if avg_seconds is None:
        premise += " Tempo do Klauz ainda não medido nesta carteira."
    return {
        "contratos_monitorados": len(contracts), "documentos_analisados": len(documents),
        "clausulas_indexadas": clauses, "citacoes_verificadas": verified_citations,
        "regras_publicadas": len(publications), "prazos_monitorados": len(prazo_items),
        "prazos_proximos_90": sum(0 <= item["dias_restantes"] <= 90 for item in prazo_items),
        "duvidas_respondidas": len(answered),
        "duvidas_tempo_medio_horas": round(sum(answer_hours) / len(answer_hours), 1) if answer_hours else None,
        "respostas_ia": len(traces),
        "respostas_verificadas_pct": round(verified_pct, 1) if verified_pct is not None else None,
        "tempo_medio_analise_s": round(avg_seconds, 1) if avg_seconds is not None else None,
        "estimativa": {
            "minutos_manuais_por_documento": minutes,
            "horas_manuais": round(hours_manual, 1),
            "horas_klauz": round(hours_klauz, 1) if hours_klauz is not None else None,
            "horas_economizadas": round(hours_saved, 1),
            "premissa": premise,
        },
    }


def _record_payload(record: NegotiationRecord, author: User | None = None):
    return {
        "id": record.id, "contract_id": record.contract_id,
        "occurred_on": record.occurred_on.isoformat(), "kind": record.kind,
        "content": record.content, "visibility": record.visibility,
        "document_id": record.document_id, "author": author.name if author else None,
        "created_at": _when(record.created_at),
    }


@router.post("/api/contracts/{contract_id}/negociacoes", status_code=201)
def create_negotiation(
    contract_id: int, payload: NegotiationCreate, db: Session = Depends(get_db),
    user: User = Depends(require_role("advogado", "admin")),
):
    contract = get_contract(db, user, contract_id)
    if payload.document_id is not None:
        document = db.query(Document).filter_by(
            id=payload.document_id, archived_at=None, contract_id=contract.id
        ).first()
        if not document:
            raise HTTPException(status_code=422, detail="Documento deve pertencer ao contrato.")
    record = NegotiationRecord(
        contract_id=contract.id, company_id=contract.company_id, author_id=user.id,
        occurred_on=payload.occurred_on, kind=payload.kind, content=payload.content,
        visibility=payload.visibility, document_id=payload.document_id,
    )
    db.add(record)
    db.flush()
    _audit(db, user, "negotiation", record.id, "negociacao", {
        "contract_id": contract.id, "company_id": contract.company_id,
        "kind": record.kind, "visibility": record.visibility, "content": record.content,
    })
    db.commit()
    db.refresh(record)
    return _record_payload(record, user)


@router.delete("/api/negociacoes/{record_id}", status_code=204)
def archive_negotiation(
    record_id: int, db: Session = Depends(get_db),
    user: User = Depends(require_role("advogado", "admin")),
):
    record = db.query(NegotiationRecord).filter_by(id=record_id, archived_at=None).first()
    if not record:
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    contract = get_contract(db, user, record.contract_id)
    record.archived_at = datetime.now(timezone.utc)
    _audit(db, user, "negotiation", record.id, "negociacao_removida", {
        "contract_id": contract.id, "company_id": contract.company_id,
    })
    db.commit()
    return Response(status_code=204)


def _sort_date(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=value.tzinfo or timezone.utc)
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def build_contract_timeline(db, user, contract):
    client = user.role == "cliente"
    eventos = []
    client_source_ids = set()
    if client:
        cited_ids = {
            int(evidence["document_id"])
            for publication in db.query(Publication).filter(
                Publication.contract_id == contract.id,
                Publication.status.in_(("publicado", "historico")),
            ).all()
            for evidence in publication.evidence_json or []
            if isinstance(evidence, dict) and str(evidence.get("document_id", "")).isdigit()
        }
        if cited_ids:
            client_source_ids = {
                row.id for row in db.query(Document).filter(
                    Document.id.in_(cited_ids),
                    Document.contract_id == contract.id,
                    Document.company_id == contract.company_id,
                    Document.visibility == "compartilhado",
                    Document.alerta_seguranca.is_(None),
                    Document.archived_at.is_(None),
                ).all()
            }
    records = db.query(NegotiationRecord).filter_by(
        contract_id=contract.id, archived_at=None
    ).all()
    for record in records:
        if client and record.visibility != "compartilhado":
            continue
        author = db.query(User).filter_by(id=record.author_id).first()
        document_id = record.document_id
        if document_id is not None and (
            document_id not in client_source_ids if client else not db.query(Document.id).filter_by(
                id=document_id, contract_id=contract.id, archived_at=None
            ).first()
        ):
            document_id = None
        eventos.append((_sort_date(record.occurred_on), {
            "id": f"neg-{record.id}", "tipo": "negociacao",
            "data": record.occurred_on.isoformat(), "titulo": {
                "proposta": "Proposta", "reuniao": "Reunião",
                "aprovacao": "Aprovação", "registro": "Registro",
            }[record.kind],
            "descricao": record.content, "visibilidade": record.visibility,
            "autor": author.name if author else None, "formalizado": False,
            "kind": record.kind, "documento_id": document_id,
        }))
    doc_query = db.query(Document).filter_by(contract_id=contract.id, archived_at=None)
    if client:
        doc_query = doc_query.filter(
            Document.visibility == "compartilhado",
            Document.alerta_seguranca.is_(None),
            Document.id.in_(client_source_ids),
        ) if client_source_ids else doc_query.filter(Document.id.is_(None))
    for doc in doc_query.all():
        formalized = (
            doc.kind != "minuta" and doc.formal_status not in (
                "minuta", "nao_assinado", "nao_formalizado", "sem_assinatura"
            )
            and doc.extracted_formalized is not False
        )
        author = db.query(User).filter_by(id=doc.uploaded_by).first()
        when = doc.uploaded_at
        eventos.append((_sort_date(when), {
            "id": f"doc-{doc.id}", "tipo": "documento", "data": _when(when),
            "titulo": doc.title, "descricao": doc.formal_status,
            "visibilidade": doc.visibility, "autor": author.name if author else None,
            "formalizado": formalized, "kind": doc.kind, "documento_id": doc.id,
        }))
    pubs = db.query(Publication).filter(
        Publication.contract_id == contract.id,
        Publication.status.in_(("publicado", "historico")),
    ).all()
    for pub in pubs:
        author = db.query(User).filter_by(id=pub.published_by).first()
        eventos.append((_sort_date(pub.published_at), {
            "id": f"pub-{pub.id}", "tipo": "publicacao", "data": _when(pub.published_at),
            "titulo": pub.category, "descricao": str(pub.value_json or {}),
            "visibilidade": "compartilhado", "autor": author.name if author else None,
            "formalizado": True, "kind": None, "documento_id": None,
        }))
    audits = db.query(AuditEvent).filter(
        AuditEvent.entity == "contract", AuditEvent.entity_id == contract.id,
        AuditEvent.action == "etapa",
    ).all()
    for event in audits:
        data = event.data_json or {}
        author = db.query(User).filter_by(id=event.actor_id).first()
        eventos.append((_sort_date(event.created_at), {
            "id": f"etapa-{event.id}", "tipo": "etapa", "data": _when(event.created_at),
            "titulo": "Etapa alterada",
            "descricao": f"Etapa: {data.get('de')} → {data.get('para')}",
            "visibilidade": "compartilhado", "autor": author.name if author else None,
            "formalizado": False, "kind": None, "documento_id": None,
        }))
    eventos.sort(key=lambda pair: pair[0])
    return {
        "etapa": contract.stage, "etapas_validas": list(CONTRACT_STAGES),
        "eventos": [row for _, row in eventos],
    }


@router.get("/api/contracts/{contract_id}/linha-do-tempo")
def contract_timeline(
    contract_id: int, db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    contract = get_contract(db, user, contract_id)
    return build_contract_timeline(db, user, contract)
