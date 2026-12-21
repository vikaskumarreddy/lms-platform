"""Interchangeable Media & Video Generation Provider Adapters."""
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class StockCandidate:
    provider: str
    external_id: str
    media_kind: str  # video | image | audio
    title: str
    download_url: str
    thumbnail_url: str
    duration_sec: float = 0.0
    width: int = 0
    height: int = 0
    license_name: str = ""
    attribution: str = ""
    source_url: str = ""
    cost_inr: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)


def probe_media_file(path) -> dict[str, Any]:
    import json
    import subprocess

    res = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,width,height",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, timeout=25,
    )
    if res.returncode != 0:
        return {"duration_sec": 0.0, "width": 0, "height": 0, "has_video": False, "has_audio": False}
    data = json.loads(res.stdout or "{}")
    streams = data.get("streams", [])
    vs = next((s for s in streams if s.get("codec_type") == "video"), None)
    aus = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "duration_sec": float((data.get("format") or {}).get("duration") or 0.0),
        "width": int((vs or {}).get("width") or 0),
        "height": int((vs or {}).get("height") or 0),
        "has_video": vs is not None,
        "has_audio": aus is not None,
    }
