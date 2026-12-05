import re
from datetime import date

from sqlalchemy.exc import IntegrityError

from .models import DocumentFact, Supplier


def supplier_by_name(db, name):
    if not name:
        return None
    query = db.query(Supplier).filter_by(name=name)
    existing = query.first()
    if existing:
        return existing
    try:
        with db.begin_nested():
            supplier = Supplier(name=name)
            db.add(supplier)
            db.flush()
    except IntegrityError:
        return query.one()
    return supplier


def _text(value, limit):
    return value.strip()[:limit] or None if isinstance(value, str) else None


def _date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def populate_metadata(db, contract, document, pages):
    pending = contract.metadata_pending or []
    if not pending or not document.populate_contract:
        return
    facts = db.query(DocumentFact).filter_by(
        document_id=document.id, category="vigencia", quote_verified=True
    ).order_by(DocumentFact.page, DocumentFact.id).all()
    candidates = {"title": [], "supplier": [], "start_date": [], "end_date": []}
    for fact in facts:
        value = fact.value_json
        candidates["title"].append(_text(value.get("titulo"), 240))
        candidates["supplier"].append(_text(value.get("fornecedor"), 180))
        candidates["start_date"].append(_date(value.get("data_inicio")))
        candidates["end_date"].append(_date(value.get("data_termino")))

    # Older cached extractions do not include names; use an explicit party block when present.
    if pages:
        header = re.search(r"(?im)^\s*([^\n]+)\n\s*CONTRATANTE:[^\n]+\n\s*CONTRATAD[AO]:\s*([^\n]+)", pages[0])
        if header:
            candidates["title"].append(_text(header[1], 240))
            candidates["supplier"].append(_text(header[2], 180))

    for field in pending:
        value = next((value for value in candidates[field] if value is not None), None)
        if value is None:
            continue
        if field == "supplier":
            if contract.supplier_id is None:
                contract.supplier_id = supplier_by_name(db, value).id
        elif getattr(contract, field) is None:
            setattr(contract, field, value)
    contract.metadata_pending = None
