import hashlib
import io
import json
import logging
import re
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, StrictBool, StringConstraints, model_validator
from sqlalchemy.orm import Session

from . import extraction
from .classification_cache import AmbiguousFilenameError, cache_upload, load_upload
from .db import get_db
from .document_upload import MAX_PDF_BYTES, enqueue_upload, validate_pdf_format
from .models import Company, Contract, Supplier, User
from .routes_contratos import SupplierName, Title, create_contract_record, get_contract
from .security import assigned_company_ids, require_role, visible_company
from .worker import detect_prompt_injection, extract_document_pages


router = APIRouter(prefix="/api/documents")
editors = require_role("advogado", "admin")
logger = logging.getLogger(__name__)
MAX_FILES = 20
CODE_PATTERN = re.compile(r"\bCT-[A-Z]{3}-\d{3}\b")
CNPJ_PATTERN = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
SUGGESTION_FIELDS = ("tipo", "formalizado", "vigencia_inicio", "titulo", "fornecedor")
QUOTED_FIELDS = ("tipo", "formalizado", "vigencia_inicio", "codigo_referenciado")
PROMPT = Path(__file__).with_name("prompts").joinpath("classificar_documento.md").read_text(
    encoding="utf-8"
).rstrip("\n")


class NewContract(BaseModel):
    company_id: int
    title: Title | None = None
    supplier: SupplierName | None = None


class Confirmation(BaseModel):
    sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    arquivo: str | None = None
    contrato_id: int | None = None
    novo_contrato: NewContract | None = None
    tipo: Literal["contrato", "aditivo", "minuta"]
    formalizado: StrictBool
    vigencia_inicio: date | None = None
    visibilidade: Literal["interno", "compartilhado"]

    @model_validator(mode="after")
    def one_destination(self):
        if (self.contrato_id is None) == (self.novo_contrato is None):
            raise ValueError("Informe um contrato existente ou os dados do novo contrato.")
        return self


class ConfirmationBatch(BaseModel):
    itens: list[Confirmation] = Field(min_length=1, max_length=MAX_FILES)


def _classify_with_bedrock(pages):
    text = "\n\n".join(f"[Página {index}]\n{page}" for index, page in enumerate(pages[:6], 1))
    response = extraction.bedrock_client().converse(
        modelId=extraction.MODEL_ID,
        system=[{"text": PROMPT}],
        messages=[{"role": "user", "content": [{"text": text[:12000]}]}],
        inferenceConfig={"temperature": 0},
    )
    output = "".join(block.get("text", "") for block in response["output"]["message"]["content"]).strip()
    if output.startswith("```") and output.endswith("```"):
        output = output.partition("\n")[2].rsplit("```", 1)[0]
    result = json.loads(output)
    if not isinstance(result, dict):
        raise ValueError("Classificação inválida.")
    return result


def _evidence(pages, quote):
    if isinstance(quote, str) and quote.strip():
        for index, page in enumerate(pages, 1):
            match = extraction.quote_range(page, quote)
            if match:
                return {"pagina": index, "trecho": page[match["start"]:match["end"]], "verificado": True}
    return None


def _supplier_evidence(pages, supplier, cnpjs):
    name = extraction.normalize_text(supplier.name)
    if name and any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", extraction.normalize_text(page))
                    for page in pages):
        return _evidence(pages, supplier.name)
    digits = re.sub(r"\D", "", supplier.cnpj or "")
    return _evidence(pages, cnpjs[digits]) if digits in cnpjs else None


def _valid_date(value):
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    return None


def _model_fields(pages):
    try:
        result = _classify_with_bedrock(pages)
    except Exception as exc:
        logger.warning("Classificação Bedrock indisponível (%s)", type(exc).__name__)
        return {}, {}, {}

    quotes = result.get("evidencias")
    quotes = quotes if isinstance(quotes, dict) else {}
    fields, evidence, reasons = {}, {}, {}
    for field in (*SUGGESTION_FIELDS, "codigo_referenciado"):
        value = result.get(field)
        quote = _evidence(pages, quotes.get(field))
        needs_quote = field in QUOTED_FIELDS and value is not None
        if not quote and (needs_quote or quotes.get(field) is not None):
            reasons[field] = "trecho não verificado"
            continue
        if field == "tipo":
            value = value if value in ("contrato", "aditivo", "minuta") else None
        elif field == "formalizado":
            value = value if isinstance(value, bool) else None
        elif field == "vigencia_inicio":
            value = _valid_date(value)
        elif field == "codigo_referenciado":
            value = value.upper() if isinstance(value, str) and CODE_PATTERN.fullmatch(value.upper()) else None
            if value and value not in quote["trecho"].upper():
                reasons[field] = "trecho não verificado"
                continue
        else:
            limit = 240 if field == "titulo" else 180
            value = value.strip()[:limit] or None if isinstance(value, str) else None
        if value is not None:
            fields[field] = value
            if quote:
                evidence[field] = quote
    return fields, evidence, reasons


def _contract_match(rows, codes, supplier_matches, fields):
    model_code = fields.get("codigo_referenciado")
    referenced = codes or ({model_code} if model_code else set())
    matched_codes = {}
    if referenced:
        matches = []
        for row in rows:
            contract = row[0]
            code = next((code for code in (contract.code, *(contract.previous_codes or []))
                         if code in referenced), None)
            if code:
                matched_codes[contract.id] = code
                matches.append(row)
        if codes:
            code_suppliers = [row for row in matches if row[0].supplier_id in supplier_matches]
            matches = code_suppliers or matches
            confidence, reason = "alta", "Código referenciado no documento."
        else:
            confidence, reason = "baixa", "Correspondência pela classificação da IA."
    elif supplier_matches:
        matches = [row for row in rows if row[0].supplier_id in supplier_matches]
        confidence, reason = "media", "Fornecedor identificado no documento."
    else:
        name = extraction.normalize_text(fields.get("fornecedor"))
        matches = [row for row in rows if name and row[2] and extraction.normalize_text(row[2].name) == name]
        confidence, reason = "baixa", "Correspondência pela classificação da IA."
    if len(matches) != 1:
        return None, None
    contract, company, _ = matches[0]
    return {"id": contract.id, "codigo": contract.code, "empresa": company,
            "confianca": confidence, "motivo": reason}, matched_codes.get(contract.id)


def _classify_file(user, file, rows):
    filename = Path(file.filename or "documento.pdf").name
    item = {
        "arquivo": filename, "sha256": None, "paginas": 0, "ocr": False, "alerta_seguranca": None,
        "sugestao": dict.fromkeys(SUGGESTION_FIELDS), "evidencias": {}, "contrato_sugerido": None,
        "novo_contrato": True, "campos_pendentes": [], "erro": None,
    }
    try:
        validate_pdf_format(filename, file.content_type)
        content = file.file.read(MAX_PDF_BYTES + 1)
        pages, ocr = extract_document_pages(content)
    except HTTPException as exc:
        item["erro"] = exc.detail
        return item
    except ValueError as exc:
        item["erro"] = str(exc)
        return item
    except Exception:
        item["erro"] = "Não foi possível ler o PDF."
        return item

    sha256 = hashlib.sha256(content).hexdigest()
    item.update(sha256=sha256, paginas=len(pages), ocr=ocr, alerta_seguranca=detect_prompt_injection(pages))
    codes = set()
    cnpjs = {}
    for page in pages:
        codes.update(CODE_PATTERN.findall(page))
        cnpjs.update((re.sub(r"\D", "", match), match) for match in CNPJ_PATTERN.findall(page))
    suppliers = {supplier.id: supplier for _, _, supplier in rows if supplier}
    supplier_matches = {key: quote for key, supplier in suppliers.items()
                        if (quote := _supplier_evidence(pages, supplier, cnpjs))}

    fields, evidence, reasons = _model_fields(pages)
    match, referenced_code = _contract_match(rows, codes, supplier_matches, fields)
    if len(supplier_matches) == 1:
        supplier_id, quote = next(iter(supplier_matches.items()))
        fields["fornecedor"] = suppliers[supplier_id].name
        evidence["fornecedor"] = quote
    if match and match["confianca"] == "alta":
        evidence["codigo_referenciado"] = _evidence(pages, referenced_code)
    elif not referenced_code:
        evidence.pop("codigo_referenciado", None)
    item["sugestao"].update({field: fields.get(field) for field in SUGGESTION_FIELDS})
    item.update(evidencias=evidence, contrato_sugerido=match, novo_contrato=match is None)
    pending = [field for field in SUGGESTION_FIELDS if field not in fields]
    if not codes and "codigo_referenciado" not in fields:
        pending.append("codigo_referenciado")
    item["campos_pendentes"] = [
        {"campo": field, **({"motivo": reasons[field]} if field in reasons else {})} for field in pending
    ]
    cache_upload(user.id, sha256, filename, content)
    return item


@router.post("/classificar")
def classify_documents(
    files: Annotated[list[UploadFile], File(min_length=1, max_length=MAX_FILES)],
    db: Session = Depends(get_db),
    user: User = Depends(editors),
):
    company_ids = assigned_company_ids(db, user)
    rows = db.query(Contract, Company.name, Supplier).join(
        Company, Company.id == Contract.company_id
    ).outerjoin(Supplier, Supplier.id == Contract.supplier_id).filter(
        Contract.company_id.in_(company_ids), Contract.archived_at.is_(None)
    ).all()
    return [_classify_file(user, file, rows) for file in files]


@router.post("/confirmar")
def confirm_documents(
    batch: ConfirmationBatch,
    db: Session = Depends(get_db),
    user: User = Depends(editors),
):
    prepared = []
    for item in batch.itens:
        contract = company = None
        if item.contrato_id is not None:
            contract = get_contract(db, user, item.contrato_id)
        else:
            company = visible_company(db, user, item.novo_contrato.company_id)
        try:
            cached = load_upload(user.id, item.sha256, item.arquivo)
        except AmbiguousFilenameError as exc:
            raise HTTPException(
                status_code=409, detail="Informe o campo arquivo para diferenciar PDFs idênticos."
            ) from exc
        if cached is None:
            raise HTTPException(status_code=404, detail="Classificação expirada ou não encontrada.")
        prepared.append((item, contract, company, cached))

    results = []
    for item, contract, company, (filename, content) in prepared:
        fields = {
            "kind": item.tipo,
            "formal_status": "formalizado" if item.formalizado else "minuta",
            "effective_date": item.vigencia_inicio,
            "visibility": item.visibilidade,
        }
        file = UploadFile(io.BytesIO(content), filename=filename)
        if contract is None:
            contract, document = create_contract_record(
                db, user, company, title=item.novo_contrato.title, supplier=item.novo_contrato.supplier,
                file=file, **fields,
            )
        else:
            document = enqueue_upload(db, user, contract, file, **fields)
        results.append({"sha256": item.sha256, "document_id": document.id, "contrato_id": contract.id,
                        "status": document.processing_status})
    db.commit()
    return results
