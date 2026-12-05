import hashlib
import io
from pathlib import Path

from fastapi import HTTPException
from pypdf import PdfReader

from .models import AuditEvent, Document
from .storage import storage_backend


MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 50


def validate_pdf_format(filename, content_type):
    if not filename.lower().endswith(".pdf") or content_type not in (
        "application/pdf", "application/octet-stream", None
    ):
        raise HTTPException(status_code=400, detail="Envie um arquivo PDF.")


def enqueue_upload(db, user, contract, file, kind, formal_status, effective_date, visibility,
                   *, populate_contract=False, storage_factory=storage_backend):
    filename = Path(file.filename or "documento.pdf").name
    content = file.file.read()
    validate_pdf_format(filename, file.content_type)
    sha = hashlib.sha256(content).hexdigest()
    key = f"companies/{contract.company_id}/contracts/{contract.id}/{sha}.pdf"
    storage_factory().put(key, content)
    try:
        reader = PdfReader(io.BytesIO(content))
        pages = len(reader.pages)
        total_chars = sum(len((page.extract_text() or "").strip()) for page in reader.pages)
    except Exception:
        pages, total_chars = 0, 0
    invalid_reason = None
    if len(content) > MAX_PDF_BYTES or pages > MAX_PDF_PAGES:
        invalid_reason = "PDF acima do limite de 10 MB ou 50 páginas."
    elif pages == 0 or 0 < total_chars < 200:
        invalid_reason = "PDF sem texto selecionável — envie um PDF com texto ou cadastre manualmente"
    doc = Document(
        contract_id=contract.id, company_id=contract.company_id, kind=kind,
        title=filename, formal_status=formal_status, effective_date=effective_date,
        effective_date_override=effective_date is not None,
        sha256=sha, storage_key=key, filename=filename, pages=pages,
        visibility=visibility if visibility in ("interno", "compartilhado") else "interno",
        uploaded_by=user.id, processing_status="erro" if invalid_reason else "pendente",
        processing_error=invalid_reason, populate_contract=populate_contract,
    )
    db.add(doc)
    db.flush()
    db.add(AuditEvent(entity="document", entity_id=doc.id, action="uploaded",
                      actor_id=user.id, data_json={"filename": filename, "contract_id": contract.id}))
    return doc
