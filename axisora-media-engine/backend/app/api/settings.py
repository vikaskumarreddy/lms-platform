from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import settings
from app.core.database import get_db
from app.models.operations import Notification, SystemSetting
from app.models.user import AuditLog, User
from app.services.ai_provider import get_available_providers
from app.services.audit import record_audit
from app.services.credentials import (
    delete_credential,
    get_credential,
    list_credentials_masked,
    save_credentials,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def get_all_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(SystemSetting).filter(SystemSetting.user_id == user.id).order_by(SystemSetting.key).all()
    items = {r.key: ({"configured": True} if r.is_secret else r.value_json) for r in rows}
    return {
        "settings": items,
        "providers": {
            "ai": get_available_providers(db),
            "tts": [
                {"id": "edge_tts", "name": "Edge Neural TTS (en-IN / te-IN)", "configured": True, "cost_note": "Free public endpoint (no SLA)"},
                {"id": "espeak_ng", "name": "espeak-ng (Offline Fallback)", "configured": True, "cost_note": "₹0 open-source local"},
                {"id": "azure", "name": "Azure AI Speech", "configured": bool(get_credential(db, "AZURE_SPEECH_KEY", user_id=user.id)), "cost_note": "Free 500k chars/mo tier, paid beyond"},
                {"id": "elevenlabs", "name": "ElevenLabs", "configured": bool(get_credential(db, "ELEVENLABS_API_KEY", user_id=user.id)), "cost_note": "Paid — requires explicit consent for cloning"},
            ],
            "search": [
                {"id": "rss_free", "name": "Public RSS / HN / GitHub / Dev.to", "configured": True, "cost_note": "₹0 free permitted sources"},
                {"id": "brave", "name": "Brave Search API", "configured": bool(get_credential(db, "BRAVE_SEARCH_API_KEY", user_id=user.id)), "cost_note": "Optional — configure in Credentials tab"},
                {"id": "serper", "name": "Serper.dev", "configured": bool(get_credential(db, "SERPER_API_KEY", user_id=user.id)), "cost_note": "Optional — configure in Credentials tab"},
                {"id": "tavily", "name": "Tavily", "configured": bool(get_credential(db, "TAVILY_API_KEY", user_id=user.id)), "cost_note": "Optional — configure in Credentials tab"},
            ],
            "publishing": [
                {"id": "youtube", "name": "YouTube Data API v3", "configured": bool(get_credential(db, "YOUTUBE_CLIENT_ID", user_id=user.id) and get_credential(db, "YOUTUBE_CLIENT_SECRET", user_id=user.id))},
                {"id": "instagram", "name": "Instagram Graph API (Reels)", "configured": bool(get_credential(db, "INSTAGRAM_ACCESS_TOKEN", user_id=user.id) or (get_credential(db, "INSTAGRAM_APP_ID", user_id=user.id) and get_credential(db, "INSTAGRAM_CONFIG_ID", user_id=user.id)))},
            ],
            "storage": {"backend": settings.STORAGE_BACKEND, "s3_configured": bool(get_credential(db, "S3_BUCKET", user_id=user.id))},
        },
    }


@router.get("/credentials")
def get_credentials(db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "editor"))):
    """Return all USER-LEVEL account & provider credentials grouped by service with masked secret previews."""
    return list_credentials_masked(db, user_id=user.id)


@router.put("/credentials")
def put_credentials(
    body: dict,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
):
    """Encrypt and store YouTube, Instagram, AI, TTS, Search, S3 & SMTP credentials at USER level inside PostgreSQL."""
    updated = save_credentials(db, body, user_id=user.id)
    if updated:
        record_audit(
            db,
            action="credentials_updated",
            entity_type="system_setting",
            entity_id="credentials",
            user_id=user.id,
            details={"keys_updated": updated},
            ip_address=request.client.host if request.client else "",
        )
    return {"updated_keys": updated, **list_credentials_masked(db, user_id=user.id)}


@router.delete("/credentials/{key}")
def remove_credential(
    key: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
):
    ok = delete_credential(db, key, user_id=user.id)
    if not ok:
        raise HTTPException(status_code=404, detail="Credential key not found in database vault")
    record_audit(
        db,
        action="credential_deleted",
        entity_type="system_setting",
        entity_id=key,
        user_id=user.id,
        details={"key": key},
        ip_address=request.client.host if request.client else "",
    )
    return {"deleted": True, "key": key}


@router.put("/{key}")
def update_setting(key: str, body: dict, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "editor"))):
    if key not in ("brand", "automation_schedule", "daily_track_schedule", "languages", "video_formats", "notifications"):
        raise HTTPException(status_code=400, detail="Unsupported setting key")
    s = db.query(SystemSetting).filter(SystemSetting.user_id == user.id, SystemSetting.key == key).first()
    if not s:
        s = SystemSetting(user_id=user.id, key=key, value_json=body)
        db.add(s)
    else:
        s.value_json = body
    db.commit()
    return {"key": key, "value": s.value_json}


@router.get("/notifications")
def list_notifications(limit: int = Query(50, le=200), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(Notification).order_by(Notification.created_at.desc()).limit(limit).all()
    return [
        {
            "id": n.id,
            "level": n.level,
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/read-all")
def mark_all_read(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    db.query(Notification).filter(Notification.is_read.is_(False)).update({"is_read": True})
    db.commit()
    return {"ok": True}


@router.get("/audit-logs")
def list_audit_logs(limit: int = Query(80, le=300), db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": a.id,
            "user_id": a.user_id,
            "action": a.action,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "details": a.details,
            "ip_address": a.ip_address,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]
