import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_active_account, get_current_user, require_roles
from app.core.database import get_db
from app.models.content import ContentCategory, Series, Topic
from app.models.user import Account, User
from app.services.content_engine import resolve_visual_mode

router = APIRouter(prefix="/api/categories", tags=["categories"])


class CategoryCreate(BaseModel):
    slug: str
    name: str
    description: str = ""
    color_hex: str = "#FF6B2B"
    target_audience: str = "Indian engineering students & developers"
    default_duration_sec: int = 55
    default_language: str = "telugu-english"


class SeriesCreate(BaseModel):
    category_id: int
    slug: str
    name: str
    description: str = ""
    prompt_template: str = ""
    tone: str = "funny, relatable, conversational"
    default_duration_sec: int = 55
    default_language: str = "telugu-english"
    default_background_slug: str = "dev-office"
    default_characters: list[str] = []
    example_concepts: list[str] = []


@router.get("")
def list_categories(db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    cats = db.query(ContentCategory).filter(ContentCategory.account_id == acct.id).order_by(ContentCategory.id).all()
    return [
        {
            "id": c.id,
            "slug": c.slug,
            "name": c.name,
            "description": c.description,
            "color_hex": c.color_hex,
            "icon": c.icon,
            "target_audience": c.target_audience,
            "default_duration_sec": c.default_duration_sec,
            "default_language": c.default_language,
            "is_active": c.is_active,
            "series_count": len(c.series),
            "series": [
                {
                    "id": s.id,
                    "slug": s.slug,
                    "name": s.name,
                    "description": s.description,
                    "prompt_template": s.prompt_template,
                    "tone": s.tone,
                    "default_duration_sec": s.default_duration_sec,
                    "default_language": s.default_language,
                    "default_background_slug": s.default_background_slug,
                    "default_characters": s.default_characters,
                    "example_concepts": s.example_concepts,
                    "is_active": s.is_active,
                    "visual_mode": resolve_visual_mode(s, c),
                    "topics_count": db.query(Topic).filter(Topic.series_id == s.id).count(),
                }
                for s in c.series
            ],
        }
        for c in cats
    ]


@router.post("", status_code=201)
def create_category(body: CategoryCreate, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    if db.query(ContentCategory).filter(ContentCategory.account_id == acct.id, ContentCategory.slug == body.slug).first():
        raise HTTPException(status_code=400, detail="Category slug already exists in this account")
    c = ContentCategory(account_id=acct.id, **body.model_dump())
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "slug": c.slug, "name": c.name}


@router.get("/series")
def list_series(category_id: Optional[int] = None, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    q = db.query(Series).filter(Series.account_id == acct.id)
    if category_id:
        q = q.filter(Series.category_id == category_id)
    return [
        {
            "id": s.id,
            "category_id": s.category_id,
            "slug": s.slug,
            "name": s.name,
            "description": s.description,
            "prompt_template": s.prompt_template,
            "tone": s.tone,
            "default_duration_sec": s.default_duration_sec,
            "default_language": s.default_language,
            "default_background_slug": s.default_background_slug,
            "default_characters": s.default_characters,
            "example_concepts": s.example_concepts,
            "is_active": s.is_active,
            "visual_mode": resolve_visual_mode(s),
            "topics_count": db.query(Topic).filter(Topic.series_id == s.id).count(),
        }
        for s in q.order_by(Series.id).all()
    ]


@router.post("/series", status_code=201)
def create_series(body: SeriesCreate, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    if db.query(Series).filter(Series.account_id == acct.id, Series.slug == body.slug).first():
        raise HTTPException(status_code=400, detail="Series slug already exists in this account")
    s = Series(account_id=acct.id, **body.model_dump())
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "slug": s.slug, "name": s.name}


@router.patch("/series/{series_id}")
def update_series(series_id: int, body: dict, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    s = db.query(Series).filter(Series.id == series_id, Series.account_id == acct.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Series not found")
    for field in ("name", "description", "prompt_template", "tone", "default_duration_sec", "default_language", "default_background_slug", "default_characters", "is_active"):
        if field in body:
            setattr(s, field, body[field])
    if "visual_mode" in body and body["visual_mode"] in ("diagram_only", "code_focus", "sitcom_cast"):
        vm = body["visual_mode"]
        cleaned = re.sub(r"\[VISUAL_MODE:[a-z_]+\]\s*", "", s.prompt_template or "", flags=re.IGNORECASE).strip()
        s.prompt_template = f"[VISUAL_MODE:{vm}] {cleaned}".strip()
    db.commit()
    db.refresh(s)
    return {
        "id": s.id,
        "slug": s.slug,
        "name": s.name,
        "prompt_template": s.prompt_template,
        "visual_mode": resolve_visual_mode(s),
        "default_language": s.default_language,
        "default_duration_sec": s.default_duration_sec,
        "is_active": s.is_active,
    }
