import json
import os
import re
import time
import unicodedata
from datetime import date
from pathlib import Path

from .models import AmendmentLink, Clause, DocumentExtraction, DocumentFact


PROMPT_VERSION = os.getenv("EXTRACT_PROMPT_VERSION", "v1")
MODEL_ID = os.getenv(
    "BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
)
_ROOTS = (Path(__file__).resolve().parents[2], Path(__file__).resolve().parents[1])
_PROJECT_ROOT = next(
    (root for root in _ROOTS if (root / "data" / "seed" / "dataset.json").exists()),
    _ROOTS[0],
)
SEED_CACHE_DIR = _PROJECT_ROOT / "data" / "seed" / "extraction_cache"


def normalize_text(value):
    value = unicodedata.normalize("NFD", value or "")
    value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    return " ".join(value.casefold().split())


def quote_range(page_text, quote):
    normalized = []
    offsets = []
    previous_space = False
    for index, original in enumerate(page_text or ""):
        decomposed = unicodedata.normalize("NFD", original)
        plain = "".join(char for char in decomposed if unicodedata.category(char) != "Mn")
        for char in plain.casefold():
            if char.isspace():
                if normalized and not previous_space:
                    normalized.append(" ")
                    offsets.append(index)
                previous_space = True
            else:
                normalized.append(char)
                offsets.append(index)
                previous_space = False
    needle = normalize_text(quote)
    start = "".join(normalized).find(needle)
    if start < 0 or not needle:
        return None
    end = start + len(needle) - 1
    return {"start": offsets[start], "end": offsets[end] + 1, "quote": quote}


def clause_chunks(page_text):
    chunks = []
    for page_number, text in enumerate(page_text, 1):
        matches = list(re.finditer(
            r"(?im)^\s*((?:CLÁUSULA|CLAUSULA)\s+[\w.º°-]+|(?:\d+\.)+\d*)\s*[-–.:]?\s*.*$",
            text,
        ))
        if not matches:
            if text.strip():
                chunks.append({"page": page_number, "clause_ref": f"p.{page_number}", "text": text.strip()})
            continue
        preamble = text[:matches[0].start()].strip()
        if preamble:
            chunks.append({"page": page_number, "clause_ref": f"p.{page_number}", "text": preamble})
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            ref = match.group(1).strip()
            content = text[match.start():end].strip()
            chunks.append({"page": page_number, "clause_ref": ref, "text": content})
    return chunks


def _tool_input(response, expected_name):
    for block in response.get("output", {}).get("message", {}).get("content", []):
        tool = block.get("toolUse")
        if tool and tool.get("name") == expected_name:
            return tool.get("input", {})
    raise ValueError("A resposta do Bedrock não incluiu o registro de fatos esperado.")


def bedrock_client():
    import boto3

    return boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "us-east-1"))


def _call_extractor(chunks):
    prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "extract.md")
    schema_path = os.path.join(os.path.dirname(__file__), "prompts", "extract_schema.json")
    with open(prompt_path, encoding="utf-8") as prompt_file:
        prompt = prompt_file.read()
    with open(schema_path, encoding="utf-8") as schema_file:
        schema = json.load(schema_file)
    tool_name = schema.get("name", "registrar_fatos")
    body = "\n\n".join(
        f"[Página {chunk['page']} — {chunk['clause_ref']}]\n{chunk['text']}" for chunk in chunks
    )
    client = bedrock_client()
    request = {
        "modelId": MODEL_ID,
        "system": [{"text": prompt}],
        "messages": [{"role": "user", "content": [{"text": body}]}],
        "toolConfig": {
            "tools": [{
                "toolSpec": {
                    "name": tool_name,
                    "description": schema.get("description", ""),
                    "inputSchema": {"json": schema["input_schema"]},
                }
            }],
            "toolChoice": {"tool": {"name": tool_name}},
        },
    }
    for attempt in range(3):
        try:
            response = client.converse(**request)
            break
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            throttled = any(token in code.casefold() for token in (
                "throttl", "toomanyrequests", "serviceunavailable"
            ))
            if not throttled or attempt == 2:
                raise
            time.sleep(0.5 * (2 ** attempt))
    return _tool_input(response, tool_name), response.get("usage", {})


def _verify(quote, page_text):
    return bool(quote) and normalize_text(quote) in normalize_text(page_text)


def _load_seed_fixture(sha256):
    path = SEED_CACHE_DIR / f"{sha256}.json"
    if not path.exists():
        return None
    fixture = json.loads(path.read_text(encoding="utf-8"))
    if fixture.get("sha256") != sha256 or fixture.get("prompt_version") != PROMPT_VERSION:
        return None
    if not isinstance(fixture.get("raw_json"), dict):
        raise ValueError(f"Cache de extração inválido: {path}")
    return fixture


def extract_and_save(db, document, page_texts):
    chunks = clause_chunks(page_texts)
    db.query(Clause).filter(Clause.document_id == document.id).delete()
    db.add_all([
        Clause(document_id=document.id, page=chunk["page"], clause_ref=chunk["clause_ref"], text=chunk["text"])
        for chunk in chunks
    ])
    db.flush()

    cached = (
        db.query(DocumentExtraction)
        .filter_by(sha256=document.sha256, prompt_version=PROMPT_VERSION)
        .order_by(DocumentExtraction.id.desc())
        .first()
    )
    if cached:
        extracted = cached.raw_json
        model_id = cached.model_id
        usage = {}
    else:
        fixture = _load_seed_fixture(document.sha256)
        if fixture:
            extracted = fixture["raw_json"]
            model_id = fixture.get("model_id") or MODEL_ID
            usage = {}
        else:
            extracted, usage = _call_extractor(chunks)
            model_id = MODEL_ID
        db.add(DocumentExtraction(
            document_id=document.id,
            sha256=document.sha256,
            prompt_version=PROMPT_VERSION,
            model_id=model_id,
            raw_json=extracted,
        ))
        db.flush()

    db.query(DocumentFact).filter(DocumentFact.document_id == document.id).delete()
    page_map = {index: text for index, text in enumerate(page_texts, 1)}
    facts = extracted.get("fatos", [])
    for fact in facts:
        page = int(fact.get("pagina") or 1)
        quote = fact.get("trecho", "")
        db.add(DocumentFact(
            document_id=document.id,
            category=fact["categoria"],
            value_json=fact.get("valor") or {},
            quote=quote,
            page=page,
            clause_ref=fact.get("clausula") or f"p.{page}",
            quote_verified=_verify(quote, page_map.get(page, "")),
        ))

    details = extracted.get("documento") or {}
    document.extracted_kind = details.get("tipo")
    document.extracted_formalized = details.get("formalizado")
    document.changed_clauses_json = details.get("clausulas_alteradas", [])
    expected_formalized = document.formal_status in ("formalizado", "assinado")
    mismatches = []
    if (details.get("tipo") and details["tipo"] != document.kind
            and (expected_formalized or details.get("formalizado") is True)):
        mismatches.append(f"tipo informado: {document.kind}; extraído: {details['tipo']}")
    if isinstance(details.get("formalizado"), bool) and details["formalizado"] != expected_formalized:
        status = "formalizado" if details["formalizado"] else "não formalizado"
        mismatches.append(f"formalização informada: {document.formal_status}; extraída: {status}")
    document.extraction_warning = (
        "Divergência entre cadastro e conteúdo do documento (" + "; ".join(mismatches) + ")."
        if mismatches else None
    )
    effective_date = details.get("data_vigencia")
    if effective_date and not document.effective_date_override:
        document.effective_date = date.fromisoformat(effective_date)
    document.amendment_number = details.get("numero_aditivo")
    document.documents_referenced = extracted.get("documentos_referenciados", [])
    document.documents_referenced_missing = []
    if document.kind == "aditivo":
        db.query(AmendmentLink).filter_by(document_id=document.id).delete()
        db.add(AmendmentLink(
            document_id=document.id,
            target_contract_code=details.get("contrato_referenciado"),
            amendment_number=details.get("numero_aditivo"),
            effective_date=document.effective_date,
            categories_changed=list(dict.fromkeys(f.get("categoria") for f in facts)),
        ))
    return model_id, usage
