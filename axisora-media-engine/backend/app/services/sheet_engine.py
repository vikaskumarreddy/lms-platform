"""Multi-View Reference Sheet Maker (100% Free & Local).

Implements the exact consistency rules that stop AI drift across shots:
  - Character Sheet (3 views): Front outfit panel (face cropped/masked in reference prompt
    or labeled OUTFIT ONLY so only ONE clear face portrait locks identity!), second pose/body
    panel, and ONE crisp close-up face portrait panel.
  - Prop Sheet (3 views): Exact item counts & colors, "no label, no text" rule.
  - Location Sheet (2 views): Wide + reverse angle in matched lighting mood, clutter-free,
    dynamic subjects intentionally omitted.
"""
import logging
import re
import textwrap
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from app.models.filmmaker import ReferenceSheet
from app.services.storage import get_storage, get_temp_dir
from app.services.visual_engine import BRAND_ASSETS_DIR, _load_font, load_cinematic_background

logger = logging.getLogger(__name__)

CAST_DIR = BRAND_ASSETS_DIR / "cast"
SETS_DIR = BRAND_ASSETS_DIR / "sets"

DEFAULT_NEGATIVE = (
    "blurry, deformed hands, extra fingers, duplicate face, changing clothes, inconsistent lighting, "
    "text overlays, watermarks, floating objects, waxy plastic skin, uncanny smile, frame flicker"
)

DEFAULT_SHEETS: list[dict] = [
    {
        "kind": "character",
        "slug": "sheet-junior-java-dev",
        "name": "Junior Java Developer (3-View Sheet)",
        "view_count": 3,
        "style_preset": "photorealistic",
        "lighting_mood": "dusk_office_warm_teal",
        "outfit_or_prop_rules": "Young Indian male (24y), wavy dark hair, teal collared overshirt over dark charcoal t-shirt, ID lanyard, no logos, no text.",
        "single_face_lock": True,
        "cast_slug": "junior-java-dev",
        "panels": ["shocked.png", "guilty.png"],
        "prompt_text": (
            "3-panel character reference sheet on clean neutral dark-slate studio background. "
            "Panel 1 (Left, Front Outfit ONLY, head/face omitted above collar): young Indian male software developer torso and arms wearing solid teal open overshirt over plain charcoal crew-neck t-shirt and navy ID lanyard. "
            "Panel 2 (Center, Back/Side Silhouette): same exact teal overshirt, charcoal tee, navy trousers. "
            "Panel 3 (Right, SINGLE Face Reference Portrait): clear expressive close-up face of 24-year-old Indian male with messy wavy dark hair, expressive dark brown eyes, light stubble, warm natural skin texture. "
            "Matching soft neutral daylight across all 3 panels. No text, no logos, no watermarks."
        ),
    },
    {
        "kind": "character",
        "slug": "sheet-senior-dev",
        "name": "Senior Developer (3-View Sheet)",
        "view_count": 3,
        "style_preset": "photorealistic",
        "lighting_mood": "dusk_office_warm_teal",
        "outfit_or_prop_rules": "Indian male tech lead (32y), thin matte-black rectangular glasses, neat short beard, navy blazer over solid heather-grey t-shirt, calm expression.",
        "single_face_lock": True,
        "cast_slug": "senior-dev",
        "panels": ["calm.png", "explaining.png"],
        "prompt_text": (
            "3-panel character reference sheet on clean neutral studio background. "
            "Panel 1 (Left, Front Outfit ONLY, head/face omitted above collar): Indian male senior engineer torso wearing solid navy blazer over plain grey crew-neck t-shirt. "
            "Panel 2 (Center, Side/Gesture Body View): same navy blazer with sleeves neatly fitted, calm hand gesture. "
            "Panel 3 (Right, SINGLE Face Reference Portrait): 32-year-old Indian male with neat styled black hair, trimmed beard, matte dark rectangular eyeglasses, calm confident expression. "
            "Consistent neutral lighting. No text, no logos."
        ),
    },
    {
        "kind": "character",
        "slug": "sheet-angry-compiler",
        "name": "Angry Compiler Bot (3-View Sheet)",
        "view_count": 3,
        "style_preset": "cinematic_3d",
        "lighting_mood": "server_room_crimson_alert",
        "outfit_or_prop_rules": "Compact crimson metallic CRT robot, glowing amber horns, expressive pixel-amber LED face screen, plain chest plate 'javac!'.",
        "single_face_lock": True,
        "cast_slug": "angry-compiler",
        "panels": ["angry.png", "angry.png"],
        "prompt_text": (
            "3-panel character sheet of a compact red brushed-metal retro CRT robot mascot with two glowing amber horns, jointed steel arms, glowing yellow pixel angry eyes and jagged LED mouth on a dark curved glass face screen. "
            "Consistent matte crimson paint and amber emissive glow across all angles. Clean studio backdrop, no extra props."
        ),
    },
    {
        "kind": "character",
        "slug": "sheet-production-server",
        "name": "Production Server Rack (3-View Sheet)",
        "view_count": 3,
        "style_preset": "cinematic_3d",
        "lighting_mood": "server_room_crimson_alert",
        "outfit_or_prop_rules": "Anthropomorphic charcoal rack-mount server chassis, single red top rotating beacon, expressive front LCD face, vertical side LED strip.",
        "single_face_lock": True,
        "cast_slug": "production-server",
        "panels": ["red.png", "red.png"],
        "prompt_text": (
            "3-panel prop/character sheet of an anthropomorphic dark steel server rack cabinet with one red warning siren beacon on top, riveted vents, glowing side LED status strips, and a dark glass CRT front display showing panicked glowing eyes. "
            "Matching dark metallic finish, consistent scale across all panels."
        ),
    },
    {
        "kind": "prop",
        "slug": "sheet-prop-laptop-alert",
        "name": "Developer Laptop + Red Alert (3-View Prop)",
        "view_count": 3,
        "style_preset": "photorealistic",
        "lighting_mood": "dusk_office_warm_teal",
        "outfit_or_prop_rules": "1 matte space-grey 14-inch aluminum laptop, 1 dark ceramic coffee mug on right side, terminal glow crimson red. No brand logos, no readable stickers.",
        "single_face_lock": False,
        "cast_slug": "",
        "panels": [],
        "prompt_text": (
            "3-view prop reference sheet on neutral grey background: one matte space-grey 14-inch aluminum laptop open at 110 degrees displaying a glowing red error screen strip, paired with one solid matte black ceramic coffee mug with no logo. "
            "Exact count: 1 laptop, 1 mug. Front view, 45-degree side view, top-down view. No text labels, no brand logos."
        ),
    },
    {
        "kind": "location",
        "slug": "sheet-loc-it-office",
        "name": "Modern Indian IT Office — Dusk (2-View)",
        "view_count": 2,
        "style_preset": "photorealistic",
        "lighting_mood": "dusk_office_warm_teal",
        "outfit_or_prop_rules": "Empty of people. Floor-to-ceiling windows overlooking dusk skyline, dual-monitor desks, warm desk lamps, cool blue dusk ambient light.",
        "single_face_lock": False,
        "bg_file": "dev_office.jpg",
        "prompt_text": (
            "2-view architectural location reference sheet of a modern Indian IT software office at dusk (6:00 PM). "
            "View 1 (Wide Establishing): open floor desks, dual monitors, glass skyline windows with warm city lights. "
            "View 2 (Reverse Desk Angle): wooden desk with lamp and potted plant facing office corridor. "
            "Matched warm-amber + cool-dusk lighting. Completely empty of people and moving characters. Sharp deep-focus smartphone-ready realism."
        ),
    },
    {
        "kind": "location",
        "slug": "sheet-loc-server-red",
        "name": "Production Server Room — Alert Red (2-View)",
        "view_count": 2,
        "style_preset": "photorealistic",
        "lighting_mood": "server_room_crimson_alert",
        "outfit_or_prop_rules": "Empty of people. Narrow aisle flanked by black server racks with glowing crimson warning LEDs, dark reflective floor, cool deep focus.",
        "single_face_lock": False,
        "bg_file": "server_room_red.jpg",
        "prompt_text": (
            "2-view location reference sheet of an enterprise data center server corridor under red alert lighting. "
            "View 1 (Center Aisle): tall symmetrical black server racks with blinking red LED strips reflecting off dark floor. "
            "View 2 (Diagonal Rack Detail): close perspective of steel rack doors and cable trays. Empty of people."
        ),
    },
    {
        "kind": "location",
        "slug": "sheet-loc-server-green",
        "name": "Production Server Room — Healthy Green (2-View)",
        "view_count": 2,
        "style_preset": "photorealistic",
        "lighting_mood": "server_room_emerald_ok",
        "outfit_or_prop_rules": "Empty of people. Same exact corridor geometry as Red Alert sheet, all LEDs switched to steady emerald-teal healthy status.",
        "single_face_lock": False,
        "bg_file": "server_room_green.jpg",
        "prompt_text": (
            "2-view location reference sheet matching the server corridor geometry, with all LED indicators switched to calm emerald-green and cyan healthy glow. "
            "Empty of people, consistent perspective, deep sharp background."
        ),
    },
]


def _slugify(val: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (val or "sheet").lower()).strip("-")
    return (s[:72] or "sheet")


def _fit_panel(src: Image.Image, pw: int, ph: int, crop_mode: str = "contain") -> Image.Image:
    im = src.convert("RGBA")
    sw, sh = im.size
    if crop_mode == "cover":
        scale = max(pw / sw, ph / sh)
        nw, nh = max(1, int(sw * scale)), max(1, int(sh * scale))
        rz = im.resize((nw, nh), Image.Resampling.LANCZOS)
        x0, y0 = (nw - pw) // 2, (nh - ph) // 2
        return rz.crop((x0, y0, x0 + pw, y0 + ph))
    scale = min(pw / sw, ph / sh)
    nw, nh = max(1, int(sw * scale)), max(1, int(sh * scale))
    rz = im.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (pw, ph), (18, 24, 38, 255))
    canvas.alpha_composite(rz, ((pw - nw) // 2, ph - nh))
    return canvas


def _render_sheet_png(sheet_cfg: dict, out_png: Path) -> Path:
    """Compose a real labeled multi-view reference sheet PNG (1440×680)."""
    W, H = 1440, 680
    pad = 28
    top_bar = 76
    canvas = Image.new("RGBA", (W, H), (10, 15, 28, 255))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(26, bold=True)
    f_sub = _load_font(16, bold=False)
    f_lbl = _load_font(15, bold=True)
    f_body = _load_font(18, bold=False)

    kind = sheet_cfg["kind"]
    accent = (255, 107, 43) if kind == "character" else ((45, 212, 191) if kind == "location" else (250, 204, 21))
    draw.rectangle([0, 0, W, top_bar], fill=(15, 22, 40, 255))
    draw.text((pad, 14), f"{kind.upper()} REFERENCE SHEET  •  {sheet_cfg['name']}", font=f_title, fill="#F8FAFC")
    rule_badge = f"{sheet_cfg.get('view_count', 3)} VIEWS  •  LIGHTING: {sheet_cfg.get('lighting_mood', '').upper()}  •  STYLE: {sheet_cfg.get('style_preset', '').upper()}"
    if kind == "character" and sheet_cfg.get("single_face_lock"):
        rule_badge += "  •  SINGLE-FACE LOCK"
    draw.text((pad, 48), rule_badge, font=f_sub, fill=accent)

    inner_y = top_bar + 18
    inner_h = H - inner_y - 24
    cast_slug = sheet_cfg.get("cast_slug", "")
    bg_file = sheet_cfg.get("bg_file", "")

    if kind == "character" and cast_slug and (CAST_DIR / cast_slug).is_dir():
        p_files = [CAST_DIR / cast_slug / n for n in sheet_cfg.get("panels", []) if (CAST_DIR / cast_slug / n).is_file()]
        if not p_files:
            p_files = sorted([p for p in (CAST_DIR / cast_slug).glob("*.png") if "_raw" not in p.stem])
        primary_img = Image.open(p_files[0]).convert("RGBA") if p_files else None
        alt_img = Image.open(p_files[min(1, len(p_files) - 1)]).convert("RGBA") if p_files else None
        pw = (W - pad * 4) // 3
        labels = [
            "VIEW 1: OUTFIT ONLY (HEAD CROPPED)",
            "VIEW 2: POSE / SILHOUETTE",
            "VIEW 3: SINGLE FACE LOCK (HERO)",
        ]
        for idx in range(3):
            px = pad + idx * (pw + pad)
            draw.rounded_rectangle([px, inner_y, px + pw, inner_y + inner_h], radius=14, fill=(20, 28, 46, 255), outline=accent if idx == 2 else (71, 85, 105), width=3 if idx == 2 else 2)
            if primary_img is not None:
                if idx == 0:
                    # Exact headless front-body crop trick from the tutorial!
                    sw, sh = primary_img.size
                    crop_src = alt_img if alt_img is not None else primary_img
                    cw, ch = crop_src.size
                    outfit_crop = crop_src.crop((0, int(ch * 0.44), cw, ch))
                    panel_im = _fit_panel(outfit_crop, pw - 16, inner_h - 52, "contain")
                elif idx == 1:
                    panel_im = _fit_panel(alt_img or primary_img, pw - 16, inner_h - 52, "contain")
                else:
                    # Tight single-face portrait reference
                    sw, sh = primary_img.size
                    face_crop = primary_img.crop((int(sw * 0.08), 0, int(sw * 0.92), int(sh * 0.54)))
                    panel_im = _fit_panel(face_crop, pw - 16, inner_h - 52, "contain")
                canvas.alpha_composite(panel_im, (px + 8, inner_y + 42))
            draw.text((px + 14, inner_y + 12), labels[idx], font=f_lbl, fill=accent if idx == 2 else "#CBD5E1")

    elif kind == "location" and bg_file and (SETS_DIR / bg_file).is_file():
        src = Image.open(SETS_DIR / bg_file).convert("RGBA")
        pw = (W - pad * 3) // 2
        sw, sh = src.size
        # View 1: Wide Establishing | View 2: Tight Reverse Crop
        views = [
            ("VIEW 1: WIDE ESTABLISHING (NO CHARACTERS)", src),
            ("VIEW 2: REVERSE / MID-DEPTH ANGLE", src.crop((int(sw * 0.14), int(sh * 0.18), int(sw * 0.86), int(sh * 0.82)))),
        ]
        for idx, (lbl, vim) in enumerate(views):
            px = pad + idx * (pw + pad)
            draw.rounded_rectangle([px, inner_y, px + pw, inner_y + inner_h], radius=14, fill=(20, 28, 46, 255), outline=accent, width=2)
            panel_im = _fit_panel(vim, pw - 12, inner_h - 50, "cover")
            canvas.alpha_composite(panel_im, (px + 6, inner_y + 42))
            draw.text((px + 14, inner_y + 12), lbl, font=f_lbl, fill="#E2E8F0")
    else:
        # Clean prompt-spec card (for newly created props / custom characters / locations awaiting art)
        draw.rounded_rectangle([pad, inner_y, W - pad, inner_y + inner_h], radius=16, fill=(18, 25, 42, 255), outline=accent, width=2)
        draw.text((pad + 28, inner_y + 26), "EXACT GENERATION SPEC (COPY INTO FREE IMAGE GENERATOR / COMFYUI)", font=f_lbl, fill=accent)
        y = inner_y + 68
        for ln in textwrap.wrap(sheet_cfg.get("prompt_text", ""), width=96)[:10]:
            draw.text((pad + 28, y), ln, font=f_body, fill="#F1F5F9")
            y += 30
        draw.line([pad + 28, y + 18, W - pad - 28, y + 18], fill=(71, 85, 105), width=2)
        draw.text((pad + 28, y + 36), "LOCKED RULES:", font=f_lbl, fill="#38BDF8")
        ry = y + 66
        for ln in textwrap.wrap(sheet_cfg.get("outfit_or_prop_rules", ""), width=96)[:4]:
            draw.text((pad + 28, ry), ln, font=f_body, fill="#CBD5E1")
            ry += 28

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_png, format="PNG")
    return out_png


def seed_default_sheets(db: Session) -> list[ReferenceSheet]:
    """Idempotently seed default multi-view Character, Prop & Location reference sheets."""
    storage = get_storage()
    work_dir = get_temp_dir("seed_sheets")
    created_or_existing: list[ReferenceSheet] = []
    try:
        for cfg in DEFAULT_SHEETS:
            existing = db.query(ReferenceSheet).filter(ReferenceSheet.slug == cfg["slug"]).first()
            if existing:
                if not existing.image_storage_key or not storage.exists(existing.image_storage_key):
                    png = _render_sheet_png(cfg, work_dir / f"{cfg['slug']}.png")
                    key, _, _ = storage.put_file(png, f"reference_sheets/{cfg['slug']}.png", "image/png")
                    existing.image_storage_key = key
                    db.commit()
                created_or_existing.append(existing)
                continue

            png = _render_sheet_png(cfg, work_dir / f"{cfg['slug']}.png")
            key, _, _ = storage.put_file(png, f"reference_sheets/{cfg['slug']}.png", "image/png")
            sheet = ReferenceSheet(
                kind=cfg["kind"],
                name=cfg["name"],
                slug=cfg["slug"],
                view_count=cfg["view_count"],
                style_preset=cfg["style_preset"],
                lighting_mood=cfg["lighting_mood"],
                outfit_or_prop_rules=cfg["outfit_or_prop_rules"],
                single_face_lock=bool(cfg.get("single_face_lock", cfg["kind"] == "character")),
                prompt_text=cfg["prompt_text"],
                negative_prompt=DEFAULT_NEGATIVE,
                image_storage_key=key,
                asset_version="v1-free-sheet",
                is_locked=True,
                meta={"cast_slug": cfg.get("cast_slug", ""), "bg_file": cfg.get("bg_file", "")},
            )
            db.add(sheet)
            db.commit()
            db.refresh(sheet)
            created_or_existing.append(sheet)
    finally:
        import shutil
        shutil.rmtree(work_dir, ignore_errors=True)
    return created_or_existing


def create_reference_sheet(
    db: Session,
    kind: str,
    name: str,
    outfit_or_prop_rules: str,
    lighting_mood: str = "dusk_office_warm_teal",
    style_preset: str = "photorealistic",
    single_face_lock: bool = True,
    prompt_text: str = "",
) -> ReferenceSheet:
    kind = kind if kind in ("character", "prop", "location") else "character"
    view_count = 2 if kind == "location" else 3
    base_slug = f"sheet-{kind}-{_slugify(name)}"
    slug = base_slug
    n = 2
    while db.query(ReferenceSheet).filter(ReferenceSheet.slug == slug).first():
        slug = f"{base_slug}-{n}"
        n += 1

    if not prompt_text.strip():
        if kind == "character":
            prompt_text = (
                f"3-panel character reference sheet, {style_preset}. "
                f"Panel 1 (Front Outfit ONLY, head/face omitted above collar): {outfit_or_prop_rules}. "
                f"Panel 2 (Back/Side Silhouette): exact same solid-color outfit. "
                f"Panel 3 (SINGLE Face Reference Portrait): clear expressive close-up face. "
                f"Lighting: {lighting_mood}. No text, no logos."
            )
        elif kind == "prop":
            prompt_text = (
                f"3-view prop reference sheet on neutral backdrop, {style_preset}. "
                f"Exact count and color lock: {outfit_or_prop_rules}. "
                f"Front, 45-degree side, top-down views. No labels, no text, no watermarks."
            )
        else:
            prompt_text = (
                f"2-view architectural location reference sheet, {style_preset}. "
                f"View 1 (Wide Establishing) and View 2 (Reverse Angle): {outfit_or_prop_rules}. "
                f"Lighting: {lighting_mood}. Completely empty of people and moving subjects. Sharp deep focus."
            )

    storage = get_storage()
    work_dir = get_temp_dir("new_sheet")
    try:
        png = _render_sheet_png(
            {
                "kind": kind,
                "name": name,
                "view_count": view_count,
                "style_preset": style_preset,
                "lighting_mood": lighting_mood,
                "outfit_or_prop_rules": outfit_or_prop_rules,
                "single_face_lock": single_face_lock and kind == "character",
                "prompt_text": prompt_text,
            },
            work_dir / f"{slug}.png",
        )
        key, _, _ = storage.put_file(png, f"reference_sheets/{slug}.png", "image/png")
    finally:
        import shutil
        shutil.rmtree(work_dir, ignore_errors=True)

    sheet = ReferenceSheet(
        kind=kind,
        name=name.strip()[:140],
        slug=slug,
        view_count=view_count,
        style_preset=style_preset,
        lighting_mood=lighting_mood,
        outfit_or_prop_rules=outfit_or_prop_rules.strip(),
        single_face_lock=bool(single_face_lock and kind == "character"),
        prompt_text=prompt_text.strip(),
        negative_prompt=DEFAULT_NEGATIVE,
        image_storage_key=key,
        asset_version="v1-free-sheet",
        is_locked=True,
        meta={},
    )
    db.add(sheet)
    db.commit()
    db.refresh(sheet)
    return sheet
