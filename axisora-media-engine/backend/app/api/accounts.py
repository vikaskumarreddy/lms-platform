"""Multi-Account (Channel Workspace) management API scoped strictly to the logged-in User."""
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import ensure_user_default_account, get_current_user
from app.core.database import get_db
from app.models.content import ContentCategory, Script, Series, Topic
from app.models.media import Video
from app.models.operations import BudgetLimit
from app.models.publishing import PlatformAccount
from app.models.user import Account, User

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


class AccountCreate(BaseModel):
    name: str
    handle: str = ""
    tagline: str = "Learn. Build. Laugh. Grow."
    accent_color: str = "#FF6B2B"
    seed_defaults: bool = True
    make_default: bool = False


class AccountPatch(BaseModel):
    name: Optional[str] = None
    handle: Optional[str] = None
    tagline: Optional[str] = None
    accent_color: Optional[str] = None
    is_default: Optional[bool] = None


def _slugify(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (val or "").lower()).strip("-")[:60] or "channel"


def serialize_account(db: Session, a: Account) -> dict:
    p_accts = db.query(PlatformAccount).filter(PlatformAccount.account_id == a.id, PlatformAccount.status == "connected").all()
    yt = next((p.account_name for p in p_accts if p.platform == "youtube"), None)
    ig = next((p.account_name for p in p_accts if p.platform == "instagram"), None)
    return {
        "id": a.id,
        "user_id": a.user_id,
        "slug": a.slug,
        "name": a.name,
        "handle": a.handle,
        "tagline": a.tagline,
        "accent_color": a.accent_color,
        "is_default": a.is_default,
        "is_active": a.is_active,
        "youtube_connected": bool(yt),
        "youtube_name": yt,
        "instagram_connected": bool(ig),
        "instagram_name": ig,
        "videos_count": db.query(Video).filter(Video.account_id == a.id).count(),
        "scripts_count": db.query(Script).filter(Script.account_id == a.id).count(),
        "topics_count": db.query(Topic).filter(Topic.account_id == a.id).count(),
        "series_count": db.query(Series).filter(Series.account_id == a.id).count(),
        "created_at": a.created_at.isoformat(),
    }


def _seed_starter_account_workspace(db: Session, acct: Account) -> None:
    cats_data = [
        ("how-tech-works", "How Technology Works", "Visual explainers on Docker, Java, Spring Boot & Databases.", "#22D3EE"),
        ("developer-comedy", "Developer Comedy", "Relatable Indian IT office skits & programming jokes.", "#FF6B2B"),
    ]
    cat_map = {}
    for slug, name, desc, col in cats_data:
        c = ContentCategory(account_id=acct.id, slug=slug, name=name, description=desc, color_hex=col)
        db.add(c)
        db.flush()
        cat_map[slug] = c

    tracks = [
        ("docker-visual", "how-tech-works", "Docker Visual Mastery", "cloud-env", "[VISUAL_MODE:diagram_only] Explain ONE Docker concept visually with zero persons."),
        ("java-basics", "how-tech-works", "Java From Zero", "developer-workstation", "[VISUAL_MODE:code_focus] Explain ONE Java basic concept visually with zero persons."),
        ("spring-boot-basics", "how-tech-works", "Spring Boot Internals", "digital-tech", "[VISUAL_MODE:code_focus] Explain ONE Spring Boot concept visually with zero persons."),
        ("mysql-basics", "how-tech-works", "Database & MySQL Mastery", "database-world", "[VISUAL_MODE:diagram_only] Explain ONE MySQL/DB concept visually with zero persons."),
        ("office-memes", "developer-comedy", "IT Office Colleague Comedy", "dev-office", "[VISUAL_MODE:sitcom_cast] Hilarious Indian IT office sitcom banter with real tech fix."),
    ]
    for slug, cslug, name, bg, pt in tracks:
        db.add(Series(
            account_id=acct.id,
            category_id=cat_map[cslug].id,
            slug=slug,
            name=name,
            prompt_template=pt,
            default_background_slug=bg,
            default_language="telugu-english",
            default_duration_sec=55,
            is_active=True,
        ))
    db.add(BudgetLimit(account_id=acct.id, scope="global", monthly_limit_inr=1000.0, daily_limit_inr=50.0, alert_threshold_pct=80.0, hard_stop=True))
    db.commit()


@router.get("")
def list_my_accounts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_user_default_account(db, user)
    rows = (
        db.query(Account)
        .filter(Account.user_id == user.id, Account.is_active.is_(True))
        .order_by(Account.is_default.desc(), Account.id.asc())
        .all()
    )
    return [serialize_account(db, a) for a in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_account(body: AccountCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Account / channel name is required")
    base_slug = _slugify(name)
    slug = base_slug
    idx = 2
    while db.query(Account).filter(Account.user_id == user.id, Account.slug == slug).first():
        slug = f"{base_slug}-{idx}"
        idx += 1

    if body.make_default:
        db.query(Account).filter(Account.user_id == user.id).update({"is_default": False})

    has_any = db.query(Account).filter(Account.user_id == user.id, Account.is_active.is_(True)).count() > 0
    acct = Account(
        user_id=user.id,
        slug=slug,
        name=name[:120],
        handle=(body.handle or f"@{slug.replace('-', '')}")[:80],
        tagline=(body.tagline or "Learn. Build. Laugh. Grow.")[:180],
        accent_color=(body.accent_color or "#FF6B2B")[:16],
        is_default=body.make_default or (not has_any),
        is_active=True,
    )
    db.add(acct)
    db.commit()
    db.refresh(acct)
    if body.seed_defaults:
        _seed_starter_account_workspace(db, acct)
    return serialize_account(db, acct)


@router.patch("/{account_id}")
def update_account(account_id: int, body: AccountPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acct = db.query(Account).filter(Account.id == account_id, Account.is_active.is_(True)).first()
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")
    if acct.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized for this account")
    if body.is_default is True:
        db.query(Account).filter(Account.user_id == user.id).update({"is_default": False})
        acct.is_default = True
    for k in ("name", "handle", "tagline", "accent_color"):
        v = getattr(body, k)
        if v is not None and str(v).strip():
            setattr(acct, k, str(v).strip())
    db.commit()
    db.refresh(acct)
    return serialize_account(db, acct)


@router.delete("/{account_id}")
def delete_account(account_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acct = db.query(Account).filter(Account.id == account_id, Account.is_active.is_(True)).first()
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")
    if acct.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized for this account")
    active_count = db.query(Account).filter(Account.user_id == user.id, Account.is_active.is_(True)).count()
    if active_count <= 1:
        raise HTTPException(status_code=400, detail="Cannot delete your last remaining active account.")
    acct.is_active = False
    was_default = acct.is_default
    acct.is_default = False
    db.commit()
    if was_default:
        nxt = db.query(Account).filter(Account.user_id == user.id, Account.is_active.is_(True)).order_by(Account.id.asc()).first()
        if nxt:
            nxt.is_default = True
            db.commit()
    return {"deleted": True, "id": account_id}
