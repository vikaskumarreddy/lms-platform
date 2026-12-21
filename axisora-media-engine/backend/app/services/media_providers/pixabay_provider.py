"""Free Licensed Stock Video Adapter — Pixabay API (commercial license, 24h cache aware)."""
import logging
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.services.credentials import get_credential
from app.services.media_providers.base import StockCandidate

logger = logging.getLogger(__name__)


def is_configured(db: Optional[Session]) -> bool:
    return bool(get_credential(db, "PIXABAY_API_KEY"))


def search_videos(db: Session, query: str, per_page: int = 8) -> dict:
    api_key = get_credential(db, "PIXABAY_API_KEY")
    if not api_key:
        return {
            "configured": False,
            "provider": "pixabay",
            "results": [],
            "message": "Add a free PIXABAY_API_KEY in Settings → Account & API Credentials (pixabay.com/api/docs).",
        }
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(
            "https://pixabay.com/api/videos/",
            params={"key": api_key, "q": query, "per_page": min(20, max(3, per_page)), "safesearch": "true"},
        )
        resp.raise_for_status()
        data = resp.json()

    results: list[dict] = []
    for h in data.get("hits", []):
        vids = h.get("videos") or {}
        best = vids.get("large") or vids.get("medium") or vids.get("small")
        if not best or not best.get("url"):
            continue
        user = h.get("user") or "Pixabay Creator"
        thumb = f"https://i.vimeocdn.com/video/{h.get('picture_id')}_640x360.jpg" if h.get("picture_id") else ""
        cand = StockCandidate(
            provider="pixabay",
            external_id=str(h.get("id")),
            media_kind="video",
            title=f"{(h.get('tags') or query).split(',')[0].strip().title()} — {user}",
            download_url=best["url"],
            thumbnail_url=thumb,
            duration_sec=float(h.get("duration") or 0.0),
            width=int(best.get("width") or 0),
            height=int(best.get("height") or 0),
            license_name="Pixabay Content License (Commercial OK)",
            attribution=f"Video by {user} on Pixabay",
            source_url=h.get("pageURL") or "",
            cost_inr=0.0,
        )
        results.append(cand.__dict__)
    return {"configured": True, "provider": "pixabay", "results": results}
