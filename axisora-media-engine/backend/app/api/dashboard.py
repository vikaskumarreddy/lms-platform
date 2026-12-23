from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_active_account, get_current_user
from app.core.database import get_db
from app.models.analytics import VideoAnalytics
from app.models.content import Script, Topic
from app.models.media import Video
from app.models.operations import Notification, WorkflowExecution
from app.models.publishing import PlatformAccount, PublishingJob
from app.models.user import Account, User
from app.services.ai_provider import get_available_providers
from app.services.budget import get_budget_summary

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
def dashboard_overview(db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    aid = acct.id
    total_topics = int(db.query(func.count(Topic.id)).filter(Topic.account_id == aid).scalar() or 0)
    total_scripts = int(db.query(func.count(Script.id)).filter(Script.account_id == aid).scalar() or 0)
    total_videos = int(db.query(func.count(Video.id)).filter(Video.account_id == aid).scalar() or 0)
    published_videos = int(db.query(func.count(PublishingJob.id)).filter(PublishingJob.account_id == aid, PublishingJob.status == "Published").scalar() or 0)
    pending_approvals = int(db.query(func.count(Video.id)).filter(Video.account_id == aid, Video.status == "Awaiting Approval").scalar() or 0)
    failed_jobs = int(
        (db.query(func.count(Video.id)).filter(Video.account_id == aid, Video.status == "Failed").scalar() or 0)
        + (db.query(func.count(PublishingJob.id)).filter(PublishingJob.account_id == aid, PublishingJob.status == "Failed").scalar() or 0)
    )

    yt_views = int(
        db.query(func.coalesce(func.sum(VideoAnalytics.views), 0))
        .filter(VideoAnalytics.account_id == aid, VideoAnalytics.platform == "youtube")
        .scalar()
        or 0
    )
    ig_views = int(
        db.query(func.coalesce(func.sum(VideoAnalytics.views), 0))
        .filter(VideoAnalytics.account_id == aid, VideoAnalytics.platform == "instagram")
        .scalar()
        or 0
    )
    subs_gained = int(db.query(func.coalesce(func.sum(VideoAnalytics.subscribers_gained), 0)).filter(VideoAnalytics.account_id == aid).scalar() or 0)

    budget = get_budget_summary(db)

    # Last 14 days video views trend
    today = date.today()
    start = today - timedelta(days=13)
    trend_rows = (
        db.query(VideoAnalytics.metric_date, VideoAnalytics.platform, func.coalesce(func.sum(VideoAnalytics.views), 0))
        .filter(VideoAnalytics.account_id == aid, VideoAnalytics.metric_date >= start)
        .group_by(VideoAnalytics.metric_date, VideoAnalytics.platform)
        .all()
    )
    trend_map: dict[str, dict] = {}
    for i in range(14):
        d = (start + timedelta(days=i)).isoformat()
        trend_map[d] = {"date": d, "youtube": 0, "instagram": 0}
    for md, plat, vsum in trend_rows:
        key = md.isoformat()
        if key in trend_map and plat in ("youtube", "instagram"):
            trend_map[key][plat] = int(vsum)

    # Pipeline status distribution
    status_rows = db.query(Video.status, func.count(Video.id)).filter(Video.account_id == aid).group_by(Video.status).all()
    pipeline_status = [{"status": s, "count": int(c)} for s, c in status_rows]

    recent_videos = [
        {
            "id": v.id,
            "title": v.title,
            "format_preset": v.format_preset,
            "status": v.status,
            "duration_sec": v.duration_sec,
            "qa_score": v.qa_score,
            "qa_passed": v.qa_passed,
            "thumbnail_url": f"/api/media/stream/{v.thumbnail_storage_key}" if v.thumbnail_storage_key else None,
            "created_at": v.created_at.isoformat(),
        }
        for v in db.query(Video).filter(Video.account_id == aid).order_by(Video.created_at.desc()).limit(6).all()
    ]
    recent_workflows = [
        {
            "id": w.id,
            "workflow_name": w.workflow_name,
            "trigger_source": w.trigger_source,
            "status": w.status,
            "created_at": w.created_at.isoformat(),
        }
        for w in db.query(WorkflowExecution).filter(WorkflowExecution.account_id == aid).order_by(WorkflowExecution.created_at.desc()).limit(6).all()
    ]
    unread_alerts = int(db.query(func.count(Notification.id)).filter(Notification.account_id == aid, Notification.is_read.is_(False)).scalar() or 0)
    connected_accounts = [
        {"platform": a.platform, "account_name": a.account_name, "status": a.status}
        for a in db.query(PlatformAccount).filter(PlatformAccount.account_id == aid).all()
    ]

    return {
        "kpis": {
            "total_topics": total_topics,
            "scripts_generated": total_scripts,
            "videos_generated": total_videos,
            "videos_published": published_videos,
            "pending_approvals": pending_approvals,
            "failed_jobs": failed_jobs,
            "youtube_views": yt_views,
            "instagram_views": ig_views,
            "subscribers_gained": subs_gained,
            "monthly_spend_inr": budget["monthly_spend_inr"],
            "remaining_budget_inr": budget["remaining_monthly_inr"],
            "monthly_limit_inr": budget["monthly_limit_inr"],
            "budget_percent_used": budget["percent_used"],
            "unread_alerts": unread_alerts,
        },
        "views_trend": list(trend_map.values()),
        "pipeline_status": pipeline_status,
        "recent_videos": recent_videos,
        "recent_workflows": recent_workflows,
        "connected_accounts": connected_accounts,
        "ai_providers": get_available_providers(),
    }
