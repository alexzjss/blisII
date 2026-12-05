import html
import json
import logging
import os
import re
import time
import unicodedata

from botocore.config import Config
from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import basaltu
from .models import (
    AgentTrace,
    AnalysisRun,
    Clause,
    Company,
    Contract,
    Document,
    DocumentFact,
    Finding,
    NegotiationRecord,
    Publication,
    Supplier,
)
from .resolver import SECURITY_ALERT_REASON
from .routes_datas_alertas import active_dates, date_override_metadata
from .security import archived_document_ids, assigned_company_ids, exclude_archived_sources
from .verification import verify_answer

CATEGORIES = ("vigencia", "renovacao", "aviso_nao_renovacao", "rescisao", "limitacao_responsabilidade")
FALLBACK = "IA indisponível no momento; os dados publicados continuam disponíveis abaixo."
logger = logging.getLogger(__name__)

TOOL_SPECS = [
    {"toolSpec": {"name": "listar_carteira", "description": "Lista a carteira permitida ao usuário.", "inputSchema": {"json": {"type": "object", "properties": {}, "required": []}}}},
    {"toolSpec": {"name": "consultar_regra", "description": "Consulta uma regra de contrato sob o escopo do usuário.", "inputSchema": {"json": {"type": "object", "properties": {"contrato": {"type": "string"}, "categoria": {"type": "string", "enum": list(CATEGORIES)}}, "required": ["contrato", "categoria"]}}}},
    {"toolSpec": {"name": "consultar_historico", "description": "Consulta publicações e histórico acessíveis do contrato.", "inputSchema": {"json": {"type": "object", "properties": {"contrato": {"type": "string"}}, "required": ["contrato"]}}}},
    {"toolSpec": {"name": "buscar_nos_documentos", "description": "Busca trechos literais de documentos visíveis ao usuário. Use para perguntas sobre documentos ou temas fora das regras estruturadas.", "inputSchema": {"json": {"type": "object", "properties": {"consulta": {"type": "string"}, "contrato": {"type": "string"}}, "required": ["consulta"]}}}},
    {"toolSpec": {"name": "pesquisar_legislacao", "description": "Retorna trechos externos. Afirme apenas o conteúdo literal de trechos diretamente pertinentes e cite o ID retornado. Se forem tangenciais, diga que a pesquisa não encontrou regra específica e recomende análise jurídica; não use conhecimento próprio nem extrapole.", "inputSchema": {"json": {"type": "object", "properties": {"consulta": {"type": "string"}, "tipo": {"type": "string", "enum": ["legislacao", "precedentes"], "default": "legislacao"}}, "required": ["consulta"]}}}},
]


def _contract(db, company_ids, query):
    contract = (
        db.query(Contract).outerjoin(Supplier).filter(Contract.archived_at.is_(None),
            Contract.company_id.in_(company_ids),
            (Contract.code.ilike(f"%{query}%") | Supplier.name.ilike(f"%{query}%")),
        ).first()
    )
    if not contract:
        raise HTTPException(status_code=404, detail="Contrato não encontrado.")
    return contract


_SEARCH_STOP_WORDS = {
    "a", "as", "ao", "aos", "com", "da", "das", "de", "do", "dos", "e", "em",
    "o", "os", "para", "por", "que", "sobre", "um", "uma", "documento", "diz",
}


def _search_normalize(value):
    text = unicodedata.normalize("NFD", str(value or "").casefold())
    return "".join(
        character for character in text
        if unicodedata.category(character) != "Mn"
    )


def _search_words(value):
    return re.findall(r"\w+", _search_normalize(value))


def _search_documents(db, user, company_ids, query, contract_query=None, limit=5):
    terms = [
        term for term in _search_words(query)
        if term not in _SEARCH_STOP_WORDS and (len(term) > 1 or term.isdigit())
    ]
    if not company_ids or not terms:
        return {"resultados": []}
    clauses = (
        db.query(Clause, Document)
        .join(Document, Clause.document_id == Document.id)
        .join(Contract, Document.contract_id == Contract.id)
        .filter(
            Contract.company_id.in_(company_ids), Document.company_id == Contract.company_id,
            Contract.archived_at.is_(None), Document.archived_at.is_(None),
            Document.alerta_seguranca.is_(None),
        )
    )
    client_publication_sources = set()
    if user.role == "cliente":
        client_publication_sources = {
            (publication.contract_id, int(evidence["document_id"]))
            for publication in db.query(Publication).join(Contract).filter(
                Contract.company_id.in_(company_ids), Contract.archived_at.is_(None),
                Publication.status.in_(("publicado", "historico")),
            )
            for evidence in publication.evidence_json or []
            if isinstance(evidence, dict) and str(evidence.get("document_id", "")).isdigit()
        }
        published_ids = {document_id for _, document_id in client_publication_sources}
        clauses = clauses.filter(
            Document.company_id == user.company_id,
            Document.visibility == "compartilhado",
            Document.id.in_(published_ids),
        )
    if contract_query:
        contract = _contract(db, company_ids, str(contract_query))
        clauses = clauses.filter(Document.contract_id == contract.id)

    matches = []
    for clause, document in clauses.all():
        if (
            user.role == "cliente"
            and (document.contract_id, document.id) not in client_publication_sources
        ):
            continue
        title_words = set(_search_words(document.title))
        clause_words = set(_search_words(clause.text))
        available_words = title_words | clause_words
        distinct_terms = set(terms)
        count = sum(term in available_words for term in distinct_terms)
        if count < min(2, len(distinct_terms)):
            continue
        score = count / len(distinct_terms)
        if all(term in title_words for term in distinct_terms):
            score += 1
        matches.append((score, clause, document))
    matches.sort(key=lambda match: (-match[0], match[2].id, match[1].id))
    matches = matches[:limit]
    if not matches:
        return {"resultados": []}

    contract_ids = {document.contract_id for _, _, document in matches}
    publication_sources = {
        (publication.contract_id, str(evidence.get("document_id")), publication.status)
        for publication in db.query(Publication).filter(
            Publication.contract_id.in_(contract_ids),
            Publication.status.in_(("publicado", "historico")),
        ).all()
        for evidence in publication.evidence_json or []
    }
    results = []
    for _, clause, document in matches:
        if document.extraction_warning:
            situation = "documento divergente do contrato"
        elif (
            document.kind == "minuta"
            or document.extracted_formalized is False
            or document.formal_status not in ("formalizado", "assinado")
        ):
            situation = "minuta não assinada"
        elif (document.contract_id, str(document.id), "publicado") in publication_sources:
            situation = "regra publicada"
        elif (document.contract_id, str(document.id), "historico") in publication_sources:
            situation = "fonte de publicação histórica"
        else:
            situation = "documento ainda não revisado"
        quote = (clause.text or "")[:600]
        if not quote:
            continue
        evidence = {
            "id": f"{document.id}:{clause.page}:{clause.clause_ref}",
            "document_id": document.id,
            "document_title": document.title,
            "document_kind": document.kind,
            "page": clause.page,
            "clause_ref": clause.clause_ref,
            "quote": quote,
            "quote_verified": quote in clause.text,
        }
        results.append({
            "evidence": evidence,
            "documento": document.title,
            "tipo": document.kind,
            "formal_status": document.formal_status,
            "situacao": situation,
        })
    return {"resultados": results}


def _agent_calculation(db, calculation, evidence):
    if not calculation or not calculation.get("evidence_ids"):
        return calculation
    sources = {source_id: str(source_id).partition(":")[0] for source_id in calculation["evidence_ids"]}
    document_ids = {int(document_id) for document_id in sources.values() if document_id.isdecimal()}
    if not document_ids:
        return calculation
    flagged_ids = {str(row.id) for row in db.query(Document.id).filter(
        Document.id.in_(document_ids), Document.alerta_seguranca.is_not(None),
    )}
    if not flagged_ids:
        return calculation
    inline_ids = {item["id"] for item in evidence if _complete_citation(item)}
    return {
        **calculation,
        "evidence_ids": [
            source_id for source_id, document_id in sources.items()
            if document_id not in flagged_ids or source_id in inline_ids
        ],
    }


def execute_tool(db: Session, user, name, args, *, company_ids=None):
    if company_ids is None:
        company_ids = assigned_company_ids(db, user)
    client = user.role == "cliente"
    if name == "pesquisar_legislacao":
        tipo = args.get("tipo", "legislacao")
        tool_name = "buscar_precedentes" if tipo == "precedentes" else "buscar_legislacao"
        result = basaltu.call_tool(tool_name, {
            "consulta": str(args.get("consulta", "")),
            "limite": 3,
            "resumido": True,
        })
        return _compact_external_results(result, tipo)
    if name == "buscar_nos_documentos":
        return _search_documents(
            db,
            user,
            company_ids,
            str(args.get("consulta", "")),
            args.get("contrato"),
        )
    if name == "listar_carteira":
        rows = []
        contracts = db.query(Contract).filter(Contract.company_id.in_(company_ids), Contract.archived_at.is_(None)).all()
        for contract in contracts:
            archived = archived_document_ids(db, contract.id)
            supplier = db.query(Supplier).filter_by(id=contract.supplier_id).first()
            values = {}
            latest_run = db.query(AnalysisRun).filter_by(contract_id=contract.id).order_by(
                AnalysisRun.seq.desc()
            ).first()
            for category in CATEGORIES:
                publication = (
                    db.query(Publication).filter_by(
                        contract_id=contract.id, category=category, status="publicado"
                    ).first()
                )
                current = publication
                if not client:
                    finding = (
                        db.query(Finding).filter(
                            Finding.contract_id == contract.id,
                            Finding.category == category,
                            Finding.run_id == latest_run.id if latest_run else Finding.run_id.is_(None),
                        ).first()
                    )
                    if finding and finding.gap_reason != SECURITY_ALERT_REASON:
                        current = finding
                pending = db.query(Finding).filter(
                    Finding.contract_id == contract.id,
                    Finding.category == category,
                    Finding.run_id == latest_run.id if latest_run else Finding.run_id.is_(None),
                    Finding.status.in_(["aguardando_revisao", "revisao_necessaria"]),
                ).first()
                values[category] = {
                    "valor": current.value_json if current else None,
                    "preliminar": bool(not client and current and isinstance(current, Finding)),
                    "atualizacao_em_revisao": bool(pending),
                    "evidence": exclude_archived_sources(current.evidence_json, archived) if current else [],
                }
            rows.append({"code": contract.code, "supplier": supplier.name if supplier else None,
                         "title": contract.title, "categorias": values})
        return rows
    if name == "consultar_regra":
        contract = _contract(db, company_ids, args["contrato"])
        category = args["categoria"]
        if category not in CATEGORIES:
            raise HTTPException(status_code=400, detail="Categoria inválida.")
        overrides = active_dates(db, contract.id)
        preferred_fields = {
            "vigencia": ("inicio_vigencia", "termino_vigencia"),
            "aviso_nao_renovacao": ("data_limite_aviso", "termino_vigencia"),
        }.get(category, ())
        if category == "aviso_nao_renovacao":
            selected = next((pair for pair in overrides if pair[0].campo == "data_limite_aviso"), None)
        else:
            selected = None
        if selected is None:
            selected = next((pair for pair in overrides if pair[0].campo in preferred_fields),
                            overrides[0] if overrides else None)
        manual_notice = category == "aviso_nao_renovacao" and selected and selected[0].campo == "data_limite_aviso"
        adjustment = {"ajuste_manual": date_override_metadata(*selected)} if selected else {}
        publication = db.query(Publication).filter_by(
            contract_id=contract.id, category=category, status="publicado"
        ).first()
        latest_run = db.query(AnalysisRun).filter_by(contract_id=contract.id).order_by(
            AnalysisRun.seq.desc()
        ).first()
        pending = db.query(Finding).filter(
            Finding.contract_id == contract.id,
            Finding.category == category,
            Finding.run_id == latest_run.id if latest_run else Finding.run_id.is_(None),
            Finding.status.in_(["aguardando_revisao", "revisao_necessaria"]),
        ).first()
        current = publication
        if not client:
            finding = (
                db.query(Finding).filter(
                    Finding.contract_id == contract.id,
                    Finding.category == category,
                    Finding.run_id == latest_run.id if latest_run else Finding.run_id.is_(None),
                ).first()
            )
            if finding and finding.gap_reason != SECURITY_ALERT_REASON:
                current = finding
        if current is None:
            return {"contrato": contract.code, "categoria": category, "valor": None,
                    "status": "revisao_necessaria", "gap_reason": "Regra ainda não publicada.", **adjustment}
        archived = archived_document_ids(db, contract.id)
        evidence = exclude_archived_sources(current.evidence_json, archived)
        result = {
            "contrato": contract.code,
            "categoria": category,
            "valor": current.value_json,
            "status": current.status if not isinstance(current, Publication) else "publicado",
            "gap_reason": getattr(current, "gap_reason", None),
            "evidence": evidence,
            "ignored": exclude_archived_sources(getattr(current, "ignored_json", []), archived),
            "calculation": None if manual_notice else _agent_calculation(db, current.calculation_json, evidence),
            "atualizacao_em_revisao": bool(pending),
            **adjustment,
        }
        if client and pending:
            result["aviso"] = "Há atualização em revisão pelo escritório; a regra publicada pode não estar atual."
        return result
    if name == "consultar_historico":
        contract = _contract(db, company_ids, args["contrato"])
        result = db.query(Publication).filter_by(contract_id=contract.id).order_by(
            Publication.published_at.desc()
        ).all()
        history = [{
            "categoria": row.category, "valor": row.value_json, "status": row.status,
            "publicado_em": row.published_at.isoformat() if row.published_at else None,
        } for row in result]
        if not client:
            findings = db.query(Finding).filter_by(contract_id=contract.id).order_by(Finding.created_at.desc()).all()
            history.extend({"categoria": row.category,
                            "valor": None if row.gap_reason == SECURITY_ALERT_REASON else row.value_json,
                            "status": row.status, "gap_reason": row.gap_reason} for row in findings)
        negotiations = db.query(NegotiationRecord).filter_by(
            contract_id=contract.id, archived_at=None
        ).order_by(NegotiationRecord.occurred_on.asc(), NegotiationRecord.id.asc()).all()
        return {
            "historico": history,
            "negociacao": [
                {
                    "data": row.occurred_on.isoformat(), "kind": row.kind,
                    "resumo": row.content[:300], "formalizado": False,
                }
                for row in negotiations
                if not client or row.visibility == "compartilhado"
            ],
        }
    raise HTTPException(status_code=400, detail="Ferramenta desconhecida.")


def _id_component(value, fallback):
    normalized = unicodedata.normalize("NFKD", str(value or "").strip())
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", ascii_value)
    return cleaned.strip("_-").lower() or fallback


def _external_rows(result):
    if isinstance(result, list):
        return result
    if not isinstance(result, dict):
        return []
    if isinstance(result.get("text"), str):
        try:
            return _external_rows(json.loads(result["text"]))
        except json.JSONDecodeError:
            return []
    for key in ("resultados", "results", "items", "itens", "leis", "precedentes", "data"):
        if key in result:
            return _external_rows(result[key])
    if any(key in result for key in ("norma", "artigo", "tribunal", "numero", "ementa")):
        return [result]
    return []


def _compact_external_results(result, tipo):
    if isinstance(result, dict) and result.get("erro"):
        return {"erro": result["erro"]}
    rows = []
    for item in _external_rows(result)[:3]:
        if not isinstance(item, dict):
            continue
        norma = item.get("norma") or item.get("lei") or item.get("nome") or item.get("titulo")
        artigo = item.get("artigo") or item.get("dispositivo") or item.get("art")
        tribunal = item.get("tribunal") or item.get("corte") or item.get("orgao")
        numero = item.get("numero") or item.get("processo") or item.get("numero_processo")
        prefix = "prec" if tipo == "precedentes" else "lei"
        label = (
            item.get("rotulo") or item.get("titulo") or item.get("ementa")
            if prefix == "prec"
            else norma or item.get("rotulo") or item.get("titulo")
        )
        existing_id = str(item.get("id") or "")
        if existing_id.startswith(("lei:", "prec:")):
            evidence_id = existing_id
        elif prefix == "prec":
            evidence_id = f"prec:{_id_component(tribunal, 'tribunal')}:{_id_component(numero, 'referencia')}"
        else:
            evidence_id = f"lei:{_id_component(norma, 'norma')}:{_id_component(artigo, 'geral')}"
        trecho = (
            item.get("trecho") or item.get("texto") or item.get("ementa")
            or item.get("resumo") or item.get("excerpt") or ""
        )
        trecho = re.sub(r"\*\*(.*?)\*\*", r"\1", str(trecho))
        trecho = trecho.replace("**", "")[:400]
        link = item.get("link") or item.get("url") or item.get("href") or item.get("fonte_url")
        row = {
            "id": evidence_id,
            "trecho": trecho,
            "link": link,
            "external": True,
            "source": "Basaltu",
        }
        if prefix == "prec":
            row["rotulo"] = str(label or "Referência jurídica")
            if tribunal:
                row["tribunal"] = str(tribunal)
            if numero:
                row["numero"] = str(numero)
        else:
            row["norma"] = str(norma or label or "Referência jurídica")
            if artigo:
                row["artigo"] = str(artigo)
        rows.append(row)
    return rows


def _citation_index(value, index, required_ids):
    if isinstance(value, dict):
        if value.get("external") is True and _complete_citation(value):
            index.setdefault(value["id"], value)
        evidence = value.get("evidence")
        if isinstance(evidence, list):
            for item in evidence:
                if isinstance(item, dict) and _complete_citation(item):
                    index.setdefault(item["id"], item)
        elif isinstance(evidence, dict) and _complete_citation(evidence):
            index.setdefault(evidence["id"], evidence)
        calculation = value.get("calculation")
        if isinstance(calculation, dict):
            required_ids.update(
                str(evidence_id) for evidence_id in calculation.get("evidence_ids", []) or []
                if evidence_id
            )
        for key, child in value.items():
            if key != "evidence":
                _citation_index(child, index, required_ids)
    elif isinstance(value, list):
        for child in value:
            _citation_index(child, index, required_ids)


def _citation_from_database(db, user, evidence_id, *, company_ids=None):
    try:
        document_id, page, clause_ref = evidence_id.split(":", 2)
        document_id = int(document_id)
        page = int(page)
    except (AttributeError, TypeError, ValueError):
        return None
    if company_ids is None:
        company_ids = assigned_company_ids(db, user)
    document = db.query(Document).join(Contract).filter(
        Document.id == document_id, Document.archived_at.is_(None),
        Document.alerta_seguranca.is_(None),
        Contract.archived_at.is_(None), Document.company_id == Contract.company_id,
        Contract.company_id.in_(company_ids),
    ).first()
    if not document:
        return None
    if user.role == "cliente":
        if document.company_id != user.company_id or document.visibility != "compartilhado":
            return None
        publications = db.query(Publication).filter_by(contract_id=document.contract_id).all()
        cited_ids = {
            str(evidence.get("document_id"))
            for publication in publications
            for evidence in publication.evidence_json or []
        }
        if str(document.id) not in cited_ids:
            return None
    fact = db.query(DocumentFact).filter_by(
        document_id=document.id,
        page=page,
        clause_ref=clause_ref,
        quote_verified=True,
    ).first()
    if not fact:
        return None
    return {
        "id": evidence_id,
        "document_id": document.id,
        "document_title": document.title,
        "document_kind": document.kind,
        "page": fact.page,
        "clause_ref": fact.clause_ref,
        "quote": fact.quote,
        "quote_verified": fact.quote_verified,
    }


def _complete_citation(item):
    return bool(
        item
        and item.get("id")
        and (
            (
                item.get("external") is True
                and isinstance(item.get("trecho"), str)
                and item["trecho"].strip()
            )
            or (
                item.get("quote_verified") is True
                and item.get("document_id") is not None
                and item.get("page") is not None
                and isinstance(item.get("quote"), str)
                and item["quote"].strip()
            )
        )
    )


def _document_data(value):
    if isinstance(value, list):
        return [_document_data(item) for item in value]
    if isinstance(value, dict):
        is_document_evidence = value.get("document_id") is not None and not value.get("external")
        return {
            key: (
                f"<documento>{html.escape(child)}</documento>"
                if is_document_evidence and key in ("quote", "trecho") and isinstance(child, str)
                else _document_data(child)
            )
            for key, child in value.items()
        }
    return value


def ask_agent(db: Session, user, question, contract_id=None):
    started = time.monotonic()
    tool_calls = []
    tools_called = []
    fallback = {"answer": FALLBACK, "citations": [], "trace": [], "suggest_question": True}
    company_ids = sorted(set(assigned_company_ids(db, user)))
    if contract_id is not None:
        selected = db.query(Contract).filter(
            Contract.id == contract_id, Contract.company_id.in_(company_ids),
            Contract.archived_at.is_(None),
        ).first()
        if not selected:
            raise HTTPException(status_code=404, detail="Contrato não encontrado.")
        company_ids = [selected.company_id]
    try:
        prompt_name = "agent_cliente.md" if user.role == "cliente" else "agent_advogado.md"
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", prompt_name)
        with open(prompt_path, encoding="utf-8") as prompt_file:
            system = prompt_file.read()
        company_id = next(iter(company_ids), None)
        company = db.query(Company).filter_by(id=company_id).first() if company_id else None
        system = system.replace("{empresa}", company.name if company else "carteira autorizada")
        system = system.replace("{usuario}", user.name)
        import boto3

        model_id = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0")
        client = boto3.client(
            "bedrock-runtime",
            region_name=os.getenv("AWS_REGION", "us-east-1"),
            config=Config(
                retries={"max_attempts": 3, "mode": "adaptive"},
                read_timeout=60,
            ),
        )
        messages = [{"role": "user", "content": [{"text": question}]}]
        for _ in range(5):
            response = client.converse(
                modelId=model_id,
                system=[{"text": system}],
                messages=messages,
                inferenceConfig={"temperature": 0.0},
                toolConfig={"tools": TOOL_SPECS, "toolChoice": {"auto": {}}},
            )
            assistant = response.get("output", {}).get("message", {})
            messages.append(assistant)
            tool_results = []
            for block in assistant.get("content", []):
                use = block.get("toolUse")
                if not use:
                    continue
                tools_called.append(use.get("name"))
                args = use.get("input", {})
                try:
                    result = execute_tool(db, user, use["name"], args, company_ids=company_ids)
                except HTTPException as exc:
                    if exc.status_code != 404:
                        raise
                    result = {"aviso": "Contrato não encontrado no contexto autorizado."}
                call = {"name": use["name"], "args": args, "result": result}
                tool_calls.append(call)
                tool_results.append({"toolResult": {
                    "toolUseId": use["toolUseId"],
                    "content": [{"json": {"resultado": _document_data(result)}}],
                }})
            if not tool_results:
                answer = "".join(block.get("text", "") for block in assistant.get("content", []))
                citation_index = {}
                required_ids = set()
                for call in tool_calls:
                    _citation_index(call.get("result"), citation_index, required_ids)
                for evidence_id in required_ids.difference(citation_index):
                    citation = _citation_from_database(db, user, evidence_id, company_ids=company_ids)
                    if citation:
                        citation_index[evidence_id] = citation
                citations = []
                for evidence_id in re.findall(r"\[\[fonte:([^\]]+)\]\]", answer, re.IGNORECASE):
                    item = citation_index.get(evidence_id)
                    if _complete_citation(item) and evidence_id not in {row["id"] for row in citations}:
                        citations.append(item)
                answer, verification = verify_answer(
                    answer, tool_calls, source_ids={item["id"] for item in citations}
                )
                return _persist_trace(db, user, contract_id, question, answer, tool_calls, model_id,
                                      time.monotonic() - started, citations,
                                      company_ids=company_ids, verification=verification)
            messages.append({"role": "user", "content": tool_results})
        raise RuntimeError("Limite de chamadas de ferramenta atingido.")
    except Exception:
        logger.exception(
            "agent failure; tools_called=%s",
            tools_called,
        )
        db.rollback()
        return _persist_trace(db, user, contract_id, question, FALLBACK, tool_calls, None,
                              time.monotonic() - started, [], company_ids=company_ids, suggest=True,
                              verification={"status": "parcial", "frases_total": 0,
                                            "frases_sem_fonte": []})


def _persist_trace(db, user, contract_id, question, answer, tool_calls, model_id, duration,
                   citations, *, company_ids, suggest=False, verification=None):
    verification = verification or {
        "status": "parcial", "frases_total": 0, "frases_sem_fonte": [],
    }
    forward = suggest or verification["status"] == "parcial"
    trace = AgentTrace(
        user_id=user.id,
        company_id=user.company_id if user.role == "cliente" else None,
        scope_company_ids_json=company_ids,
        contract_id=contract_id,
        question=question,
        tool_calls_json=tool_calls,
        answer=answer,
        model_id=model_id,
        duration_ms=int(duration * 1000),
        verification_json=verification,
    )
    db.add(trace)
    db.commit()
    return {"answer": answer, "citations": citations, "trace": tool_calls,
            "trace_id": trace.id,
            "verificacao": verification, "sugerir_encaminhamento": forward,
            "suggest_question": forward}
