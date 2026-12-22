"""Photorealistic 9:16 scene keyframe generator powered by the user's existing GEMINI_API_KEY.

Uses available Gemini image models (`gemini-3.1-flash-image`, `gemini-2.5-flash-image`,
`gemini-3.1-flash-lite-image`) to generate fresh, consistent, watermark-free Indian IT office
scene photographs for each episode — replacing static 6-PNG cutout repetition!
Caches by SHA-256 prompt hash on disk so re-renders never spend duplicate quota.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import time
from pathlib import Path
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.services.credentials import get_credential

logger = logging.getLogger(__name__)

# Skip repeated 429 image calls for 10 min so renders stay fast & logs stay clean
_QUOTA_COOLDOWN_UNTIL: float = 0.0

GEMINI_IMAGE_MODELS = [
    "gemini-3.1-flash-image",
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-lite-image",
]

CAST_LOCK = (
    "Consistent Indian software engineering cast in a modern Hyderabad/Bengaluru IT office at dusk: "
    "Junior Dev = ~24yo Indian man, glasses, messy dark hair, light beard, navy-blue casual button-down shirt. "
    "Senior Dev / Tech Lead = ~34yo Indian man, neatly trimmed beard, dark grey henley under charcoal overshirt, wristwatch, white coffee mug. "
    "Teammate = ~27yo Indian man, clean-shaven, neat hair, olive-green polo t-shirt."
)


def generate_photoreal_scene_image(
    db: Optional[Session],
    scene_description: str,
    visual_instructions: str,
    expression: str = "neutral",
    aspect_ratio: str = "9:16",
    cache_dir: Optional[Path] = None,
) -> Optional[Path]:
    """Generate (or return cached) photorealistic scene photograph via Gemini Image API."""
    global _QUOTA_COOLDOWN_UNTIL
    if time.monotonic() < _QUOTA_COOLDOWN_UNTIL:
        return None
    api_key = get_credential(db, "GEMINI_API_KEY") if db is not None else ""
    if not api_key:
        return None

    clean_prompt = (
        f"Candid cinematic photorealistic {aspect_ratio} photograph for a realistic Indian tech comedy short film. "
        f"{CAST_LOCK} "
        f"Scene action: {visual_instructions or scene_description}. "
        f"Primary facial expression: {expression}. "
        "Shallow depth of field, natural skin textures, warm tungsten desk lamp & cool dusk office glass bokeh. "
        "Keep lower 25% slightly darker/clean for subtitles. "
        "STRICT: NO text overlays, NO logos, NO watermarks, NO cartoon/vector look."
    )
    digest = hashlib.sha256(clean_prompt.encode("utf-8")).hexdigest()[:16]
    target_dir = cache_dir or Path("/data/media/ai_keyframes")
    target_dir.mkdir(parents=True, exist_ok=True)
    out_path = target_dir / f"scene_{digest}.png"
    if out_path.exists() and out_path.stat().st_size > 10_000:
        return out_path

    payload = {
        "contents": [{"parts": [{"text": clean_prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }
    with httpx.Client(timeout=45.0) as client:
        for model in GEMINI_IMAGE_MODELS:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                r = client.post(url, params={"key": api_key}, json=payload)
                if r.status_code == 429:
                    _QUOTA_COOLDOWN_UNTIL = time.monotonic() + 600.0
                    logger.warning("Gemini Image quota hit (HTTP 429); pausing AI image calls for 10m.")
                    return None
                if r.status_code != 200:
                    logger.warning("Gemini Image %s HTTP %s: %s", model, r.status_code, r.text[:160])
                    continue
                parts = r.json()["candidates"][0]["content"]["parts"]
                img_part = next((p for p in parts if "inlineData" in p), None)
                if not img_part:
                    continue
                raw = base64.b64decode(img_part["inlineData"]["data"])
                out_path.write_bytes(raw)
                if out_path.stat().st_size > 10_000:
                    logger.info("Generated photoreal scene keyframe via %s -> %s", model, out_path.name)
                    return out_path
            except Exception as exc:
                logger.warning("Gemini Image %s failed: %s", model, exc)
                continue
    return None
