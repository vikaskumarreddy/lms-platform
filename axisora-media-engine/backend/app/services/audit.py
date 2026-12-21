from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.user import AuditLog


def record_audit(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: str = "",
    user_id: Optional[int] = None,
    details: Optional[dict[str, Any]] = None,
    ip_address: str = "",
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
    return entry
