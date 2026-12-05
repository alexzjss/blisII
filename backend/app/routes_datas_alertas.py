from datetime import date, datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, field_validator
from sqlalchemy.orm import Session

from .contract_metadata import extracted_contract_date
from .db import get_db
from .models import ALERT_ANTECEDENCIAS, ALERT_CANAIS, ALERT_CATEGORIAS, AlertConfig, DateOverride, User
from .routes_contratos import DATE_FIELDS, _audit, finish_contract_edit, get_contract, set_contract_date
from .security import get_current_user, visible_company

router = APIRouter(prefix="/api")


def _iso_date(value):
    if isinstance(value, str) and len(value) == 10:
        parsed = date.fromisoformat(value)
        if value == parsed.isoformat():
            return parsed
    raise ValueError("Informe uma data no formato AAAA-MM-DD.")


class DataManualCreate(BaseModel):
    campo: Literal["inicio_vigencia", "termino_vigencia", "data_limite_aviso"]
    valor: Annotated[date, BeforeValidator(_iso_date)]
    justificativa: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10)]


class AlertConfigPut(BaseModel):
    empresa_id: int | None = None
    antecedencias: Annotated[list[Annotated[int, Field(strict=True, ge=0, le=365)]], Field(min_length=1, max_length=6)]
    categorias: list[Literal["aviso_nao_renovacao", "termino_vigencia"]]
    canais: list[Literal["app", "email_simulado"]]
    ativo: bool

    @field_validator("antecedencias")
    @classmethod
    def unique_descending(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("As antecedências devem ser únicas.")
        return sorted(values, reverse=True)


def date_override_metadata(row, author):
    return {"campo": row.campo, "valor": row.valor.isoformat(), "justificativa": row.justificativa,
            "autor": author, "data": row.created_at.isoformat()}


def _date_payload(row, author):
    return {"id": row.id, "contrato_id": row.contract_id, "empresa_id": row.company_id,
            "autor_id": row.author_id, "revogado_em": row.revoked_at,
            **date_override_metadata(row, author)}


def active_dates(db, contract_id):
    return db.query(DateOverride, User.name).join(User, User.id == DateOverride.author_id).filter(
        DateOverride.contract_id == contract_id, DateOverride.revoked_at.is_(None)
    ).order_by(DateOverride.created_at.desc(), DateOverride.id.desc()).all()


def active_notice_override(db, contract_id):
    return db.query(DateOverride, User.name).join(User, User.id == DateOverride.author_id).filter(
        DateOverride.contract_id == contract_id, DateOverride.campo == "data_limite_aviso",
        DateOverride.revoked_at.is_(None),
    ).first()


def notice_deadline(publication, manual):
    if manual:
        return manual[0].valor
    calc = publication.calculation_json if publication else None
    result = calc.get("resultado") if isinstance(calc, dict) else None
    try:
        return date.fromisoformat(str(result)[:10])
    except ValueError:
        return None


def deadline_origin(manual):
    if manual:
        row, author = manual
        return {"origem": "manual", "justificativa": row.justificativa, "autor": author}
    return {"origem": "calculada"}


@router.get("/contracts/{contract_id}/datas-manuais")
def list_dates(contract_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    contract = get_contract(db, user, contract_id)
    rows = db.query(DateOverride, User.name).join(User, User.id == DateOverride.author_id).filter(
        DateOverride.contract_id == contract.id
    ).order_by(DateOverride.created_at.desc(), DateOverride.id.desc())
    return [_date_payload(row, name) for row, name in rows]


def _require_editor(user):
    if user.role not in ("advogado", "admin"):
        raise HTTPException(status_code=403, detail="Acesso não permitido.")


@router.post("/contracts/{contract_id}/datas-manuais", status_code=201)
def create_date(contract_id: int, payload: DataManualCreate,
                db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    contract = get_contract(db, user, contract_id, lock=True)
    _require_editor(user)
    previous = db.query(DateOverride).filter_by(contract_id=contract.id, campo=payload.campo, revoked_at=None).first()
    field = DATE_FIELDS.get(payload.campo)
    row = DateOverride(contract_id=contract.id, company_id=contract.company_id, author_id=user.id,
                       **payload.model_dump())
    if field:
        row.previous_value = previous.previous_value if previous else getattr(contract, field)
        row.previously_overridden = (previous.previously_overridden if previous
                                      else field in (contract.date_overrides or []))
        row.previously_pending = (previous.previously_pending if previous
                                   else field in (contract.metadata_pending or []))
        set_contract_date(contract, field, row.valor)
        contract.metadata_pending = [key for key in (contract.metadata_pending or []) if key != field]
    if previous:
        previous.revoked_at = datetime.now(timezone.utc)
        db.flush([previous])
    db.add(row)
    db.flush()
    _audit(db, user, "date_override", row.id, "data_manual_definida",
           {"contract_id": contract.id, "company_id": contract.company_id, "campo": row.campo,
            "valor": row.valor.isoformat(), "substitui_id": previous.id if previous else None})
    finish_contract_edit(db, contract, recalculate=bool(field))
    return _date_payload(row, user.name)


@router.delete("/datas-manuais/{override_id}", status_code=204)
def revoke_date(override_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.get(DateOverride, override_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Recurso não encontrado.")
    contract = get_contract(db, user, row.contract_id, lock=True)
    _require_editor(user)
    db.refresh(row)
    if row.revoked_at is not None:
        return
    row.revoked_at = datetime.now(timezone.utc)
    field = DATE_FIELDS.get(row.campo)
    if field:
        restored = row.previous_value
        if restored is None and row.previously_pending and not row.previously_overridden:
            restored = extracted_contract_date(db, contract.id, field)
        set_contract_date(contract, field, restored, override=row.previously_overridden)
        if restored is None and row.previously_pending and field not in (contract.metadata_pending or []):
            contract.metadata_pending = [*(contract.metadata_pending or []), field]
    _audit(db, user, "date_override", row.id, "data_manual_revogada",
           {"contract_id": contract.id, "company_id": contract.company_id, "campo": row.campo})
    finish_contract_edit(db, contract, recalculate=bool(field))


def alert_configs(db, user):
    return {row.company_id: row for row in db.query(AlertConfig).filter_by(user_id=user.id)}


def effective_config(configs, company_id):
    row = configs.get(company_id) or configs.get(None)
    return {
        "empresa_id": company_id,
        "origem": ("empresa" if row.company_id is not None else "usuario") if row else "sistema",
        "antecedencias": row.antecedencias if row else list(ALERT_ANTECEDENCIAS),
        "categorias": row.categorias if row else list(ALERT_CATEGORIAS),
        "canais": row.canais if row else list(ALERT_CANAIS),
        "ativo": row.ativo if row else True,
        "updated_at": row.updated_at if row else None,
    }


@router.get("/alertas/config")
def get_alert_config(empresa_id: int | None = None, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    if empresa_id is not None:
        visible_company(db, user, empresa_id)
    return effective_config(alert_configs(db, user), empresa_id)


@router.put("/alertas/config")
def put_alert_config(payload: AlertConfigPut, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if payload.empresa_id is not None:
        visible_company(db, user, payload.empresa_id)
    db.query(User.id).filter_by(id=user.id).with_for_update().one()
    configs = alert_configs(db, user)
    config = configs.get(payload.empresa_id)
    if config is None:
        config = configs[payload.empresa_id] = AlertConfig(user_id=user.id, company_id=payload.empresa_id)
        db.add(config)
    for key, value in payload.model_dump(exclude={"empresa_id"}).items():
        setattr(config, key, value)
    config.updated_at = datetime.now(timezone.utc)
    db.flush()
    _audit(db, user, "alert_config", config.id, "config_alertas_alterada", payload.model_dump())
    db.commit()
    return effective_config(configs, payload.empresa_id)


def alert_items(db, user, *, channel, horizonte=365):
    from .routes_recursos import _compute_prazos

    configs = alert_configs(db, user)
    for item in _compute_prazos(db, user, min(horizonte, 365), include_end_dates=True)["itens"]:
        config = effective_config(configs, item["empresa_id"])
        if not config["ativo"] or item["categoria"] not in config["categorias"] or channel not in config["canais"]:
            continue
        threshold = next((n for n in reversed(config["antecedencias"]) if item["dias_restantes"] <= n), None)
        if threshold is not None:
            yield {**item, "antecedencia_aplicada": threshold}


@router.get("/alertas")
def list_alerts(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    fields = ("contract_id", "code", "title", "company", "categoria", "data_limite", "dias_restantes",
              "antecedencia_aplicada", "origem", "justificativa", "autor")
    return [{key: item[key] for key in fields if key in item} for item in alert_items(db, user, channel="app")]
