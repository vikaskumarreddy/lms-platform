"""Automatic Separate Platform Cover & Thumbnail Generator.

Generates 3 distinct concepts for BOTH:
  - Instagram Reel Cover (1080 x 1920, 9:16) with central 1:1 & 4:5 profile-grid safe zone
  - YouTube Thumbnail   (1280 x 720, 16:9) high-CTR composition

Saved as standalone `video_covers` deliverables linked to the exact video version.
"""
import logging
import textwrap
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFilter
from sqlalchemy.orm import Session

from app.models.media import Video, VideoCover
from app.services.storage import get_storage, get_temp_dir
from app.services.visual_engine import (
    _load_font,
    _load_logo,
    _svg_to_pil,
    load_cinematic_background,
    load_character_visual,
    render_background_svg,
)

logger = logging.getLogger(__name__)

COVER_FORMATS = {
    "reel_cover_9x16": {"width": 1080, "height": 1920, "label": "Instagram Reel Cover (1080×1920)"},
    "youtube_thumb_16x9": {"width": 1280, "height": 720, "label": "YouTube Thumbnail (1280×720)"},
}


def _default_headline(video: Video) -> str:
    t = (video.title or "").lower()
    if "friday" in t or "worst nightmare" in t:
        return "ONE SMALL CHANGE. PRODUCTION DOWN!"
    clean = (video.title or "TECH STORY").split("|")[0].strip()
    words = clean.split()[:6]
    return " ".join(words).upper()


def _compose_cover_image(
    out_path: Path,
    width: int,
    height: int,
    headline: str,
    subline: str,
    character_slug: str,
    secondary_character_slug: str,
    background_slug: str,
    concept_name: str,
    headline_position: str = "top",
    logo_position: str = "top_right",
    expression: str = "shocked",
    show_safe_guides: bool = False,
) -> Path:
    portrait = height > width
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Rich cinematic background
    bg = load_cinematic_background(background_slug, width, height, alert_mode=("crisis" in concept_name.lower() or "prod" in background_slug or "crash" in concept_name.lower()))
    if bg is None:
        bg = _svg_to_pil(render_background_svg(background_slug, width, height, alert_mode=True))

    # Cinematic dramatic vignette & bottom gradient for razor-sharp headline contrast
    grad = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    if "crisis" in concept_name.lower() or "crash" in concept_name.lower():
        gd.ellipse([-width // 4, -height // 4, int(width * 0.7), int(height * 0.65)], fill=(220, 38, 38, 95))
        gd.ellipse([int(width * 0.45), int(height * 0.45), int(width * 1.25), int(height * 1.15)], fill=(255, 107, 43, 85))
    else:
        gd.ellipse([-width // 4, int(height * 0.2), int(width * 0.65), int(height * 1.1)], fill=(14, 165, 164, 90))
        gd.ellipse([int(width * 0.45), -height // 4, int(width * 1.25), int(height * 0.7)], fill=(255, 107, 43, 95))
    grad = grad.filter(ImageFilter.GaussianBlur(radius=90))
    bg = Image.alpha_composite(bg, grad)

    # Dark cinematic contrast band behind headline area
    band = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    if headline_position == "bottom":
        bd.rectangle([0, int(height * 0.56), width, height], fill=(4, 8, 18, 200))
    elif headline_position == "center":
        bd.rectangle([0, int(height * 0.32), width, int(height * 0.70)], fill=(4, 8, 18, 175))
    else:
        bd.rectangle([0, 0, width, int(height * (0.42 if portrait else 0.55))], fill=(4, 8, 18, 175))
    band = band.filter(ImageFilter.GaussianBlur(radius=38))
    bg = Image.alpha_composite(bg, band)

    # Secondary character (grounded cleanly at bottom edge!)
    if secondary_character_slug:
        sec_sz = int(height * (0.50 if portrait else 0.80))
        sec_im = load_character_visual(secondary_character_slug, expression="calm", size=sec_sz, mouth_shape="base", scene_mood="alert" if "crisis" in concept_name.lower() or "crash" in concept_name.lower() else "office", status_glow="normal")
        sec_x = int(width * (0.48 if portrait else 0.69))
        sec_y = height - sec_im.height + (22 if portrait else 16)
        bg.alpha_composite(sec_im, (sec_x, sec_y))

    # Main hero character with strong emotional expression
    hero_sz = int(height * (0.55 if portrait else 0.90))
    hero_im = load_character_visual(character_slug, expression=expression, size=hero_sz, mouth_shape="base", scene_mood="alert" if "crisis" in concept_name.lower() or "crash" in concept_name.lower() else "office", status_glow="red_alert" if character_slug == "production-server" else "normal")
    if portrait:
        hx = (width - hero_im.width) // 2 - (75 if secondary_character_slug else 0)
        hy = height - hero_im.height + 55
    else:
        hx = int(width * 0.42) if secondary_character_slug else (width - hero_im.width - 36)
        hy = height - hero_im.height + 24
    bg.alpha_composite(hero_im, (hx, hy))

    draw = ImageDraw.Draw(bg)

    # Red alert monitor chip for dramatic context
    if "crisis" in concept_name.lower() or "crash" in concept_name.lower():
        chip_y = int(height * 0.43) if portrait else int(height * 0.74)
        chip_x = 56 if portrait else 54
        f_chip = _load_font(34 if portrait else 26, bold=True)
        txt = "ALERT: PROD 500"
        tb = draw.textbbox((0, 0), txt, font=f_chip)
        draw.rounded_rectangle([chip_x, chip_y, chip_x + (tb[2] - tb[0]) + 46, chip_y + 62], radius=16, fill=(220, 38, 38, 245), outline="#FEF08A", width=3)
        draw.text((chip_x + 23, chip_y + 12), txt, font=f_chip, fill="#FFFFFF")

    # Huge bold high-CTR headline (wrapped safely with zero clipping!)
    pad_x = 58 if portrait else 48
    max_text_w_chars = 16 if portrait else 13
    f_size = 82 if portrait else 62
    f_head = _load_font(f_size, bold=True)
    lines = textwrap.wrap(headline.upper().strip(), width=max_text_w_chars)[:4]
    line_h = int(f_size * 1.12)
    total_th = len(lines) * line_h

    if headline_position == "bottom":
        hy_txt = height - total_th - (280 if portrait else 90)
    elif headline_position == "center":
        hy_txt = (height - total_th) // 2 - 40
    else:
        hy_txt = (240 if portrait else 140)

    # Small category accent pill above headline
    if subline:
        f_sub = _load_font(32 if portrait else 24, bold=True)
        sb = draw.textbbox((0, 0), subline.upper(), font=f_sub)
        draw.rounded_rectangle([pad_x, hy_txt - 66, pad_x + (sb[2] - sb[0]) + 34, hy_txt - 16], radius=12, fill="#FF6B2B")
        draw.text((pad_x + 17, hy_txt - 58), subline.upper(), font=f_sub, fill="#FFFFFF")

    for li, ln in enumerate(lines):
        col = "#FACC15" if li == len(lines) - 1 else "#FFFFFF"
        if portrait:
            draw.text((pad_x + 6, hy_txt + 6), ln, font=f_head, fill=(0, 0, 0, 220))
            draw.text((pad_x, hy_txt), ln, font=f_head, fill=col)
        else:
            draw.text((pad_x + 5, hy_txt + 5), ln, font=f_head, fill=(0, 0, 0, 225))
            draw.text((pad_x, hy_txt), ln, font=f_head, fill=col)
        hy_txt += line_h

    # Small Axisora Forge brand logo badge (never dominates the cover!)
    logo_sz = 78 if portrait else 60
    logo = _load_logo(logo_sz)
    if logo:
        if logo_position == "top_left":
            lx, ly = 48, 44
        elif logo_position == "bottom_right":
            lx, ly = width - logo_sz - 48, height - logo_sz - 48
        else:
            lx, ly = width - logo_sz - 48, 44
        draw.rounded_rectangle([lx - 8, ly - 8, lx + logo_sz + 8, ly + logo_sz + 8], radius=18, fill=(8, 12, 24, 215), outline="#FF6B2B", width=2)
        bg.alpha_composite(logo, (lx, ly))

    if show_safe_guides and portrait:
        # Optional subtle 1:1 center profile-grid crop indicator
        top_g = (height - width) // 2
        draw.rectangle([16, top_g, width - 16, top_g + width], outline=(34, 211, 238, 120), width=3)

    bg.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def generate_cover_suite(db: Session, video: Video, custom_headline: Optional[str] = None) -> list[VideoCover]:
    """Generate 3 distinct concepts for BOTH Instagram Reel Cover (1080×1920)
    AND YouTube Thumbnail (1280×720), linked to this video version.
    """
    storage = get_storage()
    work_dir = get_temp_dir(f"covers_v{video.id}")
    base_headline = (custom_headline or _default_headline(video)).strip()

    concepts = [
        {
            "name": "Crisis Alert",
            "headline": base_headline,
            "subline": "FRIDAY 6 PM STORY",
            "char": "junior-java-dev",
            "sec": "senior-dev",
            "bg": "prod-monitoring",
            "pos": "top",
            "expr": "shocked",
            "score": 94.0,
            "selected": True,
        },
        {
            "name": "Senior vs Junior",
            "headline": "WHO DEPLOYED ON FRIDAY?",
            "subline": "DEVELOPER COMEDY",
            "char": "senior-dev",
            "sec": "junior-java-dev",
            "bg": "dev-office",
            "pos": "top",
            "expr": "angry",
            "score": 89.5,
            "selected": False,
        },
        {
            "name": "Code Crash",
            "headline": "1 MISSING CONFIG = BOOM!",
            "subline": "AXISORA FORGE",
            "char": "angry-compiler",
            "sec": "production-server",
            "bg": "server-room",
            "pos": "top",
            "expr": "angry",
            "score": 87.0,
            "selected": False,
        },
    ]

    # Replace prior generated covers for this exact video version so re-running never duplicates concepts!
    db.query(VideoCover).filter(VideoCover.video_id == video.id, VideoCover.version_number == video.version_number).delete(synchronize_session=False)
    created: list[VideoCover] = []

    for fmt_key, fmt_meta in COVER_FORMATS.items():
        w, h = fmt_meta["width"], fmt_meta["height"]
        for ci, c in enumerate(concepts):
            slug = c["name"].lower().replace(" ", "_")
            local_png = work_dir / f"{fmt_key}_{slug}.png"
            _compose_cover_image(
                out_path=local_png, width=w, height=h,
                headline=c["headline"], subline=c["subline"],
                character_slug=c["char"], secondary_character_slug=c["sec"],
                background_slug=c["bg"], concept_name=c["name"],
                headline_position=c["pos"], logo_position="top_right",
                expression=c["expr"],
            )
            storage_key = f"videos/{video.id}/covers/v{video.version_number}_{fmt_key}_{slug}.png"
            storage.put_file(local_png, storage_key, "image/png")
            local_png.unlink(missing_ok=True)

            row = VideoCover(
                video_id=video.id,
                version_number=video.version_number,
                platform_format=fmt_key,
                concept_name=c["name"],
                headline=c["headline"],
                subline=c["subline"],
                character_slug=c["char"],
                secondary_character_slug=c["sec"],
                background_slug=c["bg"],
                headline_position=c["pos"],
                logo_position="top_right",
                storage_key=storage_key,
                width=w,
                height=h,
                score_total=c["score"],
                is_selected=c["selected"],
                meta={"aspect": "9:16" if h > w else "16:9", "concept_index": ci},
            )
            db.add(row)
            created.append(row)

    db.commit()
    for r in created:
        db.refresh(r)
    return created


def regenerate_single_cover(db: Session, cover: VideoCover, updates: dict) -> VideoCover:
    for field in ("headline", "subline", "character_slug", "secondary_character_slug", "background_slug", "headline_position", "logo_position"):
        if field in updates and updates[field] is not None:
            setattr(cover, field, str(updates[field]))
    storage = get_storage()
    work_dir = get_temp_dir(f"cover_edit_{cover.id}")
    local_png = work_dir / f"edited_{cover.id}.png"
    _compose_cover_image(
        out_path=local_png, width=cover.width, height=cover.height,
        headline=cover.headline, subline=cover.subline,
        character_slug=cover.character_slug, secondary_character_slug=cover.secondary_character_slug,
        background_slug=cover.background_slug, concept_name=cover.concept_name,
        headline_position=cover.headline_position, logo_position=cover.logo_position,
        expression="shocked" if cover.character_slug == "junior-java-dev" else "angry",
    )
    key = f"videos/{cover.video_id}/covers/edited_{cover.id}_{abs(hash(cover.headline)) % 100000}.png"
    storage.put_file(local_png, key, "image/png")
    local_png.unlink(missing_ok=True)
    cover.storage_key = key
    db.commit()
    db.refresh(cover)
    return cover
