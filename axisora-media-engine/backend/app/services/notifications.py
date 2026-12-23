import logging
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.operations import Notification

logger = logging.getLogger(__name__)


def create_notification(
    db: Session,
    title: str,
    message: str,
    level: str = "info",
    category: str = "system",
    meta: Optional[dict[str, Any]] = None,
    dispatch_webhook: bool = True,
    account_id: Optional[int] = None,
) -> Notification:
    note = Notification(
        account_id=account_id,
        level=level,
        title=title[:200],
        message=message,
        category=category,
        meta=meta or {},
    )
    db.add(note)
    db.commit()
    db.refresh(note)

    if dispatch_webhook and settings.NOTIFICATION_WEBHOOK_URL and level in ("warning", "error"):
        try:
            with httpx.Client(timeout=5.0) as client:
                client.post(
                    settings.NOTIFICATION_WEBHOOK_URL,
                    json={
                        "brand": "Axisora Forge",
                        "level": level,
                        "category": category,
                        "title": title,
                        "message": message,
                    },
                )
        except Exception as exc:
            logger.warning("Notification webhook delivery failed: %s", exc)

    return note
