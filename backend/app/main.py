import io
import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pypdf import PdfReader
from sqlalchemy.orm import Session

from . import (
    agent, mcp_server, routes_admin, routes_datas_alertas, routes_exportacao,
    routes_ics_busca, routes_painel, routes_recursos,
)
from .db import create_tables, get_db
from .document_upload import enqueue_upload
from .extraction import quote_range
from .models import (
    AnalysisRun,
    AuditEvent,
    Company,
    Contract,
    Document,
    Finding,
    LawyerAssignment,
    Publication,
    Review,
    Supplier,
    User,
)
from .security import (
    archived_document_ids,
    assigned_company_ids,
    can_authenticate,
    create_token,
    exclude_archived_sources,
    get_current_user,
    hash_password,
    require_role,
    verify_password,
    visible_company,
)
from .routes_contratos import contratos_router, get_contract
from .routes_documentos import router as documents_router
from .storage import storage_backend


def _notice_calculation_inputs(value):
    if not isinstance(value, dict):
        return None, None, None
    days = value.get("dias", value.get("notice_days"))
    if isinstance(days, str):
        try:
            days = int(days)
        except ValueError:
            days = None
    if isinstance(days, float) and days.is_integer():
        days = int(days)
    if type(days) is not int:
        days = None
    unit = value.get("unidade", value.get("unit"))
    marker = value.get("marco", value.get("reference"))
    return days, (str(unit or "").strip() or None), (str(marker or "").strip() or None)


def create_app(start_worker=True, initialize_db=True):
    mcp_holder = {}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if initialize_db:
            create_tables()
        if start_worker and os.getenv("DISABLE_WORKER") != "1":
            from .worker import start_worker as run_worker

            run_worker()
        try:
            async with mcp_holder["mcp"].run_lifespan():
                yield
        finally:
            from .worker import stop_worker

            stop_worker()

    api = FastAPI(title="Klauz", version="0.1.0", lifespan=lifespan)

    def get_document(db, user, document_id, source=False):
        document = db.query(Document).join(Contract).filter(
            Document.id == document_id, Document.archived_at.is_(None), Contract.archived_at.is_(None)
        ).first()
        if not document:
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        if user.role == "cliente":
            if document.company_id != user.company_id or document.visibility != "compartilhado":
                raise HTTPException(status_code=404, detail="Recurso não encontrado.")
            if source:
                publications = db.query(Publication).filter(
                    Publication.contract_id == document.contract_id,
                    Publication.status.in_(("publicado", "historico")),
                )
                if not any(
                    str(evidence.get("document_id")) == str(document.id)
                    for publication in publications
                    for evidence in publication.evidence_json or []
                ):
                    raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        elif document.company_id not in assigned_company_ids(db, user):
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        return document

    def current_publications(db, contract_id):
        rows = db.query(Publication).filter_by(
            contract_id=contract_id, status="publicado"
        ).order_by(Publication.published_at.desc(), Publication.id.desc()).all()
        return {row.category: row for row in rows}

    def pending_findings(db, contract_id):
        return db.query(Finding).filter(
            Finding.contract_id == contract_id,
            Finding.status.in_(["aguardando_revisao", "revisao_necessaria"]),
        ).all()

    def publication_payload(db, publication):
        publisher = db.query(User).filter_by(id=publication.published_by).first()
        return {
            "id": publication.id,
            "category": publication.category,
            "value": publication.value_json,
            "status": publication.status,
            "evidence": exclude_archived_sources(publication.evidence_json, archived_document_ids(db, publication.contract_id)),
            "calculation": publication.calculation_json,
            "published_at": publication.published_at.isoformat() if publication.published_at else None,
            "published_by_name": publisher.name if publisher else None,
        }

    def portfolio_row(db, contract, user):
        supplier = db.query(Supplier).filter_by(id=contract.supplier_id).first()
        publications = current_publications(db, contract.id)
        latest_run = db.query(AnalysisRun).filter_by(contract_id=contract.id).order_by(
            AnalysisRun.seq.desc()
        ).first()
        latest_findings = {
            finding.category: finding for finding in db.query(Finding).filter_by(
                contract_id=contract.id, run_id=latest_run.id
            ).all()
        } if latest_run else {}
        notice_category = "aviso_nao_renovacao"
        manual_notice = routes_datas_alertas.active_notice_override(db, contract.id)
        notice_source = None
        rules = {}
        archived = archived_document_ids(db, contract.id)
        for category in ("renovacao", "aviso_nao_renovacao", "vigencia", "rescisao",
                         "limitacao_responsabilidade"):
            publication = publications.get(category)
            finding = latest_findings.get(category)
            selected = finding if user.role in ("advogado", "admin") and finding else publication
            value = selected.value_json if selected else None
            status = selected.status if selected else "sem_publicacao"
            evidence = exclude_archived_sources(selected.evidence_json, archived) if selected else []
            rules[category] = {
                "value": value,
                "status": status,
                "evidence_count": len(evidence or []),
                "evidence": evidence or [],
                "gap_reason": getattr(selected, "gap_reason", None),
                "calculation": getattr(selected, "calculation_json", None),
            }
            if category == notice_category:
                notice_source = selected
                if manual_notice:
                    rules[category]["calculation"] = None
                    rules[category]["ajuste_manual"] = routes_datas_alertas.date_override_metadata(*manual_notice)
        pending = any(
            category in ("renovacao", "aviso_nao_renovacao")
            and finding.status in ("aguardando_revisao", "revisao_necessaria")
            for category, finding in latest_findings.items()
        )
        rules["atualizacao_em_revisao"] = pending
        rules["alterado"] = any(
            category in latest_findings and category in publications
            and (
                latest_findings[category].value_json != publications[category].value_json
                or [e.get("id") for e in latest_findings[category].evidence_json or []]
                != [e.get("id") for e in publications[category].evidence_json or []]
            )
            for category in latest_findings
        )
        deadline = routes_datas_alertas.notice_deadline(notice_source, manual_notice)
        return {
            "id": contract.id,
            "company_id": contract.company_id,
            "stage": contract.stage,
            "code": contract.code,
            "supplier": supplier.name if supplier else "",
            "title": contract.title,
            "start_date": contract.start_date.isoformat() if contract.start_date else None,
            "end_date": contract.end_date.isoformat() if contract.end_date else None,
            "rules": rules,
            "deadline": deadline.isoformat() if deadline else None,
            "deadline_origem": "manual" if manual_notice else "calculada",
            "last_change": max(
                (p.published_at for p in publications.values() if p.published_at), default=None
            ),
        }

    @api.get("/api/health")
    def health():
        return {"status": "ok"}

    @api.post("/api/auth/login")
    def login(payload: dict, response: Response, db: Session = Depends(get_db)):
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        user = db.query(User).filter(User.email == email).first()
        if not can_authenticate(db, user) or not verify_password(password, user.password_hash):
            raise HTTPException(status_code=401, detail="E-mail ou senha inválidos.")
        token = create_token(user)
        response.set_cookie(
            "klauz_session", token, httponly=True, secure=os.getenv("COOKIE_SECURE") == "1",
            samesite="lax", max_age=12 * 60 * 60,
        )
        return {"id": user.id, "email": user.email, "name": user.name, "role": user.role,
                "company_id": user.company_id, "access_token": token}

    @api.post("/api/auth/logout")
    def logout(response: Response):
        response.delete_cookie("klauz_session")
        return {"ok": True}

    @api.get("/api/me")
    def me(user: User = Depends(get_current_user)):
        return {"id": user.id, "email": user.email, "name": user.name, "role": user.role,
                "company_id": user.company_id}

    @api.get("/api/companies")
    def companies(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
        ids = assigned_company_ids(db, user)
        return [{"id": row.id, "name": row.name, "cnpj": row.cnpj}
                for row in db.query(Company).filter(Company.id.in_(ids)).order_by(Company.name).all()]

    @api.get("/api/companies/{company_id}/contracts")
    def company_contracts(company_id: int, db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
        visible_company(db, user, company_id)
        rows = db.query(Contract).filter_by(company_id=company_id, archived_at=None).order_by(Contract.code).all()
        return [portfolio_row(db, row, user) for row in rows]

    @api.get("/api/contracts/{contract_id}")
    def contract_detail(contract_id: int, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
        contract = get_contract(db, user, contract_id)
        archived = archived_document_ids(db, contract.id)
        row = portfolio_row(db, contract, user)
        documents = db.query(Document).filter_by(contract_id=contract_id, archived_at=None).order_by(
            Document.uploaded_at.desc()
        ).all()
        if user.role == "cliente":
            current_and_history = db.query(Publication).filter_by(contract_id=contract_id).all()
            cited = {str(e.get("document_id")) for p in current_and_history for e in p.evidence_json or []}
            documents = [d for d in documents if d.visibility == "compartilhado" and str(d.id) in cited]
            findings = []
            publications = [publication_payload(db, p) for p in current_and_history]
        else:
            runs = db.query(AnalysisRun).filter_by(contract_id=contract_id).order_by(
                AnalysisRun.seq.desc()
            ).all()
            run_ids = [run.id for run in runs]
            findings = [{
                "id": f.id, "category": f.category, "value": f.value_json, "status": f.status,
                "gap_reason": f.gap_reason, "evidence": exclude_archived_sources(f.evidence_json, archived),
                "ignored": exclude_archived_sources(f.ignored_json, archived),
                "run_id": f.run_id,
            } for f in db.query(Finding).filter(Finding.run_id.in_(run_ids)).order_by(Finding.id.desc()).all()] if run_ids else []
            publications = [
                publication_payload(db, publication)
                for publication in db.query(Publication).filter_by(contract_id=contract_id)
                .order_by(Publication.published_at.desc()).all()
            ]
        return {
            **row,
            "documents": [{
                "id": d.id, "title": d.title, "kind": d.kind, "formal_status": d.formal_status,
                "effective_date": d.effective_date.isoformat() if d.effective_date else None,
                "visibility": d.visibility, "processing_status": d.processing_status,
                "processing_error": d.processing_error, "pages": d.pages,
                "changed_clauses": d.changed_clauses_json, "ocr": d.ocr,
                "alerta_seguranca": d.alerta_seguranca,
            } for d in documents],
            "findings": findings,
            "publications": publications,
        }

    @api.post("/api/contracts/{contract_id}/documents")
    def upload_document(contract_id: int, file: UploadFile = File(...),
                        kind: str = Form(...), formal_status: str = Form(...),
                        effective_date: str | None = Form(None),
                        visibility: str = Form("interno"),
                        db: Session = Depends(get_db),
                        user: User = Depends(require_role("advogado"))):
        contract = get_contract(db, user, contract_id)
        if kind not in ("contrato", "aditivo", "minuta"):
            raise HTTPException(status_code=400, detail="Tipo de documento inválido.")
        try:
            parsed_effective_date = date.fromisoformat(effective_date) if effective_date else None
        except ValueError:
            raise HTTPException(status_code=400, detail="Data de vigência inválida.")
        doc = enqueue_upload(db, user, contract, file, kind, formal_status, parsed_effective_date,
                             visibility, storage_factory=storage_backend)
        db.commit()
        db.refresh(doc)
        return {"id": doc.id, "processing_status": doc.processing_status,
                "processing_error": doc.processing_error}

    @api.post("/api/documents/{document_id}/retry")
    def retry_document(document_id: int, db: Session = Depends(get_db),
                       user: User = Depends(require_role("advogado"))):
        doc = get_document(db, user, document_id)
        if doc.processing_status != "erro":
            raise HTTPException(status_code=409, detail="Somente documentos com erro podem ser reenviados.")
        doc.processing_status = "pendente"
        doc.processing_error = None
        db.commit()
        return {"id": doc.id, "processing_status": doc.processing_status}

    @api.get("/api/documents/{document_id}/source")
    def document_source(document_id: int, page: int = 1, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
        doc = get_document(db, user, document_id, source=True)
        if page < 1 or page > max(doc.pages, 1):
            raise HTTPException(status_code=404, detail="Página não encontrada.")
        try:
            reader = PdfReader(io.BytesIO(storage_backend().get(doc.storage_key)))
            text = reader.pages[page - 1].extract_text() or ""
        except Exception:
            raise HTTPException(status_code=404, detail="Texto da página não disponível.")
        quotes = []
        pubs = db.query(Publication).filter_by(contract_id=doc.contract_id).all()
        findings = [] if user.role == "cliente" else db.query(Finding).filter_by(
            contract_id=doc.contract_id
        ).all()
        for item in [*pubs, *findings]:
            for evidence in getattr(item, "evidence_json", []) or []:
                if str(evidence.get("document_id")) == str(doc.id) and evidence.get("page") == page:
                    quotes.append(evidence.get("quote", ""))
        ranges = [range_ for quote in quotes if (range_ := quote_range(text, quote))]
        return {
            "document_id": doc.id, "page": page, "text": text,
            "highlights": quotes, "highlight_ranges": ranges,
        }

    @api.get("/api/documents/{document_id}/file")
    def document_file(document_id: int, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
        doc = get_document(db, user, document_id, source=True)
        content = storage_backend().get(doc.storage_key)
        filename = quote(doc.filename, safe="")
        return StreamingResponse(
            io.BytesIO(content),
            media_type="application/pdf",
            headers={"Content-Disposition": f"inline; filename*=UTF-8''{filename}"},
        )

    @api.get("/api/findings/{finding_id}")
    def get_finding(finding_id: int, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
        if user.role != "advogado":
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        finding = db.query(Finding).filter_by(id=finding_id).first()
        if not finding:
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        get_contract(db, user, finding.contract_id)
        archived = archived_document_ids(db, finding.contract_id)
        return {"id": finding.id, "category": finding.category, "value": finding.value_json,
                "status": finding.status, "gap_reason": finding.gap_reason,
                "evidence": exclude_archived_sources(finding.evidence_json, archived),
                "ignored": exclude_archived_sources(finding.ignored_json, archived)}

    @api.post("/api/findings/{finding_id}/review")
    def review_finding(finding_id: int, payload: dict, db: Session = Depends(get_db),
                       user: User = Depends(require_role("advogado"))):
        finding = db.query(Finding).filter_by(id=finding_id).first()
        if not finding:
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        get_contract(db, user, finding.contract_id)
        decision = payload.get("decision")
        if decision not in ("confirmar", "corrigir", "manter_pendente"):
            raise HTTPException(status_code=400, detail="Decisão inválida.")
        justification = str(payload.get("justification", "")).strip()
        if not justification:
            raise HTTPException(status_code=400, detail="Informe a justificativa da revisão.")
        requires_correction = finding.status == "revisao_necessaria" or bool(finding.gap_reason)
        if decision == "confirmar" and requires_correction:
            raise HTTPException(status_code=409, detail="Corrija a lacuna antes de confirmar.")
        if decision == "corrigir" and payload.get("new_value") is None:
            raise HTTPException(status_code=400, detail="Informe o valor corrigido.")
        new_value = payload.get("new_value") if decision == "corrigir" else finding.value_json
        db.add(Review(finding_id=finding.id, decision=decision,
                      old_value_json=finding.value_json, new_value_json=new_value,
                      justification=justification, reviewer_id=user.id))
        if decision == "manter_pendente":
            finding.status = "revisao_necessaria" if requires_correction else "aguardando_revisao"
        else:
            if decision == "corrigir":
                value_changed = new_value != finding.value_json
                inputs_changed = (
                    _notice_calculation_inputs(new_value) != _notice_calculation_inputs(finding.value_json)
                    if finding.category == "aviso_nao_renovacao" else value_changed
                )
                if inputs_changed:
                    finding.calculation_json = None
                if value_changed or inputs_changed:
                    finding.linked_publication_id = None
            finding.value_json = new_value
            finding.status = "revisado"
            if decision == "corrigir":
                finding.gap_reason = None
        db.add(AuditEvent(entity="finding", entity_id=finding.id, action=decision,
                          actor_id=user.id, data_json={"justification": justification,
                                                       "contract_id": finding.contract_id}))
        db.commit()
        return {"id": finding.id, "status": finding.status, "value": finding.value_json}

    def publish_finding(db, user, finding, share_sources):
        get_contract(db, user, finding.contract_id)
        if finding.status != "revisado" or finding.gap_reason:
            raise HTTPException(status_code=409, detail="Revise o achado antes de publicar.")
        latest_run = db.query(AnalysisRun).filter_by(contract_id=finding.contract_id).order_by(
            AnalysisRun.seq.desc()
        ).first()
        if not latest_run or finding.run_id != latest_run.id:
            raise HTTPException(status_code=409, detail="O achado pertence a uma análise desatualizada.")
        if finding.linked_publication_id:
            linked = db.query(Publication).filter_by(
                id=finding.linked_publication_id, status="publicado"
            ).first()
            if linked:
                return linked
        existing = db.query(Publication).filter_by(finding_id=finding.id).first()
        if existing:
            if existing.status == "publicado":
                return existing
            raise HTTPException(status_code=409, detail="Este achado já foi publicado.")
        evidence_ids = {int(e.get("document_id")) for e in finding.evidence_json or []
                        if str(e.get("document_id", "")).isdigit()}
        documents = db.query(Document).filter(Document.id.in_(evidence_ids), Document.archived_at.is_(None)).all() if evidence_ids else []
        if share_sources:
            for document in documents:
                document.visibility = "compartilhado"
        if len(documents) != len(evidence_ids) or any(d.visibility != "compartilhado" for d in documents):
            raise HTTPException(status_code=409, detail="Compartilhe todas as fontes antes de publicar.")
        previous = db.query(Publication).filter_by(
            contract_id=finding.contract_id, category=finding.category, status="publicado"
        ).first()
        if previous:
            previous.status = "historico"
        publication = Publication(
            contract_id=finding.contract_id, category=finding.category, finding_id=finding.id,
            value_json=finding.value_json, evidence_json=finding.evidence_json,
            calculation_json=finding.calculation_json,
            status="publicado", published_by=user.id,
        )
        db.add(publication)
        db.flush()
        db.add(AuditEvent(entity="publication", entity_id=publication.id, action="published",
                          actor_id=user.id, data_json={"finding_id": finding.id,
                                                       "contract_id": finding.contract_id,
                                                       "shared_document_ids": sorted(evidence_ids) if share_sources else []}))
        return publication

    @api.post("/api/findings/{finding_id}/publish")
    def publish(finding_id: int, payload: dict, db: Session = Depends(get_db),
                user: User = Depends(require_role("advogado"))):
        finding = db.query(Finding).filter_by(id=finding_id).first()
        if not finding:
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        publication = publish_finding(db, user, finding, bool(payload.get("share_sources")))
        db.commit()
        return {"id": publication.id, "status": publication.status}

    @api.post("/api/contracts/{contract_id}/publish-reviewed")
    def publish_reviewed(contract_id: int, payload: dict, db: Session = Depends(get_db),
                         user: User = Depends(require_role("advogado"))):
        get_contract(db, user, contract_id)
        latest_run = db.query(AnalysisRun).filter_by(contract_id=contract_id).order_by(
            AnalysisRun.seq.desc()
        ).first()
        findings = db.query(Finding).filter_by(
            contract_id=contract_id, run_id=latest_run.id, status="revisado",
            linked_publication_id=None,
        ).all() if latest_run else []
        publications = [publish_finding(db, user, finding, bool(payload.get("share_sources")))
                        for finding in findings]
        db.commit()
        return {"publicados": len(publications)}

    @api.post("/api/agent/ask")
    def ask_agent(payload: dict, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
        contract_id = payload.get("contract_id")
        if contract_id is not None:
            get_contract(db, user, int(contract_id))
        question = str(payload.get("question", "")).strip()
        if not question:
            raise HTTPException(status_code=400, detail="Escreva uma pergunta.")
        return agent.ask_agent(db, user, question, int(contract_id) if contract_id else None)

    api.include_router(routes_recursos.router)
    api.include_router(routes_painel.router)
    api.include_router(routes_exportacao.router)
    api.include_router(__import__(f"{__package__}.routes_voz", fromlist=["router"]).router)

    @api.get("/api/contracts/{contract_id}/history")
    def contract_history(contract_id: int, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)):
        get_contract(db, user, contract_id)
        if user.role == "cliente":
            publications = db.query(Publication).filter_by(contract_id=contract_id).order_by(
                Publication.published_at.desc()
            ).all()
            return [{
                "id": publication.id, "entity": "publication", "action": publication.status,
                "data": {"category": publication.category, "value": publication.value_json},
                "published_by_name": publication_payload(db, publication)["published_by_name"],
                "created_at": publication.published_at.isoformat() if publication.published_at else None,
            } for publication in publications]
        events = [
            event for event in db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).all()
            if (event.entity == "contract" and event.entity_id == contract_id)
            or (event.data_json or {}).get("contract_id") == contract_id
        ]
        history = []
        for event in events:
            row = {
                "id": event.id, "entity": event.entity, "action": event.action,
                "data": event.data_json,
                "created_at": event.created_at.isoformat() if event.created_at else None,
            }
            if event.action in ("confirmar", "corrigir", "manter_pendente"):
                reviewer = db.query(User).filter_by(id=event.actor_id).first()
                row["reviewer_name"] = reviewer.name if reviewer else None
            history.append(row)
        return history

    @api.post("/api/admin/reset-demo")
    def reset_demo(db: Session = Depends(get_db), user: User = Depends(require_role("admin"))):
        from .seed import SeedCompanyConflict, reset_demo as reset

        try:
            return reset(db)
        except SeedCompanyConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    api.include_router(__import__(f"{__package__}.routes_avaliacao", fromlist=["router"]).router)
    api.include_router(contratos_router(contract_detail))
    api.include_router(documents_router)
    api.include_router(routes_ics_busca.router)
    api.include_router(routes_admin.router)
    api.include_router(routes_datas_alertas.router)
    api.include_router(mcp_server.router)
    mcp_holder["mcp"] = mcp_server.mount_mcp_server(api)

    @api.get("/{full_path:path}")
    def frontend_app(full_path: str):
        if full_path in ("api", "mcp") or full_path.startswith(("api/", "mcp/")):
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        static_dir = Path(__file__).resolve().parents[1] / "static"
        candidate = (static_dir / full_path).resolve()
        if static_dir.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        index_file = static_dir / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")

    return api


app = create_app()
