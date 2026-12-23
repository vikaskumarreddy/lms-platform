from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_active_account, get_current_user, require_roles
from app.models.user import Account, User
from app.core.database import get_db
from app.models.operations import ApiUsage, BudgetLimit
from app.models.user import User
from app.services.budget import get_budget_summary

router = APIRouter(prefix="/api/budget", tags=["budget"])


class BudgetLimitUpdate(BaseModel):
    scope: str
    monthly_limit_inr: float
    daily_limit_inr: float
    alert_threshold_pct: float = 80.0
    hard_stop: bool = True


@router.get("/summary")
def budget_summary(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return get_budget_summary(db)


@router.get("/usage")
def list_usage(limit: int = Query(100, le=500), db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    rows = db.query(ApiUsage).filter(ApiUsage.account_id == acct.id).order_by(ApiUsage.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "provider": r.provider,
            "service_type": r.service_type,
            "operation": r.operation,
            "model": r.model,
            "tokens_in": r.tokens_in,
            "tokens_out": r.tokens_out,
            "units": r.units,
            "cost_usd": r.cost_usd,
            "cost_inr": r.cost_inr,
            "video_id": r.video_id,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.put("/limits")
def upsert_limit(body: BudgetLimitUpdate, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    if body.monthly_limit_inr < 0 or body.daily_limit_inr < 0:
        raise HTTPException(status_code=400, detail="Limits cannot be negative")
    lim = db.query(BudgetLimit).filter(BudgetLimit.account_id == acct.id, BudgetLimit.scope == body.scope.lower()).first()
    if not lim:
        lim = BudgetLimit(account_id=acct.id, scope=body.scope.lower())
        db.add(lim)
    lim.monthly_limit_inr = body.monthly_limit_inr
    lim.daily_limit_inr = body.daily_limit_inr
    lim.alert_threshold_pct = body.alert_threshold_pct
    lim.hard_stop = body.hard_stop
    db.commit()
    return {"scope": lim.scope, "monthly_limit_inr": lim.monthly_limit_inr, "daily_limit_inr": lim.daily_limit_inr, "hard_stop": lim.hard_stop}
