import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, SecretStr, StringConstraints
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuditEvent, Company, Contract, LawyerAssignment, User
from .security import hash_password, require_role


class AdminRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def validated(request: Request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                errors = [{"loc": error["loc"], "msg": "Valor inválido ou ausente."} for error in exc.errors()]
                raise HTTPException(status_code=422, detail=errors) from None

        return validated


admin = require_role("admin")
router = APIRouter(prefix="/api/admin", route_class=AdminRoute, dependencies=[Depends(admin)])
Nome = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
Cnpj = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255,
                                        pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]
Perfil = Literal["advogado", "cliente", "admin"]


class EmpresaCreate(BaseModel):
    nome: Nome
    cnpj: Cnpj


class EmpresaEdit(BaseModel):
    nome: Nome | None = None
    cnpj: Cnpj | None = None
    ativa: bool | None = None


class UsuarioCreate(BaseModel):
    nome: Nome
    email: Email
    perfil: Perfil
    empresa_id: int | None = None
    senha: SecretStr | None = None


class UsuarioEdit(BaseModel):
    nome: Nome | None = None
    perfil: Perfil | None = None
    empresa_id: int | None = None
    ativo: bool | None = None


class AtribuicoesEdit(BaseModel):
    empresa_ids: list[int]


def _get(db, model, record_id):
    row = db.get(model, record_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    return row


def _audit(db, actor, entity, record_id, action, **data):
    db.add(AuditEvent(entity=entity, entity_id=record_id, action=action, actor_id=actor.id, data_json=data))


def _flush_unique(db, detail):
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=detail) from exc


def _counts(db, column):
    return dict(db.query(column, func.count()).group_by(column).all())


def _empresas(db, companies):
    contratos = _counts(db, Contract.company_id)
    usuarios = _counts(db, User.company_id)
    advogados = _counts(db, LawyerAssignment.company_id)
    return [{"id": c.id, "nome": c.name, "cnpj": c.cnpj, "ativa": c.active,
             "contratos": contratos.get(c.id, 0), "usuarios": usuarios.get(c.id, 0),
             "advogados": advogados.get(c.id, 0)} for c in companies]


def _assignments(db):
    by_lawyer = {}
    for lawyer_id, company_id in db.query(LawyerAssignment.lawyer_id, LawyerAssignment.company_id).order_by(
        LawyerAssignment.company_id
    ):
        by_lawyer.setdefault(lawyer_id, []).append(company_id)
    return by_lawyer


def _usuarios(db, users):
    companies = dict(db.query(Company.id, Company.name).all())
    assignments = _assignments(db)
    return [{"id": u.id, "nome": u.name, "email": u.email, "perfil": u.role,
             "empresa_id": u.company_id, "empresa": companies.get(u.company_id), "ativo": u.active,
             "empresas_atribuidas": assignments.get(u.id, []) if u.role == "advogado" else []}
            for u in users]


def _validate_company(db, role, company_id):
    if role == "cliente":
        if company_id is None:
            raise HTTPException(status_code=400, detail="Informe a empresa do cliente.")
        _get(db, Company, company_id)
    elif company_id is not None:
        raise HTTPException(status_code=400, detail="Apenas clientes podem ter uma empresa vinculada.")


def _changes(payload, nullable=()):
    changes = payload.model_dump(exclude_unset=True)
    if any(value is None and field not in nullable for field, value in changes.items()):
        raise HTTPException(status_code=422, detail="Não informe valores nulos para estes campos.")
    return changes


@router.get("/empresas")
def list_empresas(db: Session = Depends(get_db)):
    return _empresas(db, db.query(Company).order_by(Company.id).all())


@router.post("/empresas", status_code=201)
def create_empresa(payload: EmpresaCreate, db: Session = Depends(get_db), user: User = Depends(admin)):
    company = Company(name=payload.nome, cnpj=payload.cnpj)
    db.add(company)
    _flush_unique(db, "CNPJ já cadastrado.")
    _audit(db, user, "company", company.id, "empresa_criada", company_id=company.id, **payload.model_dump())
    db.commit()
    return _empresas(db, [company])[0]


@router.patch("/empresas/{empresa_id}")
def edit_empresa(empresa_id: int, payload: EmpresaEdit, db: Session = Depends(get_db), user: User = Depends(admin)):
    company = _get(db, Company, empresa_id)
    changes = _changes(payload)
    for field, attr in {"nome": "name", "cnpj": "cnpj", "ativa": "active"}.items():
        if field in changes:
            setattr(company, attr, changes[field])
    _flush_unique(db, "CNPJ já cadastrado.")
    _audit(db, user, "company", company.id, "empresa_alterada", company_id=company.id, **changes)
    db.commit()
    return _empresas(db, [company])[0]


@router.get("/usuarios")
def list_usuarios(db: Session = Depends(get_db)):
    return _usuarios(db, db.query(User).order_by(User.id).all())


@router.post("/usuarios", status_code=201)
def create_usuario(payload: UsuarioCreate, db: Session = Depends(get_db), user: User = Depends(admin)):
    if payload.perfil != "cliente" and "empresa_id" in payload.model_fields_set:
        raise HTTPException(status_code=400, detail="Apenas clientes podem ter uma empresa vinculada.")
    _validate_company(db, payload.perfil, payload.empresa_id)
    temporary = secrets.token_urlsafe(18) if payload.senha is None else None
    password = temporary if temporary is not None else payload.senha.get_secret_value()
    if len(password) < 8 or len(password.encode()) > 72:
        raise HTTPException(status_code=422, detail="A senha deve ter ao menos 8 caracteres e no máximo 72 bytes.")
    new_user = User(name=payload.nome, email=payload.email.lower(), role=payload.perfil,
                    company_id=payload.empresa_id, password_hash=hash_password(password))
    db.add(new_user)
    _flush_unique(db, "E-mail já cadastrado.")
    _audit(db, user, "user", new_user.id, "usuario_criado", nome=new_user.name, email=new_user.email,
           perfil=new_user.role, empresa_id=new_user.company_id)
    db.commit()
    result = _usuarios(db, [new_user])[0]
    if temporary is not None:
        result["senha_temporaria"] = temporary
    return result


@router.patch("/usuarios/{usuario_id}")
def edit_usuario(usuario_id: int, payload: UsuarioEdit, db: Session = Depends(get_db), user: User = Depends(admin)):
    active_admins = db.query(User).filter_by(role="admin", active=True).order_by(User.id).with_for_update().all()
    if user.id not in {row.id for row in active_admins}:
        raise HTTPException(status_code=403, detail="Acesso não permitido.")
    target = db.get(User, usuario_id, with_for_update=True, populate_existing=True)
    if target is None:
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    changes = _changes(payload, nullable=("empresa_id",))
    role = changes.get("perfil", target.role)
    active = changes.get("ativo", target.active)
    company_id = changes.get("empresa_id", target.company_id if role == "cliente" else None)
    if target.id == user.id and not active:
        raise HTTPException(status_code=400, detail="Você não pode desativar o próprio usuário.")
    if target.role == "admin" and target.active and (not active or role != "admin") and len(active_admins) == 1:
        raise HTTPException(status_code=400, detail="Não é possível remover o último administrador ativo.")
    _validate_company(db, role, company_id)
    if target.role == "advogado" and role != "advogado":
        db.query(LawyerAssignment).filter_by(lawyer_id=target.id).delete()
    if (role, active, company_id) != (target.role, target.active, target.company_id):
        target.token_version += 1
    target.name = changes.get("nome", target.name)
    target.role, target.active, target.company_id = role, active, company_id
    _audit(db, user, "user", target.id, "usuario_alterado", **changes)
    db.commit()
    return _usuarios(db, [target])[0]


@router.post("/usuarios/{usuario_id}/redefinir-senha")
def reset_password(usuario_id: int, db: Session = Depends(get_db), user: User = Depends(admin)):
    target = db.get(User, usuario_id, with_for_update=True, populate_existing=True)
    if target is None:
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    temporary = secrets.token_urlsafe(18)
    target.password_hash = hash_password(temporary)
    target.token_version += 1
    _audit(db, user, "user", target.id, "senha_redefinida")
    db.commit()
    return {"senha_temporaria": temporary}


@router.get("/atribuicoes")
def list_atribuicoes(db: Session = Depends(get_db)):
    assignments = _assignments(db)
    return [{"advogado_id": lawyer.id, "advogado": lawyer.name, "empresa_ids": assignments.get(lawyer.id, [])}
            for lawyer in db.query(User).filter_by(role="advogado").order_by(User.id)]


@router.put("/atribuicoes/{lawyer_id}")
def edit_atribuicoes(lawyer_id: int, payload: AtribuicoesEdit,
                     db: Session = Depends(get_db), user: User = Depends(admin)):
    lawyer = db.get(User, lawyer_id, with_for_update=True, populate_existing=True)
    if lawyer is None:
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    if lawyer.role != "advogado":
        raise HTTPException(status_code=400, detail="O usuário deve ter o perfil advogado.")
    ids = sorted(set(payload.empresa_ids))
    if db.query(Company.id).filter(Company.id.in_(ids)).count() != len(ids):
        raise HTTPException(status_code=404, detail="Empresa não encontrada.")
    db.query(LawyerAssignment).filter_by(lawyer_id=lawyer.id).delete()
    db.add_all(LawyerAssignment(lawyer_id=lawyer.id, company_id=company_id) for company_id in ids)
    _audit(db, user, "lawyer_assignment", lawyer.id, "atribuicao_alterada", empresa_ids=ids)
    db.commit()
    return {"advogado_id": lawyer.id, "advogado": lawyer.name, "empresa_ids": ids}
