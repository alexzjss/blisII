from __future__ import annotations

from contextlib import asynccontextmanager
import contextvars
import json
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse
from starlette.routing import Route

from . import agent
from .db import get_db
from .models import AuditEvent, Contract, User
from .security import (
    MCP_TOKEN_TTL_HOURS,
    assigned_company_ids,
    create_mcp_token,
    decode_mcp_token,
    get_current_user,
)

router = APIRouter()

_mcp_request_ctx: contextvars.ContextVar[tuple[Session, User] | None] = contextvars.ContextVar(
    "klauz_mcp_request_ctx",
    default=None,
)

_DISCLAIMER = (
    "Cite sempre as fontes usando o campo evidence.id retornado. "
    "Os resultados são contexto documental para apoio e não constituem parecer jurídico."
)


@router.post("/api/mcp/token")
def issue_mcp_token(user: User = Depends(get_current_user)):
    token = create_mcp_token(user)
    return {
        "token": token,
        "expires_in": MCP_TOKEN_TTL_HOURS * 3600,
        "scope": "mcp",
        "url": "/mcp",
    }


def _resolve_audit_contract(db: Session, user: User, contrato_arg: str | None) -> Contract | None:
    if not contrato_arg:
        return None
    company_ids = assigned_company_ids(db, user)
    if not company_ids:
        return None
    try:
        return agent._contract(db, company_ids, str(contrato_arg))
    except HTTPException:
        return None


def _write_mcp_audit(
    db: Session,
    user: User,
    tool_name: str,
    contrato_arg: str | None,
    contract: Contract | None,
    *,
    ok: bool,
    error: str | None = None,
) -> None:
    data: dict[str, Any] = {
        "tool": tool_name,
        "user_id": user.id,
        "usuario": user.name,
        "ok": ok,
    }
    if contract is not None:
        data["contract_id"] = contract.id
        data["contract_code"] = contract.code
        data["contrato"] = contract.code
        data["company_id"] = contract.company_id
    else:
        if contrato_arg:
            data["contrato"] = str(contrato_arg)
        if user.company_id is not None:
            data["company_id"] = user.company_id
    if error:
        data["error"] = error
    db.add(
        AuditEvent(
            entity="mcp",
            entity_id=contract.id if contract is not None else 0,
            action="mcp",
            actor_id=user.id,
            data_json=data,
        )
    )
    db.commit()


def _run_mcp_tool(tool_name: str, args: dict[str, Any]) -> str:
    ctx = _mcp_request_ctx.get()
    if ctx is None:
        raise ValueError("Autenticação MCP necessária.")
    db, user = ctx
    contrato_arg = args.get("contrato")
    contract = _resolve_audit_contract(db, user, contrato_arg) if contrato_arg else None
    try:
        result = agent.execute_tool(db, user, tool_name, args)
    except HTTPException as exc:
        _write_mcp_audit(db, user, tool_name, contrato_arg, contract, ok=False, error=str(exc.detail))
        raise ValueError(str(exc.detail)) from exc
    _write_mcp_audit(db, user, tool_name, contrato_arg, contract, ok=True)
    return json.dumps(result, ensure_ascii=False)


class _MCPAuthASGI:
    def __init__(self, api: FastAPI, inner_app):
        self.api = api
        self.inner_app = inner_app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.inner_app(scope, receive, send)
            return

        auth_header = ""
        for key, value in scope.get("headers") or []:
            if key.lower() == b"authorization":
                auth_header = value.decode("latin-1")
                break

        token = auth_header.removeprefix("Bearer ").strip() if auth_header.startswith("Bearer ") else ""
        if not token:
            response = JSONResponse(
                {"detail": "Autenticação MCP necessária."},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        db_provider = self.api.dependency_overrides.get(get_db, get_db)
        db_gen = db_provider()
        db = next(db_gen)
        try:
            user = decode_mcp_token(token, db)
            if not user:
                response = JSONResponse(
                    {"detail": "Token MCP inválido ou expirado."},
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                )
                await response(scope, receive, send)
                return

            ctx_token = _mcp_request_ctx.set((db, user))
            try:
                forwarded_scope = dict(scope, path="/", raw_path=b"/")
                await self.inner_app(forwarded_scope, receive, send)
            finally:
                _mcp_request_ctx.reset(ctx_token)
        finally:
            try:
                next(db_gen)
            except StopIteration:
                pass


class MCPMount:
    def __init__(self, mcp: FastMCP, auth_wrapper: _MCPAuthASGI):
        self.mcp = mcp
        self.auth_wrapper = auth_wrapper

    @asynccontextmanager
    async def run_lifespan(self):
        self.mcp._session_manager = None
        self.auth_wrapper.inner_app = self.mcp.streamable_http_app()
        async with self.mcp.session_manager.run():
            yield


def mount_mcp_server(api: FastAPI) -> MCPMount:
    mcp = FastMCP(
        name="Klauz",
        instructions=(
            "Servidor MCP somente leitura do Klauz para consulta ao contexto contratual "
            "no escopo autorizado do usuário autenticado. "
            + _DISCLAIMER
        ),
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @mcp.tool(
        name="listar_carteira",
        description=(
            "Lista os contratos e regras visíveis na carteira permitida ao usuário autenticado. "
            + _DISCLAIMER
        ),
    )
    def listar_carteira() -> str:
        return _run_mcp_tool("listar_carteira", {})

    @mcp.tool(
        name="consultar_regra",
        description=(
            "Consulta uma regra estruturada de um contrato no escopo do usuário "
            "(categorias: vigencia, renovacao, aviso_nao_renovacao, rescisao, limitacao_responsabilidade). "
            + _DISCLAIMER
        ),
    )
    def consultar_regra(contrato: str, categoria: str) -> str:
        return _run_mcp_tool("consultar_regra", {"contrato": contrato, "categoria": categoria})

    @mcp.tool(
        name="consultar_historico",
        description=(
            "Consulta o histórico de publicações e registros acessíveis de um contrato no escopo do usuário. "
            + _DISCLAIMER
        ),
    )
    def consultar_historico(contrato: str) -> str:
        return _run_mcp_tool("consultar_historico", {"contrato": contrato})

    @mcp.tool(
        name="buscar_nos_documentos",
        description=(
            "Busca trechos literais em documentos visíveis ao usuário autenticado, "
            "opcionalmente filtrados por contrato (código ou fornecedor). "
            + _DISCLAIMER
        ),
    )
    def buscar_nos_documentos(consulta: str, contrato: str | None = None) -> str:
        args: dict[str, Any] = {"consulta": consulta}
        if contrato:
            args["contrato"] = contrato
        return _run_mcp_tool("buscar_nos_documentos", args)

    mcp_http_app = mcp.streamable_http_app()
    wrapped = _MCPAuthASGI(api, mcp_http_app)
    methods = ["GET", "POST", "DELETE", "OPTIONS"]
    api.router.routes.append(Route("/mcp", endpoint=wrapped, methods=methods))
    api.router.routes.append(Route("/mcp/", endpoint=wrapped, methods=methods))
    return MCPMount(mcp, wrapped)
