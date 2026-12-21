"""Free Licensed Stock Footage Adapter — Pexels Video API (200 req/hr, 20k/mo, free commercial)."""
import logging
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.services.credentials import get_credential
from app.services.media_providers.base import StockCandidate

logger = logging.getLogger(__name__)


def is_configured(db: Optional[Session]) -> bool:
    return bool(get_credential(db, "PEXELS_API_KEY"))


def search_videos(db: Session, query: str, orientation: str = "portrait", per_page: int = 8) -> dict:
    api_key = get_credential(db, "PEXELS_API_KEY")
    if not api_key:
        return {
            "configured": False,
            "provider": "pexels",
            "results": [],
            "message": "Add a free PEXELS_API_KEY in Settings → Account & API Credentials (pexels.com/api).",
        }
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(
            "https://api.pexels.com/videos/search",
            params={"query": query, "orientation": orientation, "per_page": min(15, max(1, per_page))},
            headers={"Authorization": api_key},
        )
        resp.raise_for_status()
        data = resp.json()

    results: list[dict] = []
    for v in data.get("videos", []):
        files = sorted(
            [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("link")],
            key=lambda x: abs(int(x.get("width") or 0) - (1080 if orientation == "portrait" else 1920)),
        )
        if not files:
            continue
        best = files[0]
        user = (v.get("user") or {}).get("name") or "Pexels Creator"
        cand = StockCandidate(
            provider="pexels",
            external_id=str(v.get("id")),
            media_kind="video",
            title=f"{query.title()} — {user}",
            download_url=best["link"],
            thumbnail_url=v.get("image") or "",
            duration_sec=float(v.get("duration") or 0.0),
            width=int(best.get("width") or 0),
            height=int(best.get("height") or 0),
            license_name="Pexels Free Commercial License",
            attribution=f"Video by {user} on Pexels",
            source_url=v.get("url") or "",
            cost_inr=0.0,
        )
        results.append(cand.__dict__)
    return {"configured": True, "provider": "pexels", "results": results}
