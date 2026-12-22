"""Cinematic 3D CGI Cast & Set Compositor + Articulated SVG Fallback Engine.

Loads persistent high-resolution 3D animated character cutouts from:
  backend/app/assets/cast/{character_slug}/{expression}.png
and cinema-grade 3D lit environments from:
  backend/app/assets/sets/{set_name}.jpg

Adds real animated motion (breathing, recoil shake, guilty entry, jump celebration,
lip-sync reactive speech pulse & rim glow, alert vignettes, VHS rewind flashback FX,
large red-vs-green code diff panels, and crisp mobile-safe highlighted subtitles).
"""
import html
import io
import logging
import math
import re
import textwrap
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from app.services.facial_rig import animate_3d_cast_frame, defringe_white_halo
from app.services.lip_sync import mouth_shape_at

logger = logging.getLogger(__name__)

BRAND_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
CAST_DIR = BRAND_ASSETS_DIR / "cast"
SETS_DIR = BRAND_ASSETS_DIR / "sets"

CHARACTER_SPECS: dict[str, dict] = {
    "junior-java-dev": {
        "name": "Junior Java Dev", "kind": "human", "skin": "#D9A077", "hair": "#1C1A24",
        "outfit": "#0EA5A4", "outfit_dark": "#0B7271", "accent": "#F59E0B",
        "glasses": False, "beard": False, "prop": "coffee", "badge": "JR", "sub_color": "#2DD4BF",
    },
    "senior-dev": {
        "name": "Senior Developer", "kind": "human", "skin": "#C68B59", "hair": "#2B2433",
        "outfit": "#1E3A5F", "outfit_dark": "#13253D", "accent": "#FF6B2B",
        "glasses": True, "beard": True, "prop": "laptop", "badge": "SR", "sub_color": "#FF9248",
    },
    "angry-compiler": {
        "name": "Angry Compiler", "kind": "bot", "body": "#DC2626", "body_dark": "#991B1B",
        "screen": "#1F0B0B", "accent": "#FBBF24", "label": "javac!", "sub_color": "#F87171",
    },
    "dba-hero": {
        "name": "Database Administrator", "kind": "human", "skin": "#CF9568", "hair": "#1E1B24",
        "outfit": "#6D28D9", "outfit_dark": "#4C1D95", "accent": "#38BDF8",
        "glasses": True, "beard": False, "prop": "db", "badge": "DBA", "sub_color": "#C084FC",
    },
    "git-conflict": {
        "name": "Git Merge Conflict", "kind": "bot", "body": "#F97316", "body_dark": "#0891B2",
        "screen": "#0F172A", "accent": "#FACC15", "label": "<<<>>>", "sub_color": "#FB923C",
    },
    "spring-boot-app": {
        "name": "Spring Boot Bot", "kind": "bot", "body": "#16A34A", "body_dark": "#15803D",
        "screen": "#0B2214", "accent": "#86EFAC", "label": "BOOT", "sub_color": "#4ADE80",
    },
    "production-server": {
        "name": "Production Server", "kind": "bot", "body": "#334155", "body_dark": "#1E293B",
        "screen": "#020617", "accent": "#EF4444", "label": "PROD", "sub_color": "#FB7185",
    },
    "eng-student": {
        "name": "Engineering Student", "kind": "human", "skin": "#DDA87F", "hair": "#18181B",
        "outfit": "#FF6B2B", "outfit_dark": "#C2410C", "accent": "#22D3EE",
        "glasses": False, "beard": False, "prop": "notebook", "badge": "BTech", "sub_color": "#FDBA74",
    },
    "interviewer": {
        "name": "Tech Interviewer", "kind": "human", "skin": "#B98055", "hair": "#1F2937",
        "outfit": "#374151", "outfit_dark": "#111827", "accent": "#10B981",
        "glasses": True, "beard": False, "prop": "notebook", "badge": "HR", "sub_color": "#34D399",
    },
    "cloud-engineer": {
        "name": "Cloud Engineer", "kind": "human", "skin": "#CFA075", "hair": "#1E293B",
        "outfit": "#0284C7", "outfit_dark": "#0369A1", "accent": "#38BDF8",
        "glasses": False, "beard": True, "prop": "laptop", "badge": "AWS", "sub_color": "#38BDF8",
    },
}

BACKGROUND_PALETTES: dict[str, dict[str, str]] = {
    "dev-office": {"top": "#0C152B", "mid": "#17274F", "bot": "#090F1E", "accent": "#FF6B2B", "glow": "#38BDF8"},
    "college-classroom": {"top": "#10283A", "mid": "#1B4657", "bot": "#0B1B28", "accent": "#F59E0B", "glow": "#2DD4BF"},
    "developer-workstation": {"top": "#090E1C", "mid": "#181B38", "bot": "#060911", "accent": "#22D3EE", "glow": "#8B5CF6"},
    "server-room": {"top": "#0A0C16", "mid": "#1E1226", "bot": "#06070C", "accent": "#EF4444", "glow": "#F97316"},
    "prod-monitoring": {"top": "#0B0D18", "mid": "#26101B", "bot": "#070811", "accent": "#EF4444", "glow": "#F59E0B"},
    "interview-room": {"top": "#0F172A", "mid": "#1E293B", "bot": "#0A1020", "accent": "#10B981", "glow": "#38BDF8"},
    "database-world": {"top": "#0B1024", "mid": "#23194B", "bot": "#070A18", "accent": "#8B5CF6", "glow": "#38BDF8"},
    "cloud-env": {"top": "#081C32", "mid": "#0E3A5F", "bot": "#071426", "accent": "#38BDF8", "glow": "#22D3EE"},
    "digital-tech": {"top": "#0A0F1F", "mid": "#1A1446", "bot": "#060913", "accent": "#FF6B2B", "glow": "#22D3EE"},
}

EXPR_ALIASES = {
    "panic": ["shocked", "panic", "angry"],
    "shocked": ["shocked", "panic"],
    "confused": ["guilty", "confused", "thinking"],
    "guilty": ["guilty", "confused", "neutral"],
    "cry": ["shocked", "guilty", "sad"],
    "sad": ["guilty", "sad", "neutral"],
    "disappointed": ["guilty", "sad", "neutral"],
    "happy": ["happy", "celebrate", "proud", "guilty", "calm", "default"],
    "celebrate": ["happy", "celebrate", "guilty", "calm", "default"],
    "proud": ["happy", "celebrate", "explaining", "calm", "default"],
    "thinking": ["thinking", "explaining", "calm", "guilty", "default"],
    "explaining": ["explaining", "calm", "default"],
    "angry": ["angry", "calm", "default"],
    "neutral": ["calm", "default", "happy", "guilty"],
}

_CAST_MEM_CACHE: dict[str, Image.Image] = {}
_SET_MEM_CACHE: dict[str, Image.Image] = {}


def has_3d_cast_asset(slug: str) -> bool:
    d = CAST_DIR / slug
    if not d.is_dir():
        return False
    return any(p.suffix.lower() == ".png" and "_raw" not in p.stem for p in d.iterdir() if p.is_file())


def _find_3d_cast_png(slug: str, expression: str, status_glow: str = "normal") -> Optional[Path]:
    d = CAST_DIR / slug
    if not d.is_dir():
        return None
    if slug == "production-server" and status_glow == "green_ok" and (d / "green.png").is_file():
        return d / "green.png"
    if slug == "production-server" and status_glow == "red_alert" and (d / "red.png").is_file():
        return d / "red.png"
    expr = (expression or "neutral").lower()
    candidates = [expr] + EXPR_ALIASES.get(expr, []) + ["default", "calm", "happy", "shocked", "angry", "guilty"]
    for c in candidates:
        p = d / f"{c}.png"
        if p.is_file():
            return p
    pngs = [p for p in sorted(d.glob("*.png")) if "_raw" not in p.stem]
    return pngs[0] if pngs else None


def load_cinematic_background(slug: str, width: int, height: int, alert_mode: bool = False, green_mode: bool = False) -> Optional[Image.Image]:
    """Load real cinema-grade 3D background JPG cropped to fill target aspect ratio with subtle atmospheric contrast."""
    if green_mode:
        names = ["server_room_green.jpg", "dev_office.jpg"]
    elif alert_mode or slug in ("prod-monitoring", "server-room"):
        names = ["server_room_red.jpg", "dev_office.jpg"]
    elif slug in ("dev-office", "developer-workstation", "interview-room", "college-classroom"):
        names = ["dev_office.jpg", "server_room_green.jpg"]
    elif slug in ("database-world", "cloud-env"):
        names = ["server_room_green.jpg", "dev_office.jpg"]
    else:
        names = ["dev_office.jpg", "server_room_red.jpg"]

    chosen = next((SETS_DIR / n for n in names if (SETS_DIR / n).is_file()), None)
    if not chosen:
        return None

    key = f"{chosen.name}:{width}x{height}:{alert_mode}:{green_mode}"
    if key in _SET_MEM_CACHE:
        return _SET_MEM_CACHE[key].copy()

    src = Image.open(chosen).convert("RGBA")
    sw, sh = src.size
    scale = max(width / sw, height / sh)
    nw, nh = int(sw * scale) + 2, int(sh * scale) + 2
    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - width) // 2
    top = (nh - height) // 2
    cropped = resized.crop((left, top, left + width, top + height))

    # Slight cinematic darken + crisp blur for foreground character pop
    cropped = ImageEnhance.Brightness(cropped).enhance(0.74 if not alert_mode else 0.70)
    cropped = ImageEnhance.Contrast(cropped).enhance(1.08)
    cropped = cropped.filter(ImageFilter.GaussianBlur(radius=1.8))

    # Soft vignette
    vig = Image.new("RGBA", (width, height), (4, 8, 18, 0))
    vd = ImageDraw.Draw(vig)
    vd.rectangle([0, 0, width, int(height * 0.22)], fill=(4, 8, 18, 95))
    vd.rectangle([0, int(height * 0.72), width, height], fill=(4, 8, 18, 165))
    vig = vig.filter(ImageFilter.GaussianBlur(radius=42))
    out = Image.alpha_composite(cropped, vig)
    _SET_MEM_CACHE[key] = out
    return out.copy()


def load_character_visual(
    slug: str,
    expression: str = "neutral",
    size: int = 560,
    mouth_shape: str = "closed",
    blink: bool = False,
    blink_amount: float = 0.0,
    flash_amt: float = 0.0,
    scene_mood: str = "office",
    head_tilt_deg: float = 0.0,
    left_arm_deg: float = 0.0,
    right_arm_deg: float = 0.0,
    eye_shift: float = 0.0,
    status_glow: str = "normal",
    speaking: bool = False,
) -> Image.Image:
    """Return a crisp RGBA character image: prefers persistent 3D CGI PNG cutout animated via
    pixel-level facial rig (mouth warp, eyelid blinks, bot LED pulse, siren flash, defringed
    edges & scene-matched rim lighting); falls back to articulated SVG.
    """
    png_path = _find_3d_cast_png(slug, expression, status_glow=status_glow)
    if png_path is not None:
        ckey = f"3d_defr:{png_path.name}:{slug}"
        if ckey not in _CAST_MEM_CACHE:
            _CAST_MEM_CACHE[ckey] = defringe_white_halo(Image.open(png_path).convert("RGBA"))
        base = _CAST_MEM_CACHE[ckey]
        bw, bh = base.size
        pulse = 1.0
        if speaking:
            pulse = {"wide": 1.022, "surprise": 1.032, "open": 1.015, "slight": 1.007}.get(mouth_shape, 1.0)
        target_h = int(size * pulse)
        target_w = max(1, int(bw * (target_h / bh)))
        # Resize first to target height so rig runs at exact display resolution (fast & crisp!)
        img = base.resize((target_w, target_h), Image.Resampling.LANCZOS)

        eff_blink = max(blink_amount, 1.0 if blink else 0.0)
        eff_mood = "recovery" if status_glow == "green_ok" else ("alert" if status_glow == "red_alert" else scene_mood)
        rig_key = f"{slug}/{png_path.name}"
        img = animate_3d_cast_frame(
            img,
            rig_key=rig_key,
            mouth_shape=mouth_shape,
            blink_amount=eff_blink,
            flash_amt=flash_amt,
            scene_mood=eff_mood,
            speaking=speaking,
        )

        if abs(head_tilt_deg) >= 0.4:
            img = img.rotate(head_tilt_deg * 0.55, resample=Image.Resampling.BICUBIC, expand=True)

        # Subtle color-coded cinematic rim boost during active server states
        if status_glow == "red_alert":
            tint = Image.new("RGBA", img.size, (239, 68, 68, int(18 + 26 * max(0.0, flash_amt))))
            img = Image.alpha_composite(img, Image.composite(tint, Image.new("RGBA", img.size, (0, 0, 0, 0)), img.split()[3]))
        elif status_glow == "green_ok":
            tint = Image.new("RGBA", img.size, (16, 185, 129, 32))
            img = Image.alpha_composite(img, Image.composite(tint, Image.new("RGBA", img.size, (0, 0, 0, 0)), img.split()[3]))
        return img

    # Graceful fallback to articulated vector rig
    svg = render_character_svg(
        slug, expression=expression, size=int(size * 0.85), mouth_shape=mouth_shape,
        blink=(blink or blink_amount >= 0.5), head_tilt_deg=head_tilt_deg, left_arm_deg=left_arm_deg,
        right_arm_deg=right_arm_deg, eye_shift=eye_shift, status_glow=status_glow,
    )
    return _svg_to_pil(svg)


def _mouth_svg(mouth_shape: str, expression: str, mouth_col: str) -> str:
    ms = (mouth_shape or "closed").lower()
    if ms == "surprise":
        return f'<ellipse cx="140" cy="148" rx="14" ry="18" fill="#7F1D1D" stroke="{mouth_col}" stroke-width="3.5"/>'
    if ms == "wide":
        return f'<ellipse cx="140" cy="146" rx="18" ry="12" fill="#450A0A" stroke="{mouth_col}" stroke-width="3.2"/>'
    if ms == "open":
        return f'<ellipse cx="140" cy="145" rx="13" ry="8" fill="#450A0A" stroke="{mouth_col}" stroke-width="3"/>'
    if ms == "slight":
        return f'<ellipse cx="140" cy="145" rx="10" ry="3.5" fill="#450A0A" stroke="{mouth_col}" stroke-width="2.5"/>'
    if ms == "smile" or expression in ("happy", "proud", "laugh", "celebrate"):
        return f'<path d="M 114 139 Q 140 163 166 139" stroke="{mouth_col}" stroke-width="5" fill="none" stroke-linecap="round"/>'
    if expression == "angry":
        return f'<path d="M 116 150 Q 140 133 164 150" stroke="{mouth_col}" stroke-width="5" fill="none" stroke-linecap="round"/>'
    return f'<path d="M 122 145 Q 140 151 158 145" stroke="{mouth_col}" stroke-width="4.5" fill="none" stroke-linecap="round"/>'


def _expression_face(expression: str, mouth_shape: str = "closed", blink: bool = False, eye_shift: float = 0.0, color: str = "#111827", bot_mode: bool = False) -> str:
    expr = (expression or "neutral").lower()
    eye_col = "#FEF08A" if bot_mode else color
    mouth_col = "#FCA5A5" if (bot_mode and expr in ("angry", "panic", "shocked")) else eye_col
    if blink:
        eyes = f'<line x1="104" y1="114" x2="128" y2="114" stroke="{eye_col}" stroke-width="5" stroke-linecap="round"/><line x1="152" y1="114" x2="176" y2="114" stroke="{eye_col}" stroke-width="5" stroke-linecap="round"/>'
    elif expr in ("happy", "proud", "laugh", "celebrate"):
        eyes = f'<path d="M 105 114 Q 116 101 127 114" stroke="{eye_col}" stroke-width="5" fill="none" stroke-linecap="round"/><path d="M 153 114 Q 164 101 175 114" stroke="{eye_col}" stroke-width="5" fill="none" stroke-linecap="round"/>'
    elif expr == "angry":
        eyes = f'<line x1="98" y1="94" x2="129" y2="105" stroke="{eye_col}" stroke-width="5.5" stroke-linecap="round"/><line x1="182" y1="94" x2="151" y2="105" stroke="{eye_col}" stroke-width="5.5" stroke-linecap="round"/><circle cx="{116 + eye_shift}" cy="116" r="7.5" fill="{eye_col}"/><circle cx="{164 + eye_shift}" cy="116" r="7.5" fill="{eye_col}"/>'
    elif expr in ("shocked", "panic"):
        eyes = f'<circle cx="116" cy="111" r="12" fill="#FFFFFF" stroke="{eye_col}" stroke-width="3.5"/><circle cx="164" cy="111" r="12" fill="#FFFFFF" stroke="{eye_col}" stroke-width="3.5"/><circle cx="{116 + eye_shift}" cy="111" r="5" fill="#0F172A"/><circle cx="{164 + eye_shift}" cy="111" r="5" fill="#0F172A"/>'
    else:
        eyes = f'<circle cx="{116 + eye_shift}" cy="114" r="7.5" fill="{eye_col}"/><circle cx="{164 + eye_shift}" cy="114" r="7.5" fill="{eye_col}"/>'
    return eyes + _mouth_svg(mouth_shape, expr, mouth_col)


def render_character_svg(
    slug: str, expression: str = "neutral", size: int = 340, mouth_shape: str = "closed",
    blink: bool = False, head_tilt_deg: float = 0.0, left_arm_deg: float = 0.0,
    right_arm_deg: float = 0.0, eye_shift: float = 0.0, status_glow: str = "normal",
) -> str:
    spec = CHARACTER_SPECS.get(slug, CHARACTER_SPECS["senior-dev"])
    if spec["kind"] == "bot":
        body = "#EF4444" if status_glow == "red_alert" else ("#10B981" if status_glow == "green_ok" else spec["body"])
        body_dark = "#991B1B" if status_glow == "red_alert" else ("#047857" if status_glow == "green_ok" else spec["body_dark"])
        accent = "#FEF08A" if status_glow == "red_alert" else ("#A7F3D0" if status_glow == "green_ok" else spec["accent"])
        face = _expression_face(expression, mouth_shape=mouth_shape, blink=blink, eye_shift=eye_shift, bot_mode=True)
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 360" width="{size}" height="{int(size * 360 / 300)}">
  <defs><linearGradient id="bg_{slug}" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="{body}"/><stop offset="100%" stop-color="{body_dark}"/></linearGradient></defs>
  <g transform="translate(10,0)">
    <g transform="rotate({left_arm_deg:.1f} 64 235)"><rect x="26" y="226" width="42" height="22" rx="11" fill="{body_dark}"/><circle cx="24" cy="237" r="13" fill="{accent}"/></g>
    <g transform="rotate({right_arm_deg:.1f} 216 235)"><rect x="212" y="226" width="42" height="22" rx="11" fill="{body_dark}"/><circle cx="256" cy="237" r="13" fill="{accent}"/></g>
    <g transform="rotate({head_tilt_deg:.1f} 140 160)">
      <line x1="100" y1="56" x2="78" y2="20" stroke="{accent}" stroke-width="7" stroke-linecap="round"/><circle cx="76" cy="18" r="10" fill="{accent}"/>
      <line x1="180" y1="56" x2="202" y2="20" stroke="{accent}" stroke-width="7" stroke-linecap="round"/><circle cx="204" cy="18" r="10" fill="{accent}"/>
      <rect x="40" y="56" width="200" height="148" rx="28" fill="url(#bg_{slug})"/>
      <rect x="58" y="74" width="164" height="112" rx="18" fill="{spec['screen']}" stroke="{accent}" stroke-width="3.5"/>
      {face}
    </g>
    <rect x="64" y="214" width="152" height="96" rx="24" fill="url(#bg_{slug})"/>
    <rect x="92" y="240" width="96" height="42" rx="10" fill="{spec['screen']}"/>
    <text x="140" y="268" text-anchor="middle" fill="{accent}" font-family="DejaVu Sans Mono" font-weight="bold" font-size="18">{html.escape(spec.get('label','BOT'))}</text>
    <ellipse cx="140" cy="326" rx="78" ry="10" fill="#000" fill-opacity="0.35"/>
  </g>
</svg>"""
    face = _expression_face(expression, mouth_shape=mouth_shape, blink=blink, eye_shift=eye_shift)
    glasses = '<rect x="96" y="99" width="38" height="28" rx="8" fill="none" stroke="#1E293B" stroke-width="4"/><rect x="146" y="99" width="38" height="28" rx="8" fill="none" stroke="#1E293B" stroke-width="4"/><line x1="134" y1="112" x2="146" y2="112" stroke="#1E293B" stroke-width="4"/>' if spec.get("glasses") else ""
    beard = f'<path d="M 88 134 Q 140 190 192 134 Q 190 176 140 182 Q 90 176 88 134 Z" fill="{spec["hair"]}" fill-opacity="0.82"/>' if spec.get("beard") else ""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 360" width="{size}" height="{int(size * 360 / 300)}">
  <defs><linearGradient id="suit_{slug}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{spec['outfit']}"/><stop offset="100%" stop-color="{spec['outfit_dark']}"/></linearGradient></defs>
  <g transform="translate(10,0)">
    <g transform="rotate({left_arm_deg:.1f} 72 224)"><path d="M 74 220 L 28 268" stroke="{spec['outfit']}" stroke-width="26" stroke-linecap="round"/><circle cx="24" cy="272" r="14" fill="{spec['skin']}"/></g>
    <g transform="rotate({right_arm_deg:.1f} 208 224)"><path d="M 206 220 L 252 268" stroke="{spec['outfit']}" stroke-width="26" stroke-linecap="round"/><circle cx="256" cy="272" r="14" fill="{spec['skin']}"/></g>
    <path d="M 56 314 Q 60 202 140 202 Q 220 202 224 314 Z" fill="url(#suit_{slug})"/>
    <rect x="110" y="250" width="60" height="30" rx="8" fill="#0F172A" stroke="{spec['accent']}" stroke-width="2.5"/>
    <text x="140" y="271" text-anchor="middle" fill="#FFF" font-family="DejaVu Sans" font-weight="bold" font-size="14">{html.escape(spec.get('badge','DEV'))}</text>
    <g transform="rotate({head_tilt_deg:.1f} 140 165)">
      <ellipse cx="140" cy="96" rx="64" ry="60" fill="{spec['hair']}"/>
      <rect x="122" y="168" width="36" height="34" rx="10" fill="{spec['skin']}"/>
      <circle cx="140" cy="118" r="56" fill="{spec['skin']}"/>
      {beard}{face}{glasses}
    </g>
  </g>
</svg>"""


def render_background_svg(slug: str, width: int, height: int, alert_mode: bool = False) -> str:
    pal = BACKGROUND_PALETTES.get(slug, BACKGROUND_PALETTES["dev-office"])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
  <defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{pal['top']}"/><stop offset="55%" stop-color="{pal['mid']}"/><stop offset="100%" stop-color="{pal['bot']}"/></linearGradient></defs>
  <rect width="{width}" height="{height}" fill="url(#sky)"/>
  <circle cx="{int(width * 0.80)}" cy="{int(height * 0.22)}" r="{int(width * 0.36)}" fill="{"#EF4444" if alert_mode else pal['accent']}" fill-opacity="0.16"/>
  <circle cx="{int(width * 0.18)}" cy="{int(height * 0.72)}" r="{int(width * 0.40)}" fill="{pal['glow']}" fill-opacity="0.14"/>
</svg>"""


def _svg_to_pil(svg_str: str) -> Image.Image:
    import cairosvg
    return Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg_str.encode("utf-8")))).convert("RGBA")


def _load_font(size: int, bold: bool = False, telugu: bool = False) -> ImageFont.FreeTypeFont:
    candidates = []
    if telugu:
        candidates += ["/usr/share/fonts/truetype/noto/NotoSansTelugu-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf"]
    candidates += [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _load_mono_font(size: int) -> ImageFont.FreeTypeFont:
    for path in ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return _load_font(size)


def _contains_telugu(text: str) -> bool:
    return any("\u0c00" <= ch <= "\u0c7f" for ch in (text or ""))


def _split_script_runs(text: str) -> list[tuple[str, bool]]:
    """Split mixed Telugu + English/ASCII text into (chunk, is_telugu) runs so EVERY glyph
    renders with its proper font (fixes □ tofu boxes on English words inside Telugu lines!).
    """
    if not text:
        return []
    runs: list[tuple[str, bool]] = []
    cur = []
    cur_te = ("\u0c00" <= text[0] <= "\u0c7f")
    for ch in text:
        is_te = ("\u0c00" <= ch <= "\u0c7f") or (ch in ("\u200c", "\u200d") and cur_te)
        # Keep spaces grouped cleanly with current run
        if ch == " ":
            cur.append(ch)
            continue
        if is_te != cur_te and cur:
            runs.append(("".join(cur), cur_te))
            cur = [ch]
            cur_te = is_te
        else:
            cur.append(ch)
    if cur:
        runs.append(("".join(cur), cur_te))
    return runs


def measure_mixed_text(draw: ImageDraw.ImageDraw, text: str, font_size: int, bold: bool = True) -> int:
    f_lat = _load_font(font_size, bold=bold, telugu=False)
    f_te = _load_font(font_size, bold=bold, telugu=True)
    total = 0
    for chunk, is_te in _split_script_runs(text):
        fnt = f_te if is_te else f_lat
        total += int(draw.textlength(chunk, font=fnt))
    return total


def draw_mixed_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font_size: int,
    fill,
    bold: bool = True,
    shadow_fill=None,
) -> int:
    """Draw mixed Telugu Unicode + English ASCII text with zero tofu □ glyphs."""
    f_lat = _load_font(font_size, bold=bold, telugu=False)
    f_te = _load_font(font_size, bold=bold, telugu=True)
    x, y = xy
    for chunk, is_te in _split_script_runs(text):
        fnt = f_te if is_te else f_lat
        if shadow_fill is not None:
            draw.text((x + 2, y + 2), chunk, font=fnt, fill=shadow_fill)
        draw.text((x, y), chunk, font=fnt, fill=fill)
        x += int(draw.textlength(chunk, font=fnt))
    return x


def _load_logo(size: int) -> Optional[Image.Image]:
    for fname in ("axisora_logo.jpg", "forge.png"):
        p = BRAND_ASSETS_DIR / fname
        if p.is_file():
            try:
                img = Image.open(p).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
                mask = Image.new("L", (size, size), 0)
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, size, size], radius=size // 5, fill=255)
                out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
                out.paste(img, (0, 0), mask)
                return out
            except Exception:
                pass
    return None


def _blink_amount_at(t_sec: float, offset_sec: float = 0.0, period_sec: float = 3.2) -> float:
    """Smooth human eyelid blink curve (~0.22s duration): close -> hold peak -> open."""
    if t_sec < 0.35:
        return 0.0
    phase = (t_sec + offset_sec) % period_sec
    if phase > 0.24:
        return 0.0
    if phase < 0.08:
        return phase / 0.08
    if phase < 0.13:
        return 1.0
    return max(0.0, (0.24 - phase) / 0.11)


def _ease_out_cubic(u: float) -> float:
    x = max(0.0, min(1.0, u))
    return 1.0 - (1.0 - x) ** 3


def _compute_pose(action: str, t: float, is_speaking: bool, mouth_shape: str = "closed", phase_offset: float = 0.0) -> dict[str, float]:
    act = (action or "idle").lower()
    # Continuous subtle human breathing & gentle sway (never frozen!)
    breath = math.sin((t + phase_offset) * 2.15) * 4.5
    bob = breath
    dx = math.sin((t + phase_offset) * 0.9) * 3.0
    tilt = math.sin((t + phase_offset) * 1.4) * 1.4
    l_arm, r_arm, eye_shift = -6.0, 6.0, 0.0

    # Natural syllable-synced head micro-nod when actively speaking
    if is_speaking:
        if mouth_shape in ("wide", "surprise"):
            bob -= 5.5
            tilt += math.sin(t * 7.2) * 2.2
        elif mouth_shape == "open":
            bob -= 2.8
            tilt += math.sin(t * 5.8) * 1.4

    if act in ("celebrate", "jump"):
        bob = -abs(math.sin(t * 6.8)) * 24.0
        tilt = math.sin(t * 5.2) * 3.2
        l_arm, r_arm = 115.0, -115.0
    elif act in ("shocked", "panic"):
        # Initial recoil impulse that eases smoothly into nervous tremor
        recoil = math.exp(-t * 2.2) * 14.0
        dx = math.sin(t * 22.0) * (3.5 + recoil * 0.35)
        bob = -abs(math.sin(t * 8.0)) * 9.0 - recoil * 0.6
        tilt = math.sin(t * 14.0) * 1.8
    elif act == "angry":
        dx = math.sin(t * 16.0) * 5.5
        bob = math.sin(t * 11.0) * 5.5
        tilt = math.sin(t * 10.0) * 2.6
        l_arm, r_arm = 48.0, -48.0
    elif act in ("walk", "run"):
        entry = _ease_out_cubic(t / (0.65 if act == "run" else 0.95))
        dx = -175.0 * (1.0 - entry) + math.sin(t * 4.5) * 4.0
        step_amp = (1.0 - entry) * 11.0 + 3.0
        bob = -abs(math.sin(t * (9.0 if act == "run" else 6.0))) * step_amp
        tilt = (1.0 - entry) * 3.5 + math.sin(t * 3.0) * 1.2
    elif act == "wave":
        r_arm = -118.0 + math.sin(t * 10.0) * 20.0
    elif act == "point":
        r_arm = -66.0
        tilt = 2.4 + math.sin(t * 2.4) * 0.8
    elif act == "facepalm":
        r_arm = -142.0
        tilt = 5.5 + math.sin(t * 1.8) * 1.0
        bob = 7.0 + breath * 0.6
    elif act == "shake_head":
        dx = math.sin(t * 11.0) * 8.0
        tilt = math.sin(t * 11.0) * 4.2
    elif act == "talk" and is_speaking:
        bob += math.sin(t * 4.8) * 4.0
        tilt += math.sin(t * 3.4) * 1.8
    elif not is_speaking:
        # Attentive subtle listening reaction
        bob = breath * 0.8
        tilt = math.sin((t + phase_offset) * 1.1) * 1.8
    return {"dx": dx, "dy": bob, "tilt": tilt, "l_arm": l_arm, "r_arm": r_arm, "eye_shift": eye_shift}


def _clean_caption_text(text: str) -> str:
    """Strip raw Markdown formatting (backticks, **, __) so captions never show code punctuation."""
    return re.sub(r"[`*_]{1,3}", "", (text or "")).strip()


def _window_caption_chunk(text: str, start_sec: float, end_sec: float, t_sec: float, max_words: int = 5) -> str:
    """Break long sentences into BALANCED 3–5 word caption chunks (NO orphan 1-word tails!)."""
    cleaned = _clean_caption_text(text)
    words = cleaned.split()
    if len(words) <= max_words:
        return cleaned
    n_chunks = max(2, math.ceil(len(words) / max_words))
    base_size, rem = divmod(len(words), n_chunks)
    chunks: list[str] = []
    pos = 0
    for ci in range(n_chunks):
        sz = base_size + (1 if ci < rem else 0)
        chunks.append(" ".join(words[pos : pos + sz]))
        pos += sz
    dur = max(0.3, end_sec - start_sec)
    prog = max(0.0, min(0.999, (t_sec - start_sec) / dur))
    idx = min(len(chunks) - 1, int(prog * len(chunks)))
    return chunks[idx]


def _draw_rich_subtitle(
    draw: ImageDraw.ImageDraw, width: int, height: int, pad: int, portrait: bool,
    speaker_slug: str, text: str, style: str = "comedy", highlight_keywords: Optional[list[str]] = None,
    hide_speaker_badge: bool = False,
) -> None:
    if not text:
        return
    # YouTube Shorts / Instagram Reels TRUE SAFE ZONE:
    # Bottom ~420px is covered by @channel, Subscribe button, title & progress bar!
    sub_box_top = height - (610 if portrait else 190)
    sub_box_bot = height - (425 if portrait else 38)
    spec = CHARACTER_SPECS.get(speaker_slug, CHARACTER_SPECS["senior-dev"])
    accent = spec.get("sub_color", "#FF6B2B")

    draw.rounded_rectangle([pad, sub_box_top, width - pad, sub_box_bot], radius=28, fill=(5, 9, 20, 232), outline=accent, width=4)
    if not hide_speaker_badge:
        sp_name = spec["name"].upper()
        f_sp = _load_font(22 if portrait else 18, bold=True)
        sp_b = draw.textbbox((0, 0), sp_name, font=f_sp)
        draw.rounded_rectangle([pad + 26, sub_box_top - 22, pad + 56 + (sp_b[2] - sp_b[0]), sub_box_top + 16], radius=12, fill=accent)
        draw.text((pad + 41, sub_box_top - 16), sp_name, font=f_sp, fill="#090D16")

    te = _contains_telugu(text)
    font_size = 48 if (portrait and len(text) < 38) else (44 if portrait else 36)
    f_sub = _load_font(font_size, bold=True, telugu=te)
    lines = textwrap.wrap(text, width=22 if portrait else 48)[:2]
    line_h = int(font_size * 1.32)
    sy = sub_box_top + max(24, (sub_box_bot - sub_box_top - len(lines) * line_h) // 2 + 4)
    kw_set = {k.lower().strip() for k in (highlight_keywords or ["error", "production", "down", "ayyo", "friday", "deploy", "configuration", "config", "online", "fix", "small", "change", "alert", "server", "push"])}

    for ln in lines:
        if te:
            lw = measure_mixed_text(draw, ln, font_size, bold=True)
            cx = (width - lw) // 2
            draw_mixed_text(draw, (cx, sy), ln, font_size, fill="#FFFFFF", bold=True, shadow_fill=(0, 0, 0, 220))
        elif style in ("comedy", "word_emphasis", "character_dialogue"):
            lw = draw.textbbox((0, 0), ln, font=f_sub)[2]
            cx = (width - lw) // 2
            words = ln.split(" ")
            for wi, w in enumerate(words):
                cw = re.sub(r"[^a-z0-9]", "", w.lower())
                col = "#FACC15" if cw in kw_set else "#FFFFFF"
                piece = w + (" " if wi < len(words) - 1 else "")
                draw.text((cx + 2, sy + 2), piece, font=f_sub, fill=(0, 0, 0, 220))
                draw.text((cx, sy), piece, font=f_sub, fill=col)
                cx += draw.textbbox((0, 0), piece, font=f_sub)[2]
        else:
            lw = draw.textbbox((0, 0), ln, font=f_sub)[2]
            cx = (width - lw) // 2
            draw.text((cx + 2, sy + 2), ln, font=f_sub, fill=(0, 0, 0, 220))
            draw.text((cx, sy), ln, font=f_sub, fill="#FFFFFF")
        sy += line_h


TRACK_ACCENTS: dict[str, tuple[str, str]] = {
    "docker-visual": ("#0EA5E9", "DOCKER VISUAL"),
    "java-basics": ("#F59E0B", "JAVA BASICS"),
    "spring-boot-basics": ("#10B981", "SPRING BOOT"),
    "mysql-basics": ("#8B5CF6", "MYSQL VISUAL"),
}


def _hex_rgb(hex_col: str) -> tuple[int, int, int]:
    h = (hex_col or "#22D3EE").lstrip("#")
    if len(h) == 6:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 34, 211, 238


def _make_tech_grid_backdrop(width: int, height: int, accent_hex: str = "#22D3EE", bg_slug: str = "digital-tech") -> Image.Image:
    """Create a sleek dark blueprint grid canvas for visual-only diagram/code tracks (zero persons)."""
    pal = BACKGROUND_PALETTES.get(bg_slug, BACKGROUND_PALETTES["digital-tech"])
    top_rgb = _hex_rgb(pal["top"])
    bot_rgb = _hex_rgb(pal["bot"])
    ac_rgb = _hex_rgb(accent_hex)
    base = Image.new("RGBA", (width, height), (*top_rgb, 255))
    d = ImageDraw.Draw(base)
    # Subtle vertical gradient
    for y in range(0, height, 6):
        u = y / float(max(1, height))
        r = int(top_rgb[0] * (1 - u) + bot_rgb[0] * u)
        g = int(top_rgb[1] * (1 - u) + bot_rgb[1] * u)
        b = int(top_rgb[2] * (1 - u) + bot_rgb[2] * u)
        d.rectangle([0, y, width, y + 6], fill=(r, g, b, 255))
    # Soft ambient radial glows
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-width // 3, int(height * 0.08), int(width * 0.72), int(height * 0.58)], fill=(*ac_rgb, 48))
    gd.ellipse([int(width * 0.35), int(height * 0.45), int(width * 1.28), int(height * 0.92)], fill=(255, 107, 43, 30))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=95))
    base = Image.alpha_composite(base, glow)
    # Subtle crisp engineering grid lines
    grid = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    grd = ImageDraw.Draw(grid)
    step = 64
    for x in range(0, width, step):
        grd.line([(x, 0), (x, height)], fill=(148, 163, 184, 18), width=1)
    for y in range(0, height, step):
        grd.line([(0, y), (width, y)], fill=(148, 163, 184, 18), width=1)
    return Image.alpha_composite(base, grid)


def _syntax_color(line: str, accent_hex: str) -> str:
    s = line.strip()
    if s.startswith(("//", "#", "--")):
        return "#64748B"
    if s.startswith("@"):
        return "#4ADE80"
    if any(s.startswith(k) for k in ("ERROR", "FAIL", "EXCEPTION", "- ")):
        return "#FCA5A5"
    if any(s.startswith(k) for k in ("+ ", "OK", "PASS", "200")):
        return "#86EFAC"
    if any(k in s for k in ("public ", "class ", "void ", "static ", "new ", "return ", "FROM ", "COPY ", "RUN ", "CMD ", "WORKDIR ", "SELECT ", "WHERE ", "JOIN ", "CREATE ", "INDEX ", "BEGIN", "COMMIT", "FOR UPDATE", "INSERT ", "UPDATE ", "DELETE ")):
        return "#FCD34D"
    if '"' in s or "'" in s:
        return "#7DD3FC"
    return "#F8FAFC"


def _code_tab_title(code_snippet: str, visual_type: str, track_label: str) -> str:
    low = (code_snippet or "").lower()
    if "class " in low or "system.out" in low or "public static" in low:
        return "Main.java"
    if "@restcontroller" in low or "@springboot" in low or "@getmapping" in low or "@service" in low:
        return "AppController.java"
    if "from " in low and ("copy " in low or "run " in low or "cmd " in low or "workdir " in low):
        return "Dockerfile"
    if "services:" in low and "image:" in low:
        return "docker-compose.yml"
    if any(k in low for k in ("select ", "create table", "inner join", "left join", "group by", "for update", "explain ")):
        return "query.sql"
    if "docker " in low or "git " in low:
        return "Terminal (bash)"
    if visual_type == "diagram" or "->" in low or "→" in low:
        return f"{track_label} FLOW"
    return f"{track_label} EDITOR"


def _draw_full_center_visual_panel(
    img: Image.Image, width: int, height: int, pad: int, portrait: bool,
    code_snippet: str, visual_type: str, heading: str, prog: float,
    accent_hex: str, track_label: str, banner_bottom: int, is_cover: bool = False,
) -> None:
    """Render a large, full-center animated architecture diagram, before/after comparison,
    or syntax-highlighted code editor card with progressive narration highlight (NO persons!).
    """
    draw = ImageDraw.Draw(img)
    ac_rgb = _hex_rgb(accent_hex)
    top_y = max(258, banner_bottom + 34) if portrait else max(158, banner_bottom + 24)
    if is_cover:
        bot_y = height - (180 if portrait else 64)
    else:
        bot_y = (height - 650) if portrait else (height - 220)
    avail_h = max(260, bot_y - top_y)
    panel_w = width - pad * 2

    raw_lines = [ln.rstrip() for ln in (code_snippet or "").splitlines() if ln.strip()]
    if not raw_lines:
        raw_lines = [ln.strip() for ln in [heading or track_label, "Step 1 -> Core Idea", "Step 2 -> Clean Result"] if ln.strip()]

    # Separate flow line(s) containing -> or →, comparison lines (- / +), and code lines
    arrow_nodes: list[str] = []
    extra_notes: list[str] = []
    for ln in raw_lines:
        clean_ln = ln.replace("→", "->")
        if "->" in clean_ln and not clean_ln.strip().startswith(("//", "#", "return ", "->", "public ", "System.", "+ ", "- ")):
            parts = [p.strip() for p in clean_ln.split("->") if p.strip()]
            if len(parts) >= 2 and len(arrow_nodes) == 0:
                arrow_nodes = parts[:5]
                continue
        extra_notes.append(ln)

    bad_lines = [ln.lstrip("- ").strip() for ln in raw_lines if ln.strip().startswith("- ")]
    good_lines = [ln.lstrip("+ ").strip() for ln in raw_lines if ln.strip().startswith("+ ")]

    # MODE A: Stacked Animated Architecture Flow Diagram (boxes + pulsing arrows!)
    if (visual_type == "diagram" or len(arrow_nodes) >= 2) and len(arrow_nodes) >= 2:
        n_steps = len(arrow_nodes)
        has_notes = len(extra_notes) > 0
        # Horizontal left-to-right flow on landscape 16:9 (super crisp for YouTube thumbnails!)
        if not portrait and n_steps <= 4:
            arrow_gap = 46
            box_h = min(210, max(145, int(avail_h * (0.62 if has_notes else 0.72))))
            box_w = (panel_w - arrow_gap * (n_steps - 1)) // n_steps
            start_y = top_y + max(12, (avail_h - box_h - (84 if has_notes else 0)) // 2)
            active_idx = min(n_steps - 1, int(max(0.0, min(0.999, prog)) * n_steps))
            f_num = _load_font(24, bold=True)
            f_node = _load_font(30, bold=True)
            for si, label in enumerate(arrow_nodes):
                bx = pad + si * (box_w + arrow_gap)
                is_active = si == active_idx
                is_done = si < active_idx
                border_c = accent_hex if is_active else ("#10B981" if is_done else "#334155")
                fill_c = (15, 29, 52, 248) if is_active else (10, 18, 34, 232)
                if is_active:
                    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                    ImageDraw.Draw(glow).rounded_rectangle([bx - 8, start_y - 8, bx + box_w + 8, start_y + box_h + 8], radius=28, fill=(*ac_rgb, 75))
                    glow = glow.filter(ImageFilter.GaussianBlur(radius=14))
                    img.alpha_composite(glow)
                    draw = ImageDraw.Draw(img)
                draw.rounded_rectangle([bx, start_y, bx + box_w, start_y + box_h], radius=22, fill=fill_c, outline=border_c, width=5 if is_active else 3)
                pill_col = accent_hex if is_active else ("#10B981" if is_done else "#1E293B")
                draw.rounded_rectangle([bx + 20, start_y + 20, bx + 78, start_y + 62], radius=12, fill=pill_col)
                ntxt = f"0{si + 1}"
                nb = draw.textbbox((0, 0), ntxt, font=f_num)
                draw.text((bx + 49 - (nb[2] - nb[0]) // 2, start_y + 26), ntxt, font=f_num, fill="#090D16" if (is_active or is_done) else "#CBD5E1")
                wrapped = textwrap.wrap(label, width=13)[:2]
                ty = start_y + 82
                for wl in wrapped:
                    draw.text((bx + 20, ty), wl, font=f_node, fill="#FFFFFF" if is_active else "#E2E8F0")
                    ty += 38
                if si < n_steps - 1:
                    ax1 = bx + box_w + 4
                    ax2 = bx + box_w + arrow_gap - 4
                    aym = start_y + box_h // 2
                    a_col = accent_hex if si <= active_idx else "#475569"
                    draw.line([(ax1, aym), (ax2 - 10, aym)], fill=a_col, width=5)
                    draw.polygon([(ax2 - 12, aym - 12), (ax2 - 12, aym + 12), (ax2, aym)], fill=a_col)
                    if si == active_idx:
                        draw.ellipse([((ax1 + ax2) // 2) - 8, aym - 8, ((ax1 + ax2) // 2) + 8, aym + 8], fill="#FEF08A")
            return

        flow_h = int(avail_h * (0.68 if has_notes else 0.90))
        arrow_gap = 56 if portrait else 36
        box_h = max(84, min(160 if is_cover else 146, (flow_h - arrow_gap * (n_steps - 1)) // n_steps))
        total_flow_h = n_steps * box_h + (n_steps - 1) * arrow_gap
        start_y = top_y + max(8, (flow_h - total_flow_h) // 2)
        active_idx = min(n_steps - 1, int(max(0.0, min(0.999, prog)) * n_steps))

        box_left = pad + (36 if portrait else int(width * 0.14))
        box_right = width - pad - (36 if portrait else int(width * 0.14))
        f_num = _load_font(26 if portrait else 22, bold=True)
        f_node = _load_font(40 if portrait else 32, bold=True)
        cx_mid = (box_left + box_right) // 2

        for si, label in enumerate(arrow_nodes):
            by = start_y + si * (box_h + arrow_gap)
            is_active = si == active_idx
            is_done = si < active_idx
            border_c = accent_hex if is_active else ("#10B981" if is_done else "#334155")
            fill_c = (15, 29, 52, 248) if is_active else (10, 18, 34, 232)
            bw = 5 if is_active else 3
            if is_active:
                glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                ImageDraw.Draw(glow).rounded_rectangle(
                    [box_left - 8, by - 8, box_right + 8, by + box_h + 8],
                    radius=30, fill=(*ac_rgb, 65),
                )
                glow = glow.filter(ImageFilter.GaussianBlur(radius=14))
                img.alpha_composite(glow)
                draw = ImageDraw.Draw(img)

            draw.rounded_rectangle([box_left, by, box_right, by + box_h], radius=24, fill=fill_c, outline=border_c, width=bw)
            # Left glowing step badge pill
            pill_col = accent_hex if is_active else ("#10B981" if is_done else "#1E293B")
            draw.rounded_rectangle([box_left + 20, by + (box_h - 54) // 2, box_left + 84, by + (box_h + 54) // 2], radius=14, fill=pill_col)
            num_txt = f"0{si + 1}"
            nb = draw.textbbox((0, 0), num_txt, font=f_num)
            draw.text((box_left + 52 - (nb[2] - nb[0]) // 2, by + (box_h - (nb[3] - nb[1])) // 2 - 4), num_txt, font=f_num, fill="#090D16" if (is_active or is_done) else "#CBD5E1")

            short_lbl = label[:28] if portrait else label[:38]
            draw.text((box_left + 108, by + (box_h - 44) // 2 - 2), short_lbl, font=f_node, fill="#FFFFFF" if is_active else "#E2E8F0")

            # Animated downward arrow connecting to next box
            if si < n_steps - 1:
                ay1 = by + box_h + 4
                ay2 = by + box_h + arrow_gap - 6
                a_col = accent_hex if si <= active_idx else "#475569"
                draw.line([(cx_mid, ay1), (cx_mid, ay2 - 10)], fill=a_col, width=5)
                draw.polygon([(cx_mid - 13, ay2 - 14), (cx_mid + 13, ay2 - 14), (cx_mid, ay2)], fill=a_col)
                # Moving signal pulse traveling along active arrow
                if si == active_idx:
                    pulse_p = (prog * n_steps) % 1.0
                    py_dot = int(ay1 + pulse_p * (ay2 - ay1 - 10))
                    draw.ellipse([cx_mid - 8, py_dot - 8, cx_mid + 8, py_dot + 8], fill="#FEF08A")

        # Bottom summary / comparison callouts
        if has_notes:
            ny = start_y + total_flow_h + 34
            f_note = _load_mono_font(28 if portrait else 23)
            for nt in extra_notes[:3]:
                if ny + 62 > bot_y:
                    break
                is_bad = nt.strip().startswith("- ") or "ERROR" in nt.upper() or "SLOW" in nt.upper()
                is_good = nt.strip().startswith("+ ") or "FAST" in nt.upper() or "OK" in nt.upper()
                nf = (45, 14, 18, 238) if is_bad else ((10, 38, 28, 238) if is_good else (13, 22, 42, 238))
                no = "#EF4444" if is_bad else ("#10B981" if is_good else accent_hex)
                nt_clean = textwrap.shorten(nt, width=36 if portrait else 52, placeholder="...")
                draw.rounded_rectangle([box_left, ny, box_right, ny + 58], radius=16, fill=nf, outline=no, width=3)
                draw.text((box_left + 24, ny + 13), nt_clean, font=f_note, fill="#FCA5A5" if is_bad else ("#86EFAC" if is_good else "#E2E8F0"))
                ny += 70
        return

    # MODE B: Before vs After Comparison Cards (Red WRONG vs Green BEST PRACTICE)
    if bad_lines and good_lines:
        card_gap = 36
        card_h = max(180, min(330, (avail_h - card_gap) // 2))
        y1 = top_y + max(10, (avail_h - (card_h * 2 + card_gap)) // 2)
        y2 = y1 + card_h + card_gap
        f_hdr = _load_font(26 if portrait else 22, bold=True)
        f_txt = _load_mono_font(30 if portrait else 25)
        for cy, title_c, bg_c, bd_c, lines_c, txt_c, active_phase in (
            (y1, "BEFORE / COMMON MISTAKE", (36, 10, 14, 245), "#EF4444", bad_lines, "#FCA5A5", prog < 0.5),
            (y2, "AFTER / BEST PRACTICE", (8, 36, 26, 245), "#10B981", good_lines, "#86EFAC", prog >= 0.5),
        ):
            draw.rounded_rectangle([pad, cy, pad + panel_w, cy + card_h], radius=26, fill=bg_c, outline=bd_c, width=6 if active_phase else 3)
            hdr_b = draw.textbbox((0, 0), title_c, font=f_hdr)
            pill_w = (hdr_b[2] - hdr_b[0]) + 44
            draw.rounded_rectangle([pad + 24, cy + 20, pad + 24 + pill_w, cy + 66], radius=12, fill=bd_c)
            draw.text((pad + 46, cy + 28), title_c, font=f_hdr, fill="#FFFFFF")
            ly = cy + 92
            for ln in lines_c[:4]:
                for wl in textwrap.wrap(ln, width=36 if portrait else 52)[:2]:
                    if ly > cy + card_h - 46:
                        break
                    draw.text((pad + 34, ly), wl, font=f_txt, fill=txt_c)
                    ly += 44
        return

    # MODE C: Full-Center Syntax-Highlighted Code Editor (large 30-34px mono + line numbers + spotlight sweep!)
    tab_label = _code_tab_title(code_snippet, visual_type, track_label)
    f_size = 31 if portrait else 26
    line_h = 54 if portrait else 44
    wrap_w = 34 if portrait else 50
    wrapped_rows: list[tuple[str, str, int]] = []
    for li, ln in enumerate(raw_lines[:11], start=1):
        col = _syntax_color(ln, accent_hex)
        for sub_i, wl in enumerate(textwrap.wrap(ln, width=wrap_w)[:2]):
            wrapped_rows.append((wl, col, li if sub_i == 0 else 0))

    needed_h = 112 + len(wrapped_rows) * line_h + 44
    card_h = max(380, min(avail_h, needed_h))
    card_top = top_y + max(0, (avail_h - card_h) // 2)
    draw.rounded_rectangle([pad, card_top, pad + panel_w, card_top + card_h], radius=28, fill=(8, 13, 24, 248), outline=accent_hex, width=4)
    # macOS traffic lights + tab label
    for i, dc in enumerate(("#EF4444", "#F59E0B", "#22C55E")):
        draw.ellipse([pad + 28 + i * 30, card_top + 26, pad + 48 + i * 30, card_top + 46], fill=dc)
    draw.text((pad + 132, card_top + 21), tab_label, font=_load_mono_font(25), fill="#E2E8F0")
    draw.line([pad, card_top + 74, pad + panel_w, card_top + 74], fill=(148, 163, 184, 70), width=2)

    active_row = min(max(0, len(wrapped_rows) - 1), int(max(0.0, min(0.999, prog)) * max(1, len(wrapped_rows))))
    # Alpha-composite row highlight bands onto a separate RGBA layer so text stays 100% razor-sharp!
    hl_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl_layer)
    ry_hl = card_top + 102
    for ri, (wl, col, lnum) in enumerate(wrapped_rows):
        if ry_hl > card_top + card_h - 52:
            break
        is_bad = wl.strip().startswith("- ") or "ERROR" in wl.upper()
        is_good = wl.strip().startswith("+ ") or "OUTPUT:" in wl.upper() or "200 OK" in wl.upper()
        if ri == active_row:
            hd.rounded_rectangle([pad + 14, ry_hl - 8, pad + panel_w - 14, ry_hl + line_h - 10], radius=12, fill=(*ac_rgb, 56), outline=(*ac_rgb, 185), width=2)
        elif is_bad:
            hd.rounded_rectangle([pad + 14, ry_hl - 6, pad + panel_w - 14, ry_hl + line_h - 12], radius=10, fill=(220, 38, 38, 65))
        elif is_good:
            hd.rounded_rectangle([pad + 14, ry_hl - 6, pad + panel_w - 14, ry_hl + line_h - 12], radius=10, fill=(16, 185, 129, 55))
        ry_hl += line_h
    img.alpha_composite(hl_layer)
    draw = ImageDraw.Draw(img)

    f_code = _load_mono_font(f_size)
    f_ln = _load_mono_font(23)
    ry = card_top + 102
    for ri, (wl, col, lnum) in enumerate(wrapped_rows):
        if ry > card_top + card_h - 52:
            break
        if lnum:
            draw.text((pad + 28, ry + 4), f"{lnum:02d}", font=f_ln, fill="#64748B")
        draw.text((pad + 82, ry), wl, font=f_code, fill="#FFFFFF" if ri == active_row else col)
        ry += line_h


def _draw_cinematic_chrome(
    img: Image.Image, width: int, height: int, heading: str, visual_type: str,
    code_snippet: str, on_screen_text: str, is_end_screen: bool, scene_index: int, total_scenes: int,
    show_character: bool = True, track_badge: str = "", track_accent: str = "#FF6B2B",
) -> int:
    portrait = height >= width
    pad = 44 if portrait else 54
    draw = ImageDraw.Draw(img)

    # Minimal subtle corner brand pill (NO heavy distracting top bar!)
    logo = _load_logo(48 if portrait else 40)
    if logo and not is_end_screen:
        draw.rounded_rectangle([pad, 40, pad + 60, 100] if portrait else [pad, 32, pad + 52, 84], radius=14, fill=(8, 12, 24, 185), outline=(255, 107, 43, 180), width=2)
        img.alpha_composite(logo, (pad + 6, 46 if portrait else 38))

    # Optional track badge pill next to logo for visual-only educational series
    if track_badge and not is_end_screen:
        f_tb = _load_font(22 if portrait else 18, bold=True)
        tbb = draw.textbbox((0, 0), track_badge.upper(), font=f_tb)
        bx0 = pad + 76
        by0 = 46 if portrait else 38
        draw.rounded_rectangle([bx0, by0, bx0 + (tbb[2] - tbb[0]) + 32, by0 + 46], radius=23, fill=(8, 12, 24, 210), outline=track_accent, width=3)
        draw.text((bx0 + 16, by0 + 9), track_badge.upper(), font=f_tb, fill=track_accent)

    # Punchy floating headline sticker (tracks banner_bottom so code card NEVER overlaps headline!)
    banner_bottom = 110 if portrait else 88
    if on_screen_text and not is_end_screen:
        is_alert = any(k in on_screen_text.upper() for k in ("ALERT", "DOWN", "FAIL", "ERROR", "DISASTER"))
        is_ok = any(k in on_screen_text.upper() for k in ("ONLINE", "FIXED", "BACK", "SAFE", "RESOLVED", "SUCCESS"))
        fill_c = (220, 38, 38, 242) if is_alert else ((16, 185, 129, 236) if is_ok else (12, 18, 34, 236))
        outline_c = "#FEF08A" if is_alert else (track_accent if not show_character else "#FFFFFF")
        f_ot = _load_font(42 if portrait else 36, bold=True)
        wrapped = textwrap.wrap(on_screen_text.upper(), width=24 if portrait else 34)[:2]
        hy = 122 if portrait else 92
        line_step = 50 if portrait else 44
        max_w = max(draw.textbbox((0, 0), ln, font=f_ot)[2] for ln in wrapped)
        box_h = len(wrapped) * line_step + 24
        ox = (width - (max_w + 52)) // 2 if portrait else pad
        draw.rounded_rectangle([ox, hy, ox + max_w + 52, hy + box_h], radius=18, fill=fill_c, outline=outline_c, width=3)
        ty = hy + 12
        for ln in wrapped:
            lw = draw.textbbox((0, 0), ln, font=f_ot)[2]
            draw.text((ox + (max_w + 52 - lw) // 2, ty), ln, font=f_ot, fill="#FFFFFF")
            ty += line_step
        banner_bottom = hy + box_h

    # Large mobile-readable Code / Terminal Card (ONLY in character mode; visual-only mode uses _draw_full_center_visual_panel!)
    if show_character and visual_type in ("code", "terminal", "diagram") and code_snippet and not is_end_screen:
        card_top = max(220, banner_bottom + 26) if portrait else max(150, banner_bottom + 20)
        card_w = width - pad * 2 if portrait else int(width * 0.58)
        wrap_w = 42 if portrait else 44
        line_h = 46 if portrait else 40

        rendered_rows: list[tuple[str, bool, bool]] = []
        for raw_ln in code_snippet.splitlines()[:9]:
            is_bad = any(k in raw_ln for k in ("ERROR", "FAIL", "MISSING", "<<<", ">>>", "- ", "???"))
            is_good = any(k in raw_ln for k in ("+ ", "FIXED", "ONLINE", "200 OK", "git pull", "git commit", "git push", "git branch", "git reflog", "git rm"))
            for wl in textwrap.wrap(raw_ln, width=wrap_w)[:2]:
                rendered_rows.append((wl, is_bad, is_good))
        card_h = max(260, min(560, 108 + len(rendered_rows) * line_h + 26))

        code_low = (code_snippet or "").lower()
        is_conflict_or_err = any(k in code_low for k in ("error [", "fatal", "exception", "prod-500", "<<<<<<<"))
        is_fix_cmd = any(k in code_low for k in ("git pull", "git commit", "git push", "git branch", "git show", "git reflog", "git reset", "200 ok", "online"))
        border = "#EF4444" if (is_conflict_or_err and not is_fix_cmd) else ("#10B981" if is_fix_cmd else "#22D3EE")
        bg_col = (20, 8, 12, 246) if (is_conflict_or_err and not is_fix_cmd) else (9, 15, 28, 246)
        draw.rounded_rectangle([pad, card_top, pad + card_w, card_top + card_h], radius=26, fill=bg_col, outline=border, width=4)
        for i, dc in enumerate(("#EF4444", "#F59E0B", "#22C55E")):
            draw.ellipse([pad + 26 + i * 28, card_top + 22, pad + 44 + i * 28, card_top + 40], fill=dc)
        if "<<<<<<<" in code_low or ">>>>>>>" in code_low:
            label = "GIT CONFLICT DIFF"
        elif is_fix_cmd:
            label = "GIT TERMINAL — SAFE FIX"
        elif "error [" in code_low or "exception" in code_low or "fatal" in code_low:
            label = "SERVER ERROR LOG"
        elif "git " in code_low:
            label = "Terminal (bash)"
        elif code_snippet.strip().startswith("1."):
            label = "Engineering Checklist"
        elif visual_type == "diagram":
            label = "Architecture Flow"
        else:
            label = "CODE EDITOR"
        draw.text((pad + 122, card_top + 17), label, font=_load_mono_font(24), fill="#CBD5E1")
        draw.line([pad, card_top + 62, pad + card_w, card_top + 62], fill=(148, 163, 184, 75), width=2)

        f_code = _load_mono_font(28 if portrait else 25)
        cy = card_top + 84
        for wl, is_bad, is_good in rendered_rows:
            if cy > card_top + card_h - 42:
                break
            if is_bad:
                draw.rectangle([pad + 14, cy - 4, pad + card_w - 14, cy + 36], fill=(220, 38, 38, 72))
            elif is_good:
                draw.rectangle([pad + 14, cy - 4, pad + card_w - 14, cy + 36], fill=(16, 185, 129, 68))
            col = "#FCA5A5" if is_bad else ("#86EFAC" if is_good else ("#7DD3FC" if wl.strip().startswith(("#", "//", "==")) else "#F8FAFC"))
            draw.text((pad + 26, cy), wl, font=f_code, fill=col)
            cy += line_h

    # Crisp Short Closing Brand Screen
    if is_end_screen:
        big_logo = _load_logo(230 if portrait else 175)
        if big_logo:
            img.alpha_composite(big_logo, ((width - big_logo.width) // 2, 500 if portrait else 240))
        f_end = _load_font(66 if portrait else 54, bold=True)
        txt = "AXISORA FORGE"
        tb = draw.textbbox((0, 0), txt, font=f_end)
        draw.text(((width - (tb[2] - tb[0])) // 2, 765 if portrait else 440), txt, font=f_end, fill="#FFFFFF")
        f_tl = _load_font(40 if portrait else 32, bold=True)
        tl = "Learn. Build. Laugh. Grow."
        tlb = draw.textbbox((0, 0), tl, font=f_tl)
        draw.text(((width - (tlb[2] - tlb[0])) // 2, 850 if portrait else 515), tl, font=f_tl, fill="#FF9248")
        f_cta = _load_font(30 if portrait else 24, bold=True)
        cta_txt = "FOLLOW @AXISORAFORGE"
        cb = draw.textbbox((0, 0), cta_txt, font=f_cta)
        cw = (cb[2] - cb[0]) + 64
        cy_cta = 935 if portrait else 575
        draw.rounded_rectangle([(width - cw) // 2, cy_cta, (width + cw) // 2, cy_cta + 62], radius=31, fill="#FF6B2B")
        draw.text(((width - (cb[2] - cb[0])) // 2, cy_cta + 13), cta_txt, font=f_cta, fill="#FFFFFF")

    # Place subtle brand handle top-right so bottom stays 100% clear for YouTube Shorts/Reels UI!
    f_wm = _load_font(22 if portrait else 18, bold=True)
    if is_end_screen:
        end_wm = "axisoraforge.in  •  @axisoraforge"
        ewb = draw.textbbox((0, 0), end_wm, font=f_wm)
        draw.text(((width - (ewb[2] - ewb[0])) // 2, height - (320 if portrait else 42)), end_wm, font=f_wm, fill="#CBD5E1")
    else:
        wm = "@axisoraforge"
        wb = draw.textbbox((0, 0), wm, font=f_wm)
        draw.rounded_rectangle([width - pad - (wb[2] - wb[0]) - 28, 44, width - pad, 86], radius=21, fill=(8, 12, 24, 175))
        draw.text((width - pad - (wb[2] - wb[0]) - 14, 52), wm, font=f_wm, fill="#E2E8F0")
    return banner_bottom


def _apply_rewind_fx(frame: Image.Image, frame_i: int, width: int, height: int) -> Image.Image:
    """Apply subtle VHS rewind scanline overlay positioned above the character face."""
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for y in range((frame_i * 7) % 24, height, 24):
        od.line([(0, y), (width, y)], fill=(255, 255, 255, 22), width=2)
    frame = Image.alpha_composite(frame, overlay)
    d = ImageDraw.Draw(frame)
    f_rw = _load_font(44 if height > width else 36, bold=True)
    tag = "<<  REWIND 5:58 PM"
    tb = d.textbbox((0, 0), tag, font=f_rw)
    tw = tb[2] - tb[0] + 52
    bx = (width - tw) // 2
    by = 235 if height > width else 190
    d.rounded_rectangle([bx, by, bx + tw, by + 74], radius=18, fill=(8, 12, 24, 232), outline="#22D3EE", width=4)
    d.text((bx + 26, by + 13), tag, font=f_rw, fill="#22D3EE")
    return frame


def render_animated_scene_frames(
    out_dir: Path, width: int, height: int, duration_sec: float, background_slug: str,
    character_slug: str, heading: str, subtitle_text: str, line_timings: list[dict[str, Any]],
    lip_sync_data: list[dict[str, Any]], visual_type: str = "character", expression: str = "neutral",
    character_action: str = "talk", secondary_character_slug: str = "",
    secondary_character_action: str = "idle", shot_type: str = "medium", code_snippet: str = "",
    on_screen_text: str = "", highlight_keywords: Optional[list[str]] = None,
    subtitle_style: str = "comedy", series_badge: str = "AXISORA FORGE",
    brand_tagline: str = "Learn. Build. Laugh. Grow.", scene_index: int = 1,
    total_scenes: int = 9, is_end_screen: bool = False, is_rewind_flashback: bool = False,
    anim_fps: int = 15, scene_photo_path: Optional[Path] = None,
    visual_mode: str = "sitcom_cast", show_character: bool = True, series_slug: str = "",
) -> tuple[list[Path], Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    portrait = height >= width
    pad = 44 if portrait else 54
    no_person_mode = (not show_character) or (visual_mode in ("diagram_only", "code_focus"))
    track_accent, track_badge = TRACK_ACCENTS.get((series_slug or "").lower(), ("#22D3EE", series_badge if no_person_mode else ""))
    alert_mode = (not no_person_mode) and any(k in f"{on_screen_text} {code_snippet}".upper() for k in ("ALERT", "ERROR", "FAIL", "DOWN", "BOOM"))
    green_mode = any(k in f"{on_screen_text} {heading}".upper() for k in ("ONLINE", "FIXED", "BACK", "RESOLUTION"))
    scene_mood = "recovery" if green_mode else ("alert" if alert_mode else "office")

    # Oversize background slightly (+7%) for smooth 2.5D depth parallax opposite to character sway!
    px_margin_w = int(width * 0.035)
    px_margin_h = int(height * 0.025)
    if no_person_mode and not is_end_screen:
        bg_full = _make_tech_grid_backdrop(width + px_margin_w * 2, height + px_margin_h * 2, accent_hex=track_accent, bg_slug=background_slug)
    else:
        effective_bg = background_slug
        if visual_type in ("code", "terminal", "diagram") and (green_mode or not alert_mode):
            effective_bg = "dev_workstation_focus" if (SETS_DIR / "dev_workstation_focus.jpg").exists() else "dev-office"
        elif green_mode and background_slug in ("server-room", "prod-monitoring"):
            effective_bg = "dev-office"
        bg_full = load_cinematic_background(effective_bg, width + px_margin_w * 2, height + px_margin_h * 2, alert_mode=alert_mode, green_mode=green_mode)
        if bg_full is None:
            bg_full = _svg_to_pil(render_background_svg(background_slug, width + px_margin_w * 2, height + px_margin_h * 2, alert_mode=alert_mode))

    # Auto-populate a punchy hook banner on Scene 1 (and headings in visual-only mode!) so the top frame never sits empty!
    effective_on_screen = on_screen_text.strip()
    if not effective_on_screen and not is_end_screen and (scene_index == 1 or no_person_mode) and heading:
        effective_on_screen = heading.strip().upper()[:28]

    # Pre-render static LOCKED chrome overlay once (logo, headline sticker, code panel, end card)
    # Chrome is composited AFTER scene/camera motion so subtitles & watermark NEVER crop or bounce!
    chrome_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    banner_bottom = _draw_cinematic_chrome(
        img=chrome_layer, width=width, height=height, heading=heading, visual_type=visual_type,
        code_snippet=code_snippet, on_screen_text=effective_on_screen, is_end_screen=is_end_screen,
        scene_index=scene_index, total_scenes=total_scenes,
        show_character=(not no_person_mode), track_badge=track_badge if no_person_mode else "", track_accent=track_accent,
    )

    n_frames = max(8, int(round(duration_sec * anim_fps)))
    frames: list[Path] = []
    has_card = visual_type in ("code", "terminal", "diagram") and bool(code_snippet)
    shot_scale = {"wide_establishing": 0.9, "medium": 1.0, "closeup_reaction": 1.06, "dramatic_zoom": 1.04, "two_char": 0.86, "code_closeup": 0.72}.get(shot_type, 1.0)
    base_char_sz = int((860 if portrait else 700) * shot_scale * (0.72 if has_card else 1.0))

    # When a fresh photorealistic AI scene photograph is provided (via Gemini Image API),
    # use true Ken Burns camera motion on the full-bleed photo instead of pasting a static cutout!
    photoreal_base: Optional[Image.Image] = None
    if (not no_person_mode) and scene_photo_path and Path(scene_photo_path).exists() and not is_end_screen and visual_type == "character":
        try:
            raw_im = Image.open(scene_photo_path).convert("RGB")
            iw, ih = raw_im.size
            tr = width / height
            if iw / ih > tr:
                nw = int(ih * tr)
                raw_im = raw_im.crop(((iw - nw) // 2, 0, (iw + nw) // 2, ih))
            else:
                nh = int(iw / tr)
                raw_im = raw_im.crop((0, (ih - nh) // 2, iw, (ih + nh) // 2))
            photoreal_base = raw_im.resize((int(width * 1.18), int(height * 1.18)), Image.LANCZOS)
        except Exception as exc:
            logger.warning("Failed to load photoreal scene image %s: %s", scene_photo_path, exc)
            photoreal_base = None

    poster_path = out_dir / "poster.png"
    for i in range(n_frames):
        t_sec = i / float(anim_fps)
        # 2.5D parallax background drift + subtle mid-scene camera push-in (keeps chrome 100% locked!)
        prog = t_sec / max(0.5, duration_sec)
        if photoreal_base is not None:
            pw, ph = photoreal_base.size
            zoom = 1.0 + 0.10 * prog
            cw = int(pw / zoom)
            ch = int(cw * height / width)
            cx = max(0, min(pw - cw, (pw - cw) // 2))
            cy = max(0, min(ph - ch, int((ph - ch) * 0.36)))
            frame = photoreal_base.crop((cx, cy, cx + cw, cy + ch)).resize((width, height), Image.BILINEAR).convert("RGBA")
            scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            sd = ImageDraw.Draw(scrim)
            for y_s in range(int(height * 0.62), height):
                al = int(215 * ((y_s - height * 0.62) / (height * 0.38)) ** 1.2)
                sd.line([(0, y_s), (width, y_s)], fill=(6, 10, 18, al))
            frame = Image.alpha_composite(frame, scrim)
            frame.alpha_composite(chrome_layer)
        else:
            bg_off_x = int(px_margin_w + math.sin(prog * math.pi * 1.1) * (px_margin_w * 0.65))
            bg_off_y = int(px_margin_h + math.cos(prog * math.pi * 0.9) * (px_margin_h * 0.45))
            frame = bg_full.crop((bg_off_x, bg_off_y, bg_off_x + width, bg_off_y + height)).copy()
            frame.alpha_composite(chrome_layer)

        # Auto subtle reaction push-in on second half of long shots (>3.4s) so poses never look frozen
        mid_cut_zoom = 1.08 if (duration_sec > 3.4 and t_sec >= duration_sec * 0.52 and not has_card and not secondary_character_slug) else 1.0
        dyn_char_sz = int(base_char_sz * mid_cut_zoom * (1.0 + prog * 0.03))

        active_line = next((ln for ln in line_timings if ln.get("start", 0) <= t_sec <= ln.get("end", duration_sec)), line_timings[-1] if line_timings else None)
        speaker = (active_line or {}).get("speaker_id", character_slug)
        raw_sub_txt = (active_line or {}).get("text", subtitle_text)
        sub_txt = _window_caption_chunk(
            raw_sub_txt,
            float((active_line or {}).get("start", 0.0)),
            float((active_line or {}).get("end", duration_sec)),
            t_sec,
            max_words=5 if portrait else 9,
        )
        active_expr = (active_line or {}).get("expression") or expression
        active_action = (active_line or {}).get("action") or character_action
        siren_flash = (0.45 + 0.55 * math.sin(t_sec * 13.0)) if (alert_mode and not green_mode) else 0.0

        if no_person_mode and not is_end_screen:
            _draw_full_center_visual_panel(
                img=frame, width=width, height=height, pad=pad, portrait=portrait,
                code_snippet=code_snippet, visual_type=visual_type, heading=heading,
                prog=prog, accent_hex=track_accent, track_label=track_badge or "TECH",
                banner_bottom=banner_bottom,
            )
        elif not is_end_screen and photoreal_base is None:
            primary_speaking = (speaker == character_slug)
            sec_speaking = bool(secondary_character_slug and speaker == secondary_character_slug)
            m_main = mouth_shape_at(lip_sync_data, t_sec, character_slug, default="closed") if primary_speaking else "closed"
            p_main = _compute_pose(active_action if primary_speaking else character_action, t_sec, primary_speaking, mouth_shape=m_main, phase_offset=scene_index * 0.7)
            blk_main = _blink_amount_at(t_sec, offset_sec=scene_index * 1.1, period_sec=3.2)
            glow_main = "red_alert" if (character_slug == "production-server" and alert_mode and not green_mode) else (
                "green_ok" if (character_slug == "production-server" and green_mode) else "normal"
            )
            flash_main = siren_flash if character_slug == "production-server" else 0.0

            if secondary_character_slug:
                two_sz = int(min(base_char_sz, 740 if portrait else 620))
                im_main = load_character_visual(
                    character_slug, expression=(active_expr if primary_speaking else expression),
                    size=two_sz, mouth_shape=m_main, blink_amount=blk_main, flash_amt=flash_main,
                    scene_mood=scene_mood, head_tilt_deg=p_main["tilt"], left_arm_deg=p_main["l_arm"],
                    right_arm_deg=p_main["r_arm"], status_glow=glow_main, speaking=primary_speaking,
                )
                m_sec = mouth_shape_at(lip_sync_data, t_sec, secondary_character_slug, default="closed") if sec_speaking else "closed"
                line_emo = ((active_line or {}).get("emotion") or "").lower()
                if sec_speaking and active_expr:
                    expr_sec = active_expr
                elif line_emo in ("panicked", "desperate", "shocked", "fear", "alarm"):
                    expr_sec = "shocked"
                elif line_emo in ("confused", "nervous", "guilty", "warning"):
                    expr_sec = "guilty"
                elif line_emo in ("thinking", "sarcastic", "instructive", "teaching", "explaining", "calm"):
                    expr_sec = "thinking"
                elif green_mode or line_emo in ("happy", "proud", "excited", "celebrate"):
                    expr_sec = "happy"
                else:
                    expr_sec = "guilty" if (alert_mode or "reset" in f"{heading} {on_screen_text}".lower()) else "thinking"
                act_sec = active_action if sec_speaking else secondary_character_action
                p_sec = _compute_pose(act_sec, t_sec, sec_speaking, mouth_shape=m_sec, phase_offset=scene_index * 0.7 + 1.8)
                blk_sec = _blink_amount_at(t_sec, offset_sec=scene_index * 1.1 + 1.65, period_sec=3.7)
                glow_sec = "red_alert" if (secondary_character_slug == "production-server" and alert_mode and not green_mode) else (
                    "green_ok" if (secondary_character_slug == "production-server" and green_mode) else "normal"
                )
                flash_sec = siren_flash if secondary_character_slug == "production-server" else 0.0
                im_sec = load_character_visual(
                    secondary_character_slug, expression=expr_sec, size=two_sz, mouth_shape=m_sec,
                    blink_amount=blk_sec, flash_amt=flash_sec, scene_mood=scene_mood,
                    head_tilt_deg=p_sec["tilt"], left_arm_deg=p_sec["l_arm"], right_arm_deg=p_sec["r_arm"],
                    status_glow=glow_sec, speaking=sec_speaking,
                )
                floor_y = height - (612 if portrait else 175)
                if portrait:
                    frame.alpha_composite(im_main, (int(20 + p_main["dx"]), int(floor_y - im_main.height + p_main["dy"])))
                    frame.alpha_composite(im_sec, (int(width - im_sec.width - 20 + p_sec["dx"]), int(floor_y - im_sec.height + p_sec["dy"])))
                else:
                    frame.alpha_composite(im_main, (int(width - im_main.width - im_sec.width - 50 + p_main["dx"]), int(floor_y - im_main.height + p_main["dy"])))
                    frame.alpha_composite(im_sec, (int(width - im_sec.width - 30 + p_sec["dx"]), int(floor_y - im_sec.height + p_sec["dy"])))
            else:
                im_main = load_character_visual(
                    character_slug, expression=(active_expr if primary_speaking else expression),
                    size=dyn_char_sz, mouth_shape=m_main, blink_amount=blk_main, flash_amt=flash_main,
                    scene_mood=scene_mood, head_tilt_deg=p_main["tilt"], left_arm_deg=p_main["l_arm"],
                    right_arm_deg=p_main["r_arm"], status_glow=glow_main, speaking=primary_speaking,
                )
                floor_y = height - (612 if portrait else 165)
                if portrait:
                    cx = (width - im_main.width) // 2 + int(p_main["dx"])
                    cy = floor_y - im_main.height + int(p_main["dy"])
                else:
                    cx = (width - im_main.width - 30 if has_card else (width - im_main.width) // 2) + int(p_main["dx"])
                    cy = floor_y - im_main.height + int(p_main["dy"])
                frame.alpha_composite(im_main, (cx, cy))

        # Smooth pulsing crimson alert edge wash (no harsh binary strobe!)
        if alert_mode and not green_mode and siren_flash > 0.25:
            pulse_a = int(120 * max(0.0, siren_flash - 0.2))
            border_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            ImageDraw.Draw(border_layer).rectangle([0, 0, width - 1, height - 1], outline=(239, 68, 68, pulse_a), width=22)
            frame = Image.alpha_composite(frame, border_layer)

        if is_rewind_flashback:
            frame = _apply_rewind_fx(frame, i, width, height)

        if not is_end_screen:
            _draw_rich_subtitle(
                draw=ImageDraw.Draw(frame), width=width, height=height, pad=pad, portrait=portrait,
                speaker_slug=speaker, text=sub_txt, style=subtitle_style, highlight_keywords=highlight_keywords,
                hide_speaker_badge=no_person_mode,
            )
        rgb = frame.convert("RGB")
        if i == min(n_frames - 1, max(0, n_frames // 3)):
            rgb.save(poster_path, format="PNG")
        fp = out_dir / f"f_{i:04d}.jpg"
        rgb.save(fp, format="JPEG", quality=93)
        frames.append(fp)

    return frames, poster_path


def compose_thumbnail(out_png: Path, width: int, height: int, title: str, character_slug: str = "junior-java-dev", expression: str = "shocked", badge_text: str = "AXISORA FORGE") -> Path:
    bg = load_cinematic_background("prod-monitoring", width, height, alert_mode=True)
    if bg is None:
        bg = _svg_to_pil(render_background_svg("prod-monitoring", width, height, alert_mode=True))
    im = load_character_visual(character_slug, expression=expression, size=int(height * 0.62), mouth_shape="base", scene_mood="alert")
    bg.alpha_composite(im, ((width - im.width) // 2, height - im.height + 30))
    _draw_cinematic_chrome(bg, width, height, title, "title_card", "", title[:44], False, 1, 1)
    bg.convert("RGB").save(out_png, format="PNG")
    return out_png
