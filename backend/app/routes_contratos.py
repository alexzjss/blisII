import unicodedata
from datetime import date, datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, StringConstraints
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .contract_metadata import supplier_by_name
from .db import get_db
from .document_upload import enqueue_upload
from .models import AuditEvent, Company, Contract, DateOverride, Document, Supplier, User
from .security import assigned_company_ids, require_role, visible_company
from .worker import _analyze_contract


Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)]
SupplierName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=180)]
editors = require_role("advogado", "admin")
CONTRACT_STAGES = (
    "cadastro", "negociacao", "aguardando_formalizacao", "vigente", "encerrado"
)
DATE_FIELDS = {"inicio_vigencia": "start_date", "termino_vigencia": "end_date"}


class ContractEdit(BaseModel):
    code: Code | None = None
    title: Title | None = None
    supplier: SupplierName | None = None
    start_date: date | None = None
    end_date: date | None = None
    stage: Literal["cadastro", "negociacao", "aguardando_formalizacao", "vigente", "encerrado"] | None = None


def get_contract(db, user, contract_id, *, lock=False):
    query = db.query(Contract).filter_by(id=contract_id, archived_at=None).filter(
        Contract.company_id.in_(assigned_company_ids(db, user))
    )
    contract = (query.with_for_update() if lock else query).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    return contract


def _next_code(db, company):
    letters = "".join(letter for letter in unicodedata.normalize("NFKD", company.name.upper())
                      if "A" <= letter <= "Z")
    prefix = f"CT-{letters[:3]}-"
    codes = {code for (code,) in db.query(Contract.code).filter_by(company_id=company.id)}
    number = 1
    while f"{prefix}{number:03}" in codes:
        number += 1
    return f"{prefix}{number:03}"


def _metadata(db, contract):
    supplier = db.get(Supplier, contract.supplier_id) if contract.supplier_id else None
    return {
        "code": contract.code, "title": contract.title, "supplier": supplier.name if supplier else None,
        "start_date": contract.start_date.isoformat() if contract.start_date else None,
        "end_date": contract.end_date.isoformat() if contract.end_date else None,
        "stage": contract.stage,
    }


def _audit(db, user, entity, entity_id, action, data):
    db.add(AuditEvent(entity=entity, entity_id=entity_id, action=action, actor_id=user.id, data_json=data))


def _flush_contract(db, contract):
    try:
        db.flush([contract])
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Código já utilizado nesta empresa.") from exc


def set_contract_date(contract, field, value, *, override=True):
    fields = list(contract.date_overrides or [])
    if override and field not in fields:
        fields.append(field)
    if not override and field in fields:
        fields.remove(field)
    contract.date_overrides = fields
    setattr(contract, field, value)


def finish_contract_edit(db, contract, *, recalculate):
    if recalculate:
        db.flush()
        _analyze_contract(db, contract)
    else:
        db.commit()


def create_contract_record(db, user, company, *, code=None, title=None, supplier=None,
                           start_date=None, end_date=None, file=None, kind="contrato",
                           formal_status="formalizado", effective_date=None,
                           visibility="compartilhado"):
    db.query(Company.id).filter_by(id=company.id).with_for_update().one()
    start_end = {"start_date": start_date, "end_date": end_date}
    pending = [key for key, value in {"title": title, "supplier": supplier, **start_end}.items() if not value]
    supplier_row = supplier_by_name(db, supplier)
    contract = Contract(
        company_id=company.id, code=code or _next_code(db, company), title=title or None,
        supplier_id=supplier_row.id if supplier_row else None, **start_end,
        stage="vigente" if file else "cadastro",
        metadata_pending=pending if file else None,
        date_overrides=[key for key, value in start_end.items() if value],
    )
    db.add(contract)
    _flush_contract(db, contract)
    document = None
    if file:
        document = enqueue_upload(db, user, contract, file, kind, formal_status, effective_date,
                                  visibility, populate_contract=True)
    _audit(db, user, "contract", contract.id, "contrato_criado", _metadata(db, contract))
    return contract, document


def contratos_router(contract_detail):
    router = APIRouter(prefix="/api")

    @router.post("/contracts", status_code=201)
    def create_contract(
        company_id: Annotated[int, Form()],
        code: Annotated[Title | None, Form(max_length=80)] = None,
        title: Annotated[Title | None, Form()] = None,
        supplier: Annotated[SupplierName | None, Form()] = None,
        start_date: Annotated[date | None, Form()] = None,
        end_date: Annotated[date | None, Form()] = None,
        file: Annotated[UploadFile | None, File()] = None,
        db: Session = Depends(get_db),
        user: User = Depends(editors),
    ):
        company = visible_company(db, user, company_id)
        contract, _ = create_contract_record(
            db, user, company, code=code, title=title, supplier=supplier, start_date=start_date,
            end_date=end_date, file=file,
        )
        db.commit()
        return contract_detail(contract.id, db=db, user=user)

    @router.patch("/contracts/{contract_id}")
    def edit_contract(contract_id: int, payload: ContractEdit, db: Session = Depends(get_db),
                      user: User = Depends(editors)):
        contract = get_contract(db, user, contract_id, lock=True)
        before = _metadata(db, contract)
        fields = payload.model_dump(exclude_unset=True)
        if "stage" in fields and fields["stage"] is None:
            raise HTTPException(status_code=422, detail="Etapa inválida.")
        contract.metadata_pending = [key for key in contract.metadata_pending or [] if key not in fields]
        analysis_needed = False
        stage_changed = False
        if {"start_date", "end_date"}.intersection(fields):
            for row in db.query(DateOverride).filter_by(contract_id=contract.id, revoked_at=None):
                field = DATE_FIELDS.get(row.campo)
                if field in fields and fields[field] != row.valor:
                    raise HTTPException(status_code=409, detail="Altere a data pelo ajuste manual vigente.")
        for key, value in fields.items():
            if key == "supplier":
                supplier = supplier_by_name(db, value)
                contract.supplier_id = supplier.id if supplier else None
            elif key == "stage":
                if value != contract.stage:
                    old_stage = contract.stage
                    contract.stage = value
                    stage_changed = True
                    _audit(db, user, "contract", contract.id, "etapa", {
                        "de": old_stage, "para": value,
                    })
            elif key == "code":
                if value is None:
                    raise HTTPException(status_code=422, detail="Informe o código do contrato.")
                if value != contract.code:
                    contract.previous_codes = list(dict.fromkeys([*(contract.previous_codes or []), contract.code]))
                    contract.code = value
            else:
                if key in ("start_date", "end_date") and getattr(contract, key) != value:
                    set_contract_date(contract, key, value)
                    analysis_needed = True
                else:
                    setattr(contract, key, value or None)
        _flush_contract(db, contract)
        if any(key != "stage" for key in fields) or not stage_changed:
            _audit(db, user, "contract", contract.id, "contrato_editado",
                   {"before": before, "after": _metadata(db, contract)})
        finish_contract_edit(db, contract, recalculate=analysis_needed)
        return contract_detail(contract.id, db=db, user=user)

    @router.delete("/contracts/{contract_id}", status_code=204)
    def remove_contract(contract_id: int, db: Session = Depends(get_db), user: User = Depends(editors)):
        contract = get_contract(db, user, contract_id, lock=True)
        contract.archived_at = datetime.now(timezone.utc)
        _audit(db, user, "contract", contract.id, "contrato_removido", _metadata(db, contract))
        db.commit()

    @router.delete("/documents/{document_id}", status_code=204)
    def remove_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(editors)):
        contract_id = db.query(Document.contract_id).filter_by(id=document_id, archived_at=None).scalar()
        contract = get_contract(db, user, contract_id, lock=True)
        document = db.query(Document).filter_by(
            id=document_id, contract_id=contract.id, archived_at=None
        ).first()
        if not document:
            raise HTTPException(status_code=404, detail="Recurso não encontrado.")
        document.archived_at = datetime.now(timezone.utc)
        _audit(db, user, "document", document.id, "documento_removido",
               {"filename": document.filename, "contract_id": contract.id})
        db.flush()
        _analyze_contract(db, contract)

    return router
