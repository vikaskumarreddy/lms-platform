"""Automatic Separate Platform Cover & Thumbnail Generator.

Generates 3 distinct concepts for BOTH:
  - Instagram Reel Cover (1080 x 1920, 9:16) with central 1:1 & 4:5 profile-grid safe zone
  - YouTube Thumbnail   (1280 x 720, 16:9) high-CTR composition

Saved as standalone `video_covers` deliverables linked to the exact video version.
"""
import logging
import re
import textwrap
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFilter
from sqlalchemy.orm import Session

from app.models.media import Video, VideoCover
from app.services.storage import get_storage, get_temp_dir
from app.services.visual_engine import (
    # Always import _load_mono_font inside cover_engine? Add it cleanly below!
    TRACK_ACCENTS,
    _draw_full_center_visual_panel,
    _load_font,
    _load_logo,
    _load_mono_font,
    _make_tech_grid_backdrop,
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

SERIES_COVERS_DIR = Path(__file__).resolve().parent.parent / "assets" / "series_covers"
SERIES_PILL_COLORS: dict[str, tuple[str, str]] = {
    "docker-visual": ("#0EA5E9", "#FFFFFF"),
    "java-basics": ("#F59E0B", "#090D16"),
    "spring-boot-basics": ("#10B981", "#FFFFFF"),
    "mysql-basics": ("#8B5CF6", "#FFFFFF"),
    "office-memes": ("#EA580C", "#FFFFFF"),
}


def _compose_series_poster_9x16(out_path: Path, series_slug: str, part_label: str = "PART 01") -> Optional[Path]:
    """Use saved pixel-exact 1080x1920 series artwork for Reel/Shorts covers & 0.85s intro frame.
    For PART 02+, cleanly replaces the centered top PART pill with the current episode number.
    """
    src = SERIES_COVERS_DIR / f"{(series_slug or '').lower()}.jpg"
    if not src.is_file():
        return None
    from PIL import ImageOps
    im = Image.open(src).convert("RGBA")
    if im.size != (1080, 1920):
        im = ImageOps.fit(im, (1080, 1920), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))

    clean_part = (part_label or "").strip().upper()
    if clean_part and clean_part not in ("PART 01", "PART 1"):
        fill_hex, txt_hex = SERIES_PILL_COLORS.get((series_slug or "").lower(), ("#FACC15", "#090D16"))
        draw = ImageDraw.Draw(im)
        f_p = _load_font(48, bold=True)
        pb = draw.textbbox((0, 0), clean_part, font=f_p)
        pw = max(312, (pb[2] - pb[0]) + 86)
        ph = 86
        px0 = (1080 - pw) // 2
        py0 = 232
        # Soft outer glow covering original PART 01 pill cleanly
        glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
        hr = int(fill_hex[1:3], 16)
        hg = int(fill_hex[3:5], 16)
        hb = int(fill_hex[5:7], 16)
        ImageDraw.Draw(glow).rounded_rectangle([px0 - 12, py0 - 12, px0 + pw + 12, py0 + ph + 12], radius=54, fill=(hr, hg, hb, 125))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=14))
        im.alpha_composite(glow)
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle([px0, py0, px0 + pw, py0 + ph], radius=43, fill=fill_hex, outline="#FFFFFF", width=4)
        tw = pb[2] - pb[0]
        th = pb[3] - pb[1]
        draw.text(((1080 - tw) // 2, py0 + (ph - th) // 2 - 7), clean_part, font=f_p, fill=txt_hex)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def _default_headline(video: Video) -> str:
    # Clean default headline (never hardcode generic slogans when video title explains the topic!)
    clean_base = re.sub(r"^D\d{1,3}\s*[—–-]\s*", "", (video.title or "TECH STORY").split("|")[0].strip())
    words = clean_base.split()[:6]
    return " ".join(words).upper()


def _extract_part_label(video: Optional[Video], subline: str = "", headline: str = "") -> str:
    """Return high-CTR badge like 'PART 01' from metadata_pack, video title, or headline."""
    if video:
        mp = video.metadata_pack or {}
        if mp.get("part_number"):
            return f"PART {int(mp['part_number']):02d}"
    for txt in ((video.title if video else ""), subline, headline):
        m = re.search(r"\b(?:D|DAY|EP|PART)\s*0*(\d{1,3})\b", txt or "", flags=re.IGNORECASE)
        if m:
            return f"PART {int(m.group(1)):02d}"
    return ""


def _draw_tech_overlay(img: Image.Image, series_slug: str, accent_hex: str) -> None:
    """Paint subtle, unmistakable technology-matched watermark graphics over the cover background
    so viewers recognize Docker / Java / Spring Boot / MySQL / Git within 0.3 seconds!
    """
    w, h = img.size
    slug = (series_slug or "").lower()
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    if "docker" in slug:
        # Stacked shipping containers silhouette + cloud nodes (subtle cyan glow)
        c_line = (14, 165, 233, 54)
        c_fill = (14, 165, 233, 22)
        base_x, base_y = int(w * 0.56), int(h * 0.62)
        box_w, box_h = 92, 62
        for row, count in ((0, 4), (1, 3), (2, 1)):
            for col in range(count):
                x0 = base_x + col * (box_w + 10) - (row * 20)
                y0 = base_y - row * (box_h + 10)
                od.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=8, fill=c_fill, outline=c_line, width=3)
                od.line([(x0 + 22, y0 + 8), (x0 + 22, y0 + box_h - 8)], fill=c_line, width=2)
                od.line([(x0 + 46, y0 + 8), (x0 + 46, y0 + box_h - 8)], fill=c_line, width=2)
                od.line([(x0 + 70, y0 + 8), (x0 + 70, y0 + box_h - 8)], fill=c_line, width=2)
        # Watermark text
        f_wm = _load_mono_font(126 if h > w else 96)
        od.text((-18, int(h * 0.78)), "DOCKER", font=f_wm, fill=(14, 165, 233, 26))

    elif "java" in slug and "spring" not in slug:
        # Giant faint Java { } braces + steam arcs + bytecode hex rings
        f_br = _load_mono_font(340 if h > w else 220)
        od.text((int(w * 0.62), int(h * 0.08)), "{ }", font=f_br, fill=(245, 158, 11, 32))
        cx, cy = int(w * 0.80), int(h * 0.76)
        for r in (95, 145, 195):
            od.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(245, 158, 11, 28), width=3)
        f_wm = _load_mono_font(120 if h > w else 88)
        od.text((28, int(h * 0.79)), "JVM • .class", font=f_wm, fill=(245, 158, 11, 24))

    elif "spring" in slug:
        # Emerald microservice node mesh + giant '@' annotation watermark
        pts = [
            (int(w * 0.14), int(h * 0.74)), (int(w * 0.36), int(h * 0.82)),
            (int(w * 0.62), int(h * 0.72)), (int(w * 0.84), int(h * 0.80)),
            (int(w * 0.76), int(h * 0.18)), (int(w * 0.90), int(h * 0.28)),
        ]
        for i in range(len(pts) - 1):
            od.line([pts[i], pts[i + 1]], fill=(16, 185, 129, 44), width=3)
        for px, py in pts:
            od.ellipse([px - 18, py - 18, px + 18, py + 18], fill=(16, 185, 129, 32), outline=(16, 185, 129, 68), width=3)
        f_at = _load_mono_font(260 if h > w else 180)
        od.text((int(w * 0.66), int(h * 0.04)), "@", font=f_at, fill=(16, 185, 129, 34))
        f_wm = _load_mono_font(104 if h > w else 80)
        od.text((24, int(h * 0.80)), "SPRING BOOT", font=f_wm, fill=(16, 185, 129, 24))

    elif "mysql" in slug or "sql" in slug or "database" in slug:
        # Stacked relational database cylinder silhouettes + B-Tree connector lines
        c_line = (139, 92, 246, 56)
        c_fill = (139, 92, 246, 26)
        cx, cy = int(w * 0.79), int(h * 0.72)
        rx, ry = 108, 28
        for idx_c in range(3):
            yy = cy + idx_c * 52
            od.rounded_rectangle([cx - rx, yy, cx + rx, yy + 48], radius=12, fill=c_fill, outline=c_line, width=3)
            od.ellipse([cx - rx, yy - ry // 2, cx + rx, yy + ry // 2], fill=(139, 92, 246, 36), outline=c_line, width=3)
        f_wm = _load_mono_font(120 if h > w else 92)
        od.text((24, int(h * 0.79)), "SELECT * SQL", font=f_wm, fill=(139, 92, 246, 24))

    else:
        # Generic subtle circuit lines
        for y in (int(h * 0.76), int(h * 0.82)):
            od.line([(0, y), (int(w * 0.45), y), (int(w * 0.55), y + 40), (w, y + 40)], fill=(34, 211, 238, 30), width=3)

    img.alpha_composite(ov)


def _draw_part_badge(img: Image.Image, part_label: str, x: int, y: int, portrait: bool, accent_hex: str = "#FACC15") -> int:
    if not part_label:
        return 0
    draw = ImageDraw.Draw(img)
    f_p = _load_font(34 if portrait else 26, bold=True)
    pb = draw.textbbox((0, 0), part_label, font=f_p)
    pw = (pb[2] - pb[0]) + 44
    ph = 60 if portrait else 48
    # Soft outer neon glow behind Part badge
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([x - 6, y - 6, x + pw + 6, y + ph + 6], radius=22, fill=(250, 204, 21, 95))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=12))
    img.alpha_composite(glow)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([x, y, x + pw, y + ph], radius=16, fill=accent_hex, outline="#FFFFFF", width=3)
    draw.text((x + 22, y + (10 if portrait else 8)), part_label, font=f_p, fill="#090D16")
    return pw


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
    visual_mode: str = "sitcom_cast",
    series_slug: str = "",
    preview_snippet: str = "",
    part_label: str = "",
) -> Path:
    portrait = height > width
    out_path.parent.mkdir(parents=True, exist_ok=True)
    no_person_mode = visual_mode in ("diagram_only", "code_focus")
    effective_part = part_label or _extract_part_label(None, subline, headline)

    if no_person_mode:
        track_accent, track_badge = TRACK_ACCENTS.get((series_slug or "").lower(), ("#22D3EE", "AXISORA TECH"))
        bg = _make_tech_grid_backdrop(width, height, accent_hex=track_accent, bg_slug=background_slug)
        # Dramatic spotlight glow behind central visual & headline for high CTR!
        spot = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        sd = ImageDraw.Draw(spot)
        if track_accent == "#0EA5E9":
            sc = (14, 165, 233, 82)
        elif track_accent == "#F59E0B":
            sc = (245, 158, 11, 82)
        elif track_accent == "#10B981":
            sc = (16, 185, 129, 82)
        else:
            sc = (139, 92, 246, 85)
        sd.ellipse([int(width * -0.15), int(height * 0.14), int(width * 1.15), int(height * 0.72)], fill=sc)
        spot = spot.filter(ImageFilter.GaussianBlur(radius=110))
        bg = Image.alpha_composite(bg, spot)
        # Technology-matched background overlay (Docker containers, Java JVM/{}, Spring nodes, MySQL cylinders!)
        _draw_tech_overlay(bg, series_slug or subline, track_accent)

        draw = ImageDraw.Draw(bg)
        pad_x = 56 if portrait else 52
        top_row_y = 148 if portrait else 44
        # High-CTR Series eyebrow pill
        pill_txt = re.sub(r"\s*[•-]\s*D\d+\b", "", (subline or track_badge), flags=re.IGNORECASE).strip().upper()
        f_sub = _load_font(30 if portrait else 23, bold=True)
        sb = draw.textbbox((0, 0), pill_txt, font=f_sub)
        pill_w = (sb[2] - sb[0]) + 42
        pill_h = 60 if portrait else 48
        draw.rounded_rectangle([pad_x, top_row_y, pad_x + pill_w, top_row_y + pill_h], radius=16, fill=track_accent, outline="#FFFFFF", width=2)
        draw.text((pad_x + 21, top_row_y + (12 if portrait else 10)), pill_txt, font=f_sub, fill="#090D16")

        # Bold glowing PART 01 badge right next to track pill!
        if effective_part:
            _draw_part_badge(bg, effective_part, pad_x + pill_w + 18, top_row_y, portrait=portrait, accent_hex="#FACC15")
            draw = ImageDraw.Draw(bg)

        # HUGE crisp stroked headline (maximum mobile & Shorts-grid readability!)
        clean_head = re.sub(r"^D\d{1,3}\s*[—–-]\s*", "", headline.strip()).upper()
        f_size = 86 if portrait else 62
        f_head = _load_font(f_size, bold=True)
        lines = textwrap.wrap(clean_head, width=15 if portrait else 26)[:3]
        hy_txt = 242 if portrait else 118
        for li, ln in enumerate(lines):
            col = "#FACC15" if li == len(lines) - 1 else "#FFFFFF"
            draw.text((pad_x + 6, hy_txt + 6), ln, font=f_head, fill=(0, 0, 0, 235))
            draw.text((pad_x, hy_txt), ln, font=f_head, fill=col, stroke_width=4, stroke_fill=(6, 10, 18, 255))
            hy_txt += int(f_size * 1.12)

        # Sleek diagram or code visual card with ZERO cartoon characters!
        _draw_full_center_visual_panel(
            img=bg, width=width, height=height, pad=pad_x, portrait=portrait,
            code_snippet=preview_snippet or "Input -> Concept -> Mastery\n+ Zero Fluff Visual Learning",
            visual_type="diagram" if visual_mode == "diagram_only" else "code",
            heading=clean_head, prog=0.45, accent_hex=track_accent, track_label=track_badge,
            banner_bottom=hy_txt + 22, is_cover=True,
        )
        # Clean bottom brand strip on vertical Reel covers
        if portrait:
            draw = ImageDraw.Draw(bg)
            draw.rounded_rectangle([pad_x, height - 150, width - pad_x, height - 74], radius=38, fill=(8, 12, 24, 210), outline=track_accent, width=2)
            f_ft = _load_font(28, bold=True)
            ft = "SAVE FOR LATER  •  @AXISORAFORGE"
            ftb = draw.textbbox((0, 0), ft, font=f_ft)
            draw.text(((width - (ftb[2] - ftb[0])) // 2, height - 129), ft, font=f_ft, fill="#F8FAFC")
        # Crisp small brand logo badge
        logo_sz = 76 if portrait else 58
        logo = _load_logo(logo_sz)
        if logo:
            lx, ly = width - logo_sz - 48, (48 if portrait else 40)
            draw = ImageDraw.Draw(bg)
            draw.rounded_rectangle([lx - 8, ly - 8, lx + logo_sz + 8, ly + logo_sz + 8], radius=18, fill=(8, 12, 24, 225), outline=track_accent, width=3)
            bg.alpha_composite(logo, (lx, ly))
        # Subtle high-contrast outer frame glow for feed pop
        draw = ImageDraw.Draw(bg)
        draw.rectangle([0, 0, width - 1, height - 1], outline=track_accent, width=6)
        bg.convert("RGB").save(out_path, format="PNG", optimize=True)
        return out_path

    # Rich cinematic background (sitcom_cast mode)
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
        hl_up = headline.upper()
        txt = "ALERT: PROD 500" if any(k in hl_up for k in ("PROD", "500", "FRIDAY", "DEPLOY")) else ("GIT DISASTER!" if "GIT" in hl_up or "DELETE" in hl_up else "MAJOR BUG ALERT!")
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

    # Small category accent pill + glowing PART badge above headline (sitcom_cast high-CTR style!)
    if subline:
        f_sub = _load_font(32 if portrait else 24, bold=True)
        sb = draw.textbbox((0, 0), subline.upper(), font=f_sub)
        pill_w = (sb[2] - sb[0]) + 38
        draw.rounded_rectangle([pad_x, hy_txt - 72, pad_x + pill_w, hy_txt - 16], radius=14, fill="#FF6B2B", outline="#FFFFFF", width=2)
        draw.text((pad_x + 19, hy_txt - 62), subline.upper(), font=f_sub, fill="#FFFFFF")
        if effective_part:
            _draw_part_badge(bg, effective_part, pad_x + pill_w + 16, hy_txt - 74, portrait=portrait, accent_hex="#FACC15")
            draw = ImageDraw.Draw(bg)
    elif effective_part:
        _draw_part_badge(bg, effective_part, pad_x, hy_txt - 74, portrait=portrait, accent_hex="#FACC15")
        draw = ImageDraw.Draw(bg)

    for li, ln in enumerate(lines):
        col = "#FACC15" if li == len(lines) - 1 else "#FFFFFF"
        draw.text((pad_x + 6, hy_txt + 6), ln, font=f_head, fill=(0, 0, 0, 235))
        draw.text((pad_x, hy_txt), ln, font=f_head, fill=col, stroke_width=4, stroke_fill=(6, 10, 18, 255))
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


def generate_cover_suite(
    db: Session,
    video: Video,
    custom_headline: Optional[str] = None,
    visual_mode: str = "sitcom_cast",
    series_slug: str = "",
) -> list[VideoCover]:
    """Generate 3 distinct concepts for BOTH Instagram Reel Cover (1080×1920)
    AND YouTube Thumbnail (1280×720), linked to this video version.
    """
    storage = get_storage()
    work_dir = get_temp_dir(f"covers_v{video.id}")
    base_headline = (custom_headline or _default_headline(video)).strip()

    if visual_mode in ("diagram_only", "code_focus"):
        _, track_badge = TRACK_ACCENTS.get((series_slug or "").lower(), ("#22D3EE", "AXISORA TECH"))
        snippet_sample = ""
        if getattr(video, "script", None) and video.script.scenes:
            for sc in sorted(video.script.scenes, key=lambda s: s.scene_order):
                if sc.code_snippet and len(sc.code_snippet.strip()) >= 10:
                    snippet_sample = sc.code_snippet.strip()
                    break
        concepts = [
            {
                "name": "Visual Flow",
                "headline": base_headline,
                "subline": track_badge,
                "char": "",
                "sec": "",
                "bg": "digital-tech",
                "pos": "top",
                "expr": "neutral",
                "score": 95.0,
                "selected": True,
                "snippet": snippet_sample or "Problem -> Visual Model -> Mastery",
            },
            {
                "name": "Before vs After",
                "headline": f"STOP CONFUSING {base_headline[:22]}",
                "subline": f"{track_badge} • VISUAL",
                "char": "",
                "sec": "",
                "bg": "developer-workstation",
                "pos": "top",
                "expr": "neutral",
                "score": 91.0,
                "selected": False,
                "snippet": "- Common Beginner Trap\n- Hard To Debug Later\n+ Clear Mental Model\n+ Production Best Practice",
            },
            {
                "name": "Core Concept",
                "headline": f"{base_headline[:28]} IN 60 SEC",
                "subline": "AXISORA FORGE",
                "char": "",
                "sec": "",
                "bg": "database-world" if "mysql" in (series_slug or "") else "cloud-env",
                "pos": "top",
                "expr": "neutral",
                "score": 89.0,
                "selected": False,
                "snippet": snippet_sample or "Step 1 -> Core Idea\nStep 2 -> How It Runs\nStep 3 -> Key Takeaway",
            },
        ]
    else:
        concepts = [
            {
                "name": "Crisis Alert",
                "headline": base_headline,
                "subline": "TECH COMEDY",
                "char": "junior-java-dev",
                "sec": "senior-dev",
                "bg": "prod-monitoring",
                "pos": "top",
                "expr": "shocked",
                "score": 94.0,
                "selected": True,
                "snippet": "",
            },
            {
                "name": "Senior vs Junior",
                "headline": base_headline,
                "subline": "OFFICE DRAMA",
                "char": "senior-dev",
                "sec": "junior-java-dev",
                "bg": "dev-office",
                "pos": "top",
                "expr": "angry",
                "score": 89.5,
                "selected": False,
                "snippet": "",
            },
            {
                "name": "Code Crash",
                "headline": "1 MISTAKE = PROD DOWN!",
                "subline": "AXISORA FORGE",
                "char": "angry-compiler",
                "sec": "production-server",
                "bg": "server-room",
                "pos": "top",
                "expr": "angry",
                "score": 87.0,
                "selected": False,
                "snippet": "",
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
            part_lbl = _extract_part_label(video, c["subline"], c["headline"])
            used_series_poster = False
            if fmt_key == "reel_cover_9x16" and ci == 0 and series_slug:
                poster_res = _compose_series_poster_9x16(local_png, series_slug=series_slug, part_label=part_lbl)
                used_series_poster = poster_res is not None
            if not used_series_poster:
                _compose_cover_image(
                    out_path=local_png, width=w, height=h,
                    headline=c["headline"], subline=c["subline"],
                    character_slug=c["char"], secondary_character_slug=c["sec"],
                    background_slug=c["bg"], concept_name=c["name"],
                    headline_position=c["pos"], logo_position="top_right",
                    expression=c["expr"],
                    visual_mode=visual_mode,
                    series_slug=series_slug,
                    preview_snippet=c.get("snippet", ""),
                    part_label=part_lbl,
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
    from app.services.content_engine import resolve_visual_mode
    for field in ("headline", "subline", "character_slug", "secondary_character_slug", "background_slug", "headline_position", "logo_position"):
        if field in updates and updates[field] is not None:
            setattr(cover, field, str(updates[field]))
    storage = get_storage()
    work_dir = get_temp_dir(f"cover_edit_{cover.id}")
    local_png = work_dir / f"edited_{cover.id}.png"
    v_mode = "sitcom_cast"
    s_slug = ""
    if getattr(cover, "video", None) and getattr(cover.video, "script", None):
        v_mode = resolve_visual_mode(cover.video.script.series, cover.video.script.category)
        s_slug = (cover.video.script.series.slug if cover.video.script.series else "") or ""
    _compose_cover_image(
        out_path=local_png, width=cover.width, height=cover.height,
        headline=cover.headline, subline=cover.subline,
        character_slug=cover.character_slug, secondary_character_slug=cover.secondary_character_slug,
        background_slug=cover.background_slug, concept_name=cover.concept_name,
        headline_position=cover.headline_position, logo_position=cover.logo_position,
        expression="shocked" if cover.character_slug == "junior-java-dev" else "angry",
        visual_mode=v_mode, series_slug=s_slug,
    )
    key = f"videos/{cover.video_id}/covers/edited_{cover.id}_{abs(hash(cover.headline)) % 100000}.png"
    storage.put_file(local_png, key, "image/png")
    local_png.unlink(missing_ok=True)
    cover.storage_key = key
    db.commit()
    db.refresh(cover)
    return cover
