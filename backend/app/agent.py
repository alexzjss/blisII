import json
import os
import re
import time

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import AgentTrace, AnalysisRun, Company, Contract, Finding, Publication, Supplier
from .security import assigned_company_ids

CATEGORIES = ("vigencia", "renovacao", "aviso_nao_renovacao", "rescisao", "limitacao_responsabilidade")
FALLBACK = "IA indisponível no momento; os dados publicados continuam disponíveis abaixo."

TOOL_SPECS = [
    {"toolSpec": {"name": "listar_carteira", "description": "Lista a carteira permitida ao usuário.", "inputSchema": {"json": {"type": "object", "properties": {}, "required": []}}}},
    {"toolSpec": {"name": "consultar_regra", "description": "Consulta uma regra de contrato sob o escopo do usuário.", "inputSchema": {"json": {"type": "object", "properties": {"contrato": {"type": "string"}, "categoria": {"type": "string", "enum": list(CATEGORIES)}}, "required": ["contrato", "categoria"]}}}},
    {"toolSpec": {"name": "consultar_historico", "description": "Consulta publicações e histórico acessíveis do contrato.", "inputSchema": {"json": {"type": "object", "properties": {"contrato": {"type": "string"}}, "required": ["contrato"]}}}},
]


def _contract(db, user, query):
    company_ids = assigned_company_ids(db, user)
    contract = (
        db.query(Contract).join(Supplier).filter(
            Contract.company_id.in_(company_ids),
            (Contract.code.ilike(f"%{query}%") | Supplier.name.ilike(f"%{query}%")),
        ).first()
    )
    if not contract:
        raise HTTPException(status_code=404, detail="Contrato não encontrado.")
    return contract


def execute_tool(db: Session, user, name, args):
    company_ids = assigned_company_ids(db, user)
    client = user.role == "cliente"
    if name == "listar_carteira":
        rows = []
        contracts = db.query(Contract).filter(Contract.company_id.in_(company_ids)).all()
        for contract in contracts:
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
                    if finding:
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
                    "evidence": current.evidence_json if current else [],
                }
            rows.append({"code": contract.code, "supplier": supplier.name if supplier else None,
                         "title": contract.title, "categorias": values})
        return rows
    if name == "consultar_regra":
        contract = _contract(db, user, args["contrato"])
        category = args["categoria"]
        if category not in CATEGORIES:
            raise HTTPException(status_code=400, detail="Categoria inválida.")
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
            current = finding or publication
        if current is None:
            return {"contrato": contract.code, "categoria": category, "valor": None,
                    "status": "revisao_necessaria", "gap_reason": "Regra ainda não publicada."}
        result = {
            "contrato": contract.code,
            "categoria": category,
            "valor": current.value_json,
            "status": current.status if not isinstance(current, Publication) else "publicado",
            "gap_reason": getattr(current, "gap_reason", None),
            "evidence": current.evidence_json,
            "ignored": getattr(current, "ignored_json", []),
            "calculation": getattr(current, "calculation_json", None),
            "atualizacao_em_revisao": bool(pending),
        }
        if client and pending:
            result["aviso"] = "Há atualização em revisão pelo escritório; a regra publicada pode não estar atual."
        return result
    if name == "consultar_historico":
        contract = _contract(db, user, args["contrato"])
        result = db.query(Publication).filter_by(contract_id=contract.id).order_by(
            Publication.published_at.desc()
        ).all()
        history = [{
            "categoria": row.category, "valor": row.value_json, "status": row.status,
            "publicado_em": row.published_at.isoformat() if row.published_at else None,
        } for row in result]
        if not client:
            findings = db.query(Finding).filter_by(contract_id=contract.id).order_by(Finding.created_at.desc()).all()
            history.extend({"categoria": row.category, "valor": row.value_json,
                            "status": row.status, "gap_reason": row.gap_reason} for row in findings)
        return history
    raise HTTPException(status_code=400, detail="Ferramenta desconhecida.")


def _citation_index(value, index):
    if isinstance(value, dict):
        evidence = value.get("evidence")
        if isinstance(evidence, list):
            for item in evidence:
                if isinstance(item, dict) and item.get("id"):
                    index.setdefault(item["id"], item)
        calculation = value.get("calculation")
        if isinstance(calculation, dict):
            for evidence_id in calculation.get("evidence_ids", []) or []:
                index.setdefault(evidence_id, {"id": evidence_id})
        for key, child in value.items():
            if key != "evidence":
                _citation_index(child, index)
    elif isinstance(value, list):
        for child in value:
            _citation_index(child, index)


def ask_agent(db: Session, user, question, contract_id=None):
    started = time.monotonic()
    tool_calls = []
    fallback = {"answer": FALLBACK, "citations": [], "trace": [], "suggest_question": True}
    try:
        prompt_name = "agent_cliente.md" if user.role == "cliente" else "agent_advogado.md"
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", prompt_name)
        with open(prompt_path, encoding="utf-8") as prompt_file:
            system = prompt_file.read()
        company_id = user.company_id
        if company_id is None and contract_id is not None:
            selected_contract = db.query(Contract).filter_by(id=contract_id).first()
            company_id = selected_contract.company_id if selected_contract else None
        if company_id is None:
            company_id = next(iter(assigned_company_ids(db, user)), None)
        company = db.query(Company).filter_by(id=company_id).first() if company_id else None
        system = system.replace("{empresa}", company.name if company else "carteira autorizada")
        system = system.replace("{usuario}", user.name)
        import boto3

        model_id = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0")
        client = boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "us-east-1"))
        messages = [{"role": "user", "content": [{"text": question}]}]
        for _ in range(5):
            response = client.converse(
                modelId=model_id,
                system=[{"text": system}],
                messages=messages,
                toolConfig={"tools": TOOL_SPECS, "toolChoice": {"auto": {}}},
            )
            assistant = response.get("output", {}).get("message", {})
            messages.append(assistant)
            tool_results = []
            for block in assistant.get("content", []):
                use = block.get("toolUse")
                if not use:
                    continue
                args = use.get("input", {})
                try:
                    result = execute_tool(db, user, use["name"], args)
                except HTTPException as exc:
                    if exc.status_code != 404:
                        raise
                    result = {"aviso": "Contrato não encontrado no contexto autorizado."}
                call = {"name": use["name"], "args": args, "result": result}
                tool_calls.append(call)
                tool_results.append({"toolResult": {
                    "toolUseId": use["toolUseId"],
                    "content": [{"json": {"resultado": result}}],
                }})
            if not tool_results:
                answer = "".join(block.get("text", "") for block in assistant.get("content", []))
                citation_index = {}
                for call in tool_calls:
                    _citation_index(call.get("result"), citation_index)
                citations = []
                for evidence_id in re.findall(r"\[\[fonte:([^\]]+)\]\]", answer):
                    item = citation_index.get(evidence_id)
                    if item and evidence_id not in {row["id"] for row in citations}:
                        citations.append(item)
                return _persist_trace(db, user, contract_id, question, answer, tool_calls, model_id,
                                      time.monotonic() - started, citations)
            messages.append({"role": "user", "content": tool_results})
        raise RuntimeError("Limite de chamadas de ferramenta atingido.")
    except Exception:
        db.rollback()
        return _persist_trace(db, user, contract_id, question, FALLBACK, tool_calls, None,
                              time.monotonic() - started, [], suggest=True)


def _persist_trace(db, user, contract_id, question, answer, tool_calls, model_id, duration, citations, suggest=False):
    db.add(AgentTrace(
        user_id=user.id,
        company_id=user.company_id if user.role == "cliente" else None,
        contract_id=contract_id,
        question=question,
        tool_calls_json=tool_calls,
        answer=answer,
        model_id=model_id,
        duration_ms=int(duration * 1000),
    ))
    db.commit()
    return {"answer": answer, "citations": citations, "trace": tool_calls,
            "suggest_question": suggest}
