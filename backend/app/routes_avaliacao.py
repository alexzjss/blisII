from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .db import get_db
from .evaluation import Evaluation, load_dataset, seeded_company_ids
from .security import assigned_company_ids, require_role


router = APIRouter(prefix="/api/avaliacao")
evaluation = Evaluation()


def require_portfolio_access(db, user):
    dataset = load_dataset()
    if user.role != "admin":
        company_ids = seeded_company_ids(db, dataset)
        if not company_ids or not company_ids <= set(assigned_company_ids(db, user)):
            raise HTTPException(status_code=403, detail="Acesso não permitido à carteira da avaliação.")
    return dataset


@router.get("/ultima")
def ultima(db: Session = Depends(get_db), user=Depends(require_role("advogado", "admin"))):
    require_portfolio_access(db, user)
    result = evaluation.latest()
    if result is None:
        raise HTTPException(status_code=404, detail="Nenhuma avaliação executada.")
    return result


@router.post("/executar")
def executar(db: Session = Depends(get_db), user=Depends(require_role("advogado", "admin"))):
    return evaluation.start(require_portfolio_access(db, user))
