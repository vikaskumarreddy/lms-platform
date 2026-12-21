from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.content import Background, Character
from app.models.user import User
from app.services.cutout import remove_white_background
from app.services.visual_engine import CAST_DIR, has_3d_cast_asset, render_background_svg, render_character_svg

router = APIRouter(prefix="/api/characters", tags=["characters"])


class CharacterUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    personality: str | None = None
    voice_profile_id: int | None = None
    is_active: bool | None = None


@router.get("")
def list_characters(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    chars = db.query(Character).order_by(Character.id).all()
    return [
        {
            "id": c.id,
            "slug": c.slug,
            "name": c.name,
            "description": c.description,
            "personality": c.personality,
            "appearance": c.appearance,
            "expressions": c.expressions,
            "animation_presets": c.animation_presets,
            "voice_profile_id": c.voice_profile_id,
            "voice_name": c.voice_profile.name if c.voice_profile else None,
            "is_active": c.is_active,
            "has_3d_asset": has_3d_cast_asset(c.slug),
            "asset_version": c.asset_version,
            "preview_svg_url": f"/api/characters/{c.slug}/svg?expression=happy",
        }
        for c in chars
    ]


@router.patch("/{character_id}")
def update_character(
    character_id: int,
    body: CharacterUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    c = db.query(Character).filter(Character.id == character_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Character not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    return {"id": c.id, "slug": c.slug, "voice_profile_id": c.voice_profile_id}


@router.get("/{slug}/svg")
def character_svg(
    slug: str,
    expression: str = "neutral",
    size: int = 300,
    mouth_shape: str = "closed",
    blink: bool = False,
    left_arm_deg: float = 0.0,
    right_arm_deg: float = 0.0,
    status_glow: str = "normal",
):
    svg = render_character_svg(
        slug,
        expression=expression,
        size=max(120, min(600, size)),
        mouth_shape=mouth_shape,
        blink=blink,
        left_arm_deg=left_arm_deg,
        right_arm_deg=right_arm_deg,
        status_glow=status_glow,
    )
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/backgrounds/list")
def list_backgrounds(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    bgs = db.query(Background).order_by(Background.id).all()
    return [
        {
            "id": b.id,
            "slug": b.slug,
            "name": b.name,
            "description": b.description,
            "theme_palette": b.theme_palette,
            "svg_style": b.svg_style,
            "is_active": b.is_active,
            "preview_svg_url": f"/api/characters/backgrounds/{b.slug}/svg",
        }
        for b in bgs
    ]


@router.get("/backgrounds/{slug}/svg")
def background_svg(slug: str, width: int = 360, height: int = 640):
    svg = render_background_svg(slug, width=max(160, min(1080, width)), height=max(160, min(1920, height)))
    return Response(content=svg, media_type="image/svg+xml")


@router.post("/{slug}/upload-asset")
async def upload_character_3d_asset(
    slug: str,
    expression: str = "default",
    auto_cutout: bool = True,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    c = db.query(Character).filter(Character.slug == slug).first()
    if not c:
        raise HTTPException(status_code=404, detail="Character not found")
    safe_expr = "".join(ch for ch in expression.lower() if ch.isalnum() or ch in ("_", "-")) or "default"
    cast_dir = CAST_DIR / slug
    cast_dir.mkdir(parents=True, exist_ok=True)
    raw_path = cast_dir / f"{safe_expr}_upload.img"
    raw_path.write_bytes(await file.read())
    dest_png = cast_dir / f"{safe_expr}.png"
    if auto_cutout:
        remove_white_background(raw_path, dest_png)
        raw_path.unlink(missing_ok=True)
    else:
        raw_path.replace(dest_png)
    c.reference_asset_path = str(dest_png)
    c.asset_version = "v3-3d-cgi"
    db.commit()
    return {"slug": slug, "expression": safe_expr, "has_3d_asset": True, "asset_version": c.asset_version}
