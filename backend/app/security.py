import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models import Company, Document, LawyerAssignment, User

JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-change-me")
JWT_ALGORITHM = "HS256"
MCP_TOKEN_TTL_HOURS = 8


def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password, hashed):
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except (ValueError, TypeError):
        return False


def can_authenticate(db: Session, user: User | None) -> bool:
    if not user or not user.active:
        return False
    if user.role == "cliente":
        company = db.get(Company, user.company_id) if user.company_id is not None else None
        return bool(company and company.active)
    return True


def create_token(user):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user.id), "role": user.role, "ver": user.token_version,
         "iat": now, "exp": now + timedelta(hours=12)},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def create_mcp_token(user):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user.id),
            "role": user.role,
            "ver": user.token_version,
            "scope": "mcp",
            "iat": now,
            "exp": now + timedelta(hours=MCP_TOKEN_TTL_HOURS),
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def decode_mcp_token(token: str, db: Session):
    if not token:
        return None
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("scope") != "mcp":
            return None
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        return None
    user = db.get(User, user_id)
    return user if can_authenticate(db, user) and payload.get("ver", 0) == user.token_version else None


def get_current_user(request: Request, db: Session = Depends(get_db)):
    authorization = request.headers.get("Authorization", "")
    token = authorization.removeprefix("Bearer ").strip() if authorization.startswith("Bearer ") else None
    token = token or request.cookies.get("klauz_session")
    if not token:
        raise HTTPException(status_code=401, detail="Autenticação necessária.")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("scope") == "mcp":
            raise HTTPException(status_code=401, detail="Token MCP não permitido nesta rota.")
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Sessão inválida ou expirada.")
    user = db.query(User).filter_by(id=user_id).first()
    if not can_authenticate(db, user) or payload.get("ver", 0) != user.token_version:
        raise HTTPException(status_code=401, detail="Sessão inválida ou expirada.")
    return user


def assigned_company_ids(db: Session, user: User):
    if user.role == "admin":
        return [row.id for row in db.query(Company.id).all()]
    if user.role == "cliente":
        return [user.company_id] if user.company_id else []
    return [
        row.company_id for row in
        db.query(LawyerAssignment).filter_by(lawyer_id=user.id).all()
    ]


def require_role(*roles):
    def dependency(user=Depends(get_current_user)):
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Acesso não permitido.")
        return user
    return dependency


def visible_company(db: Session, user: User, company_id: int):
    if company_id not in assigned_company_ids(db, user):
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    company = db.query(Company).filter_by(id=company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    return company


def archived_document_ids(db, contract_id):
    return {str(row.id) for row in db.query(Document.id).filter(
        Document.contract_id == contract_id, Document.archived_at.is_not(None)
    )}


def exclude_archived_sources(items, archived):
    return [item for item in items or [] if str(item.get("document_id")) not in archived]
