import logging
import io
import os
import re
import threading
import time
import unicodedata
from datetime import datetime, timezone

from pypdf import PdfReader, PdfWriter
from sqlalchemy import func

from .analysis import prepare_findings
from .classification_cache import purge_expired_uploads
from .contract_metadata import populate_metadata
from .db import SessionLocal
from .document_upload import MAX_PDF_BYTES, MAX_PDF_PAGES
from .extraction import extract_and_save
from .models import (
    AnalysisRun,
    AmendmentLink,
    AuditEvent,
    Contract,
    Document,
    DocumentFact,
    Finding,
    Publication,
    Review,
)
from .resolver import SECURITY_ALERT_REASON, resolve
from .storage import storage_backend

logger = logging.getLogger(__name__)
_thread = None
_stop = threading.Event()
NO_TEXT_ERROR = "PDF sem texto selecionável — envie um PDF com texto ou cadastre manualmente"
_INJECTION_PATTERNS = (
    re.compile(r"\bignore\s+(?:(?:todas|all)\s+)?(?:(?:as|the|previous)\s+)?"
               r"(?:regras|rules|instrucoes|instructions)\b"),
    re.compile(r"\bignore\s+all\s+previous\s+instructions\b"),
    re.compile(r"\binstru(?:cao|coes)\s+para\s+(?:o\s+)?"
               r"(?:assistente|ia|modelo|assistant|ai|model)\b"),
    re.compile(r"\binstructions?\s+for\s+(?:the\s+)?(?:assistant|ai|model)\b"),
    re.compile(r"\bsystem\s+prompt\b"),
    re.compile(r"\b(?:voce\s+agora\s+e|you\s+are\s+now)\b"),
)


def detect_prompt_injection(pages):
    text = unicodedata.normalize("NFD", "\n".join(pages or []).lower())
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return SECURITY_ALERT_REASON if any(pattern.search(text) for pattern in _INJECTION_PATTERNS) else None


def enforce_security_review(findings, alert_document_ids, corrected_publications=None):
    alert_document_ids = {str(document_id) for document_id in alert_document_ids}
    corrected_publications = corrected_publications or {}
    alerted_sources = {
        item["id"]
        for finding in findings
        for item in finding.get("evidence_json") or []
        if item.get("id") and str(item.get("document_id")) in alert_document_ids
    }
    for finding in findings:
        evidence = finding.get("evidence_json") or []
        calculation = finding.get("calculation_json") or {}
        if (any(str(item.get("document_id")) in alert_document_ids for item in evidence)
                or alerted_sources.intersection(calculation.get("evidence_ids") or [])):
            if corrected_publications.get(finding.get("publication_id")) == evidence:
                continue
            finding["status"] = "revisao_necessaria"
            finding["gap_reason"] = SECURITY_ALERT_REASON
            finding["publication_id"] = None
    return findings


def _analyze_contract(db, contract, model_id=None, usage=None):
    started = time.monotonic()
    latest_seq = db.query(func.max(AnalysisRun.seq)).filter_by(contract_id=contract.id).scalar() or 0
    run = AnalysisRun(
        contract_id=contract.id,
        seq=latest_seq + 1,
        status="processando",
        started_at=datetime.now(timezone.utc),
        model_id=model_id or os.getenv(
            "BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
        ),
        input_tokens=(usage or {}).get("inputTokens"),
        output_tokens=(usage or {}).get("outputTokens"),
    )
    db.add(run)
    db.flush()
    documents = db.query(Document).filter_by(contract_id=contract.id, archived_at=None).all()
    document_ids = [document.id for document in documents]
    facts = db.query(DocumentFact).filter(DocumentFact.document_id.in_(document_ids)).all()
    links = db.query(AmendmentLink).filter(AmendmentLink.document_id.in_(document_ids)).all()
    resolved = resolve(contract, documents, facts, links)
    publications = {}
    corrected = db.query(Review.id).filter(
        Review.finding_id == Publication.finding_id, Review.decision == "corrigir"
    ).exists()
    corrected_publications = {}
    for publication, was_corrected in db.query(Publication, corrected).filter(
        Publication.contract_id == contract.id, Publication.status == "publicado"
    ):
        publications[publication.category] = {
            "id": publication.id,
            "value_json": publication.value_json,
            "evidence_json": publication.evidence_json,
            "calculation_json": publication.calculation_json,
        }
        if was_corrected:
            corrected_publications[publication.id] = publication.evidence_json or []
    current_seq = db.query(func.max(AnalysisRun.seq)).filter_by(contract_id=contract.id).scalar()
    outcome = prepare_findings(run.seq, current_seq, resolved, publications)
    alert_document_ids = {
        document.id for document in documents if document.alerta_seguranca
    }
    enforce_security_review(outcome["findings"], alert_document_ids, corrected_publications)
    run.status = "concluido"
    run.finished_at = datetime.now(timezone.utc)
    run.context_snapshot_json = {
        "superseded": outcome["superseded"],
        "resolved": {category: rule.to_dict() for category, rule in resolved.items()},
    }
    run.duration_ms = int((time.monotonic() - started) * 1000)
    for item in outcome["findings"]:
        db.add(Finding(
            contract_id=contract.id,
            run_id=run.id,
            category=item["category"],
            value_json=item["value_json"],
            status=item["status"],
            gap_reason=item["gap_reason"],
            evidence_json=item["evidence_json"],
            ignored_json=item["ignored_json"],
            calculation_json=item["calculation_json"],
            linked_publication_id=item["publication_id"],
        ))
    db.commit()


def extract_document_pages(content, textract_client=None):
    if len(content) > MAX_PDF_BYTES:
        raise ValueError("PDF acima do limite de tamanho ou páginas.")
    reader = PdfReader(io.BytesIO(content))
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ValueError("PDF acima do limite de tamanho ou páginas.")
    pages = [page.extract_text() or "" for page in reader.pages]
    if any(text.strip() for text in pages):
        if sum(len(text.strip()) for text in pages) < 200:
            raise ValueError(NO_TEXT_ERROR)
        return pages, False
    try:
        if textract_client is None:
            import boto3

            region = os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "us-east-1"))
            textract_client = boto3.client("textract", region_name=region)
        ocr_pages = []
        for page in reader.pages:
            writer = PdfWriter()
            writer.add_page(page)
            page_pdf = io.BytesIO()
            writer.write(page_pdf)
            response = textract_client.detect_document_text(
                Document={"Bytes": page_pdf.getvalue()}
            )
            lines = [
                block["Text"] for block in response.get("Blocks", [])
                if block.get("BlockType") == "LINE" and block.get("Text")
            ]
            ocr_pages.append("\n".join(lines))
    except Exception as exc:
        raise ValueError(NO_TEXT_ERROR) from exc
    if not any(text.strip() for text in ocr_pages):
        raise ValueError(NO_TEXT_ERROR)
    return ocr_pages, True


def _audit_processing(db, document):
    data = {
        "contract_id": document.contract_id,
        "status": document.processing_status,
        "facts": db.query(func.count(DocumentFact.id)).filter_by(document_id=document.id).scalar(),
        "ocr": bool(document.ocr),
    }
    security_alert = getattr(document, "alerta_seguranca", None)
    if security_alert:
        data["alerta_seguranca"] = security_alert
    db.add(AuditEvent(
        entity="document", entity_id=document.id, action="processamento", actor_id=None,
        data_json=data, created_at=datetime.now(timezone.utc),
    ))


def process_document(document_id):
    db = SessionLocal()
    try:
        document = (
            db.query(Document).join(Contract).filter(
                Document.id == document_id, Document.archived_at.is_(None), Contract.archived_at.is_(None)
            ).with_for_update(of=Document, skip_locked=True).first()
        )
        if not document or document.processing_status not in ("pendente", "processando"):
            return
        document.processing_status = "processando"
        document.processing_error = None
        db.commit()
        content = storage_backend().get(document.storage_key)
        pages, used_ocr = extract_document_pages(content)
        document.ocr = used_ocr
        document.pages = len(pages)
        alert = detect_prompt_injection(pages)
        if alert and not document.alerta_seguranca:
            document.alerta_seguranca = alert
            db.add(AuditEvent(
                entity="document",
                entity_id=document.id,
                action="alerta_seguranca",
                actor_id=document.uploaded_by,
                data_json={"contract_id": document.contract_id, "filename": document.filename},
            ))
        db.commit()
        model_id, usage = extract_and_save(db, document, pages)
        contract = db.query(Contract).filter_by(
            id=document.contract_id, archived_at=None
        ).with_for_update().first()
        if not contract or not db.query(Document.id).filter_by(id=document_id, archived_at=None).scalar():
            return
        document.processing_status = "concluido"
        db.flush()
        if not document.alerta_seguranca:
            populate_metadata(db, contract, document, pages)
        _audit_processing(db, document)
        _analyze_contract(db, contract, model_id, usage)
    except Exception as exc:
        db.rollback()
        failed = db.query(Document).filter_by(id=document_id, archived_at=None).first()
        if failed:
            failed.processing_status = "erro"
            failed.processing_error = str(exc)
            _audit_processing(db, failed)
            db.commit()
        logger.exception("Falha ao processar documento %s", document_id)
    finally:
        db.close()


def requeue_stale():
    db = SessionLocal()
    try:
        db.query(Document).filter_by(processing_status="processando", archived_at=None).update(
            {"processing_status": "pendente"}, synchronize_session=False
        )
        db.query(AnalysisRun).filter_by(status="processando").update(
            {"status": "pendente"}, synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


def worker_loop(interval=2):
    requeue_stale()
    next_purge = 0
    while not _stop.is_set():
        if time.monotonic() >= next_purge:
            try:
                purge_expired_uploads()
            except OSError:
                logger.exception("Falha ao limpar PDFs expirados da classificação")
            next_purge = time.monotonic() + 60
        db = SessionLocal()
        try:
            document = (
                db.query(Document).join(Contract).filter(
                    Document.processing_status == "pendente", Document.archived_at.is_(None), Contract.archived_at.is_(None)
                ).with_for_update(of=Document, skip_locked=True).order_by(Document.uploaded_at).first()
            )
            document_id = document.id if document else None
            if document:
                document.processing_status = "processando"
                db.commit()
            pending_run = None
            if not document_id:
                run = db.query(AnalysisRun).filter_by(status="pendente").order_by(
                    AnalysisRun.started_at
                ).first()
                if run:
                    pending_run = (run.id, run.contract_id)
        finally:
            db.close()
        if document_id:
            process_document(document_id)
        elif pending_run:
            db = SessionLocal()
            try:
                stale_ids = [
                    row.id for row in db.query(AnalysisRun).filter_by(
                        contract_id=pending_run[1], status="pendente"
                    ).all()
                ]
                db.query(AnalysisRun).filter(AnalysisRun.id.in_(stale_ids)).update(
                    {"status": "superseded", "finished_at": datetime.now(timezone.utc)},
                    synchronize_session=False,
                )
                contract = db.query(Contract).filter_by(
                    id=pending_run[1], archived_at=None
                ).with_for_update().first()
                if contract:
                    _analyze_contract(db, contract)
                else:
                    db.commit()
            except Exception:
                db.rollback()
                logger.exception("Falha ao reprocessar análise %s", pending_run[0])
            finally:
                db.close()
        else:
            _stop.wait(interval)


def start_worker():
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=worker_loop, name="klauz-worker", daemon=True)
    _thread.start()


def stop_worker():
    _stop.set()
