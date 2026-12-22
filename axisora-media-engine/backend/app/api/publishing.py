import secrets
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import settings
from app.core.database import get_db
from app.core.redis_client import get_queue, get_redis
from app.models.media import Video
from app.models.publishing import PlatformAccount, PublishingJob
from app.models.user import User
from app.services.credentials import get_credential
from app.services.publishing_engine import (
    build_instagram_oauth_url,
    build_youtube_oauth_url,
    connect_instagram_with_token,
    enqueue_publishing_job,
    exchange_instagram_code,
    exchange_youtube_code,
    execute_publishing_job,
)
from app.workers.jobs import job_publish_video

router = APIRouter(prefix="/api/publishing", tags=["publishing"])


class CreatePublishJobReq(BaseModel):
    video_id: int
    platform: str
    title: Optional[str] = None
    description: Optional[str] = None
    hashtags: Optional[list[str]] = None
    tags: Optional[list[str]] = None
    privacy_status: str = "private"
    scheduled_for: Optional[datetime] = None


def _serialize_account(a: PlatformAccount) -> dict:
    return {
        "id": a.id,
        "platform": a.platform,
        "account_name": a.account_name,
        "external_account_id": a.external_account_id,
        "token_expires_at": a.token_expires_at.isoformat() if a.token_expires_at else None,
        "scopes": a.scopes,
        "status": a.status,
        "last_error": a.last_error,
        "updated_at": a.updated_at.isoformat(),
    }


def _serialize_job(j: PublishingJob) -> dict:
    return {
        "id": j.id,
        "video_id": j.video_id,
        "video_title": j.video.title if j.video else "",
        "platform": j.platform,
        "platform_account_id": j.platform_account_id,
        "idempotency_key": j.idempotency_key,
        "title": j.title,
        "description": j.description,
        "hashtags": j.hashtags,
        "tags": j.tags,
        "privacy_status": j.privacy_status,
        "scheduled_for": j.scheduled_for.isoformat() if j.scheduled_for else None,
        "published_at": j.published_at.isoformat() if j.published_at else None,
        "external_video_id": j.external_video_id,
        "external_url": j.external_url,
        "status": j.status,
        "attempts": j.attempts,
        "max_attempts": j.max_attempts,
        "paused": j.paused,
        "last_error": j.last_error,
        "created_at": j.created_at.isoformat(),
    }


class ConnectInstagramTokenReq(BaseModel):
    access_token: str = ""
    account_id: str = ""
    config_id: str = ""


@router.get("/accounts")
def list_accounts(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    accounts = [_serialize_account(a) for a in db.query(PlatformAccount).order_by(PlatformAccount.platform).all()]
    ig_token = bool(get_credential(db, "INSTAGRAM_ACCESS_TOKEN"))
    ig_cfg = bool(get_credential(db, "INSTAGRAM_CONFIG_ID"))
    ig_app = bool(get_credential(db, "INSTAGRAM_APP_ID"))
    ig_sec = bool(get_credential(db, "INSTAGRAM_APP_SECRET"))
    return {
        "accounts": accounts,
        "youtube_oauth_configured": bool(get_credential(db, "YOUTUBE_CLIENT_ID") and get_credential(db, "YOUTUBE_CLIENT_SECRET")),
        "instagram_oauth_configured": bool(ig_token or (ig_app and (ig_cfg or ig_sec))),
        "instagram_token_configured": ig_token,
        "instagram_config_id_set": ig_cfg,
    }


@router.post("/instagram/connect-token")
def connect_instagram_token(
    body: ConnectInstagramTokenReq,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    token = (body.access_token or get_credential(db, "INSTAGRAM_ACCESS_TOKEN") or "").strip()
    if not token:
        raise HTTPException(status_code=400, detail="Paste your Meta / Instagram Access Token first.")
    try:
        acct = connect_instagram_with_token(db, access_token=token, account_id_override=body.account_id, config_id=body.config_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"connected": True, "account": _serialize_account(acct)}


@router.get("/oauth/{platform}/start")
def oauth_start(platform: str, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    platform = platform.lower()
    state = secrets.token_urlsafe(24)
    try:
        get_redis().set(f"axisora:oauth_state:{state}", platform, ex=600)
    except Exception:
        pass
    if platform == "youtube":
        return build_youtube_oauth_url(state, db=db)
    if platform == "instagram":
        return build_instagram_oauth_url(state, db=db)
    raise HTTPException(status_code=400, detail="Unsupported platform")


@router.get("/oauth/{platform}/callback")
def oauth_callback(platform: str, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    if error:
        return RedirectResponse(f"{settings.FRONTEND_PUBLIC_URL}/publishing?oauth_error={error}")
    if not code:
        raise HTTPException(status_code=400, detail="Missing OAuth authorization code")
    try:
        if platform == "youtube":
            exchange_youtube_code(db, code)
        elif platform == "instagram":
            exchange_instagram_code(db, code)
        else:
            raise HTTPException(status_code=400, detail="Unsupported platform")
    except Exception as exc:
        return RedirectResponse(f"{settings.FRONTEND_PUBLIC_URL}/publishing?oauth_error={str(exc)[:180]}")
    return RedirectResponse(f"{settings.FRONTEND_PUBLIC_URL}/publishing?oauth_success={platform}")


@router.delete("/accounts/{account_id}")
def disconnect_account(account_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    acct = db.query(PlatformAccount).filter(PlatformAccount.id == account_id).first()
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")
    acct.access_token_enc = ""
    acct.refresh_token_enc = ""
    acct.status = "disconnected"
    db.commit()
    return {"id": acct.id, "status": acct.status}


@router.get("/jobs")
def list_jobs(
    status: Optional[str] = None,
    platform: Optional[str] = None,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(PublishingJob)
    if status:
        q = q.filter(PublishingJob.status == status)
    if platform:
        q = q.filter(PublishingJob.platform == platform)
    return [_serialize_job(j) for j in q.order_by(PublishingJob.created_at.desc()).limit(limit).all()]


@router.post("/jobs", status_code=201)
def create_job(
    body: CreatePublishJobReq,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    video = db.query(Video).filter(Video.id == body.video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    try:
        job, created = enqueue_publishing_job(
            db,
            video=video,
            platform=body.platform,
            title=body.title,
            description=body.description,
            hashtags=body.hashtags,
            tags=body.tags,
            privacy_status=body.privacy_status,
            scheduled_for=body.scheduled_for,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"created": created, "job": _serialize_job(job)}


@router.post("/jobs/{job_id}/execute")
def run_job_now(job_id: int, async_mode: bool = False, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    job = db.query(PublishingJob).filter(PublishingJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Publishing job not found")
    if async_mode:
        try:
            q = get_queue("publishing")
            rq_job = q.enqueue(job_publish_video, job.id)
            return {"mode": "async", "rq_job_id": rq_job.id}
        except Exception:
            pass
    updated = execute_publishing_job(db, job.id)
    return {"mode": "sync", "job": _serialize_job(updated)}


@router.post("/jobs/{job_id}/pause")
def toggle_pause(job_id: int, paused: bool = True, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    job = db.query(PublishingJob).filter(PublishingJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Publishing job not found")
    job.paused = paused
    if paused and job.status == "Scheduled":
        job.status = "Paused"
    elif not paused and job.status == "Paused":
        job.status = "Scheduled"
    db.commit()
    return _serialize_job(job)


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    job = db.query(PublishingJob).filter(PublishingJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Publishing job not found")
    if job.status == "Published":
        raise HTTPException(status_code=400, detail="Cannot cancel an already published job")
    job.status = "Cancelled"
    db.commit()
    return _serialize_job(job)
