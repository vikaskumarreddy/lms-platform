from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.analytics import LearningRecommendation, VideoAnalytics, WeeklyReport
from app.models.content import ContentCategory, Script, Series
from app.models.media import Video
from app.models.user import User
from app.services.analytics_engine import (
    collect_platform_analytics,
    compute_learning_recommendations,
    generate_weekly_report,
)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
def analytics_overview(days: int = 30, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    start = date.today() - timedelta(days=max(1, min(365, days)) - 1)
    totals = (
        db.query(
            VideoAnalytics.platform,
            func.coalesce(func.sum(VideoAnalytics.views), 0),
            func.coalesce(func.sum(VideoAnalytics.likes), 0),
            func.coalesce(func.sum(VideoAnalytics.comments), 0),
            func.coalesce(func.sum(VideoAnalytics.shares), 0),
            func.coalesce(func.sum(VideoAnalytics.watch_time_sec), 0.0),
            func.coalesce(func.avg(VideoAnalytics.avg_retention_pct), 0.0),
            func.coalesce(func.sum(VideoAnalytics.subscribers_gained), 0),
        )
        .filter(VideoAnalytics.metric_date >= start)
        .group_by(VideoAnalytics.platform)
        .all()
    )
    platform_comparison = [
        {
            "platform": r[0],
            "views": int(r[1]),
            "likes": int(r[2]),
            "comments": int(r[3]),
            "shares": int(r[4]),
            "watch_time_sec": round(float(r[5]), 1),
            "avg_retention_pct": round(float(r[6]), 1),
            "subscribers_gained": int(r[7]),
        }
        for r in totals
    ]

    ts_rows = (
        db.query(
            VideoAnalytics.metric_date,
            VideoAnalytics.platform,
            func.coalesce(func.sum(VideoAnalytics.views), 0),
            func.coalesce(func.sum(VideoAnalytics.likes), 0),
        )
        .filter(VideoAnalytics.metric_date >= start)
        .group_by(VideoAnalytics.metric_date, VideoAnalytics.platform)
        .order_by(VideoAnalytics.metric_date)
        .all()
    )
    series_map: dict[str, dict] = {}
    for md, plat, v, lk in ts_rows:
        k = md.isoformat()
        series_map.setdefault(k, {"date": k, "youtube_views": 0, "instagram_views": 0, "likes": 0})
        if plat == "youtube":
            series_map[k]["youtube_views"] += int(v)
        else:
            series_map[k]["instagram_views"] += int(v)
        series_map[k]["likes"] += int(lk)

    # Category & series performance
    cat_perf: dict[str, int] = {}
    series_perf: dict[str, int] = {}
    videos = {v.id: v for v in db.query(Video).all()}
    scripts = {s.id: s for s in db.query(Script).all()}
    cats = {c.id: c.name for c in db.query(ContentCategory).all()}
    sers = {s.id: s.name for s in db.query(Series).all()}
    for row in db.query(VideoAnalytics).filter(VideoAnalytics.metric_date >= start).all():
        v = videos.get(row.video_id)
        sc = scripts.get(v.script_id) if v and v.script_id else None
        if sc:
            cn = cats.get(sc.category_id, "Uncategorized")
            sn = sers.get(sc.series_id, "General")
            cat_perf[cn] = cat_perf.get(cn, 0) + row.views
            series_perf[sn] = series_perf.get(sn, 0) + row.views

    recs = [
        {
            "id": r.id,
            "dimension": r.dimension,
            "title": r.title,
            "insight": r.insight,
            "action": r.action,
            "confidence": r.confidence,
            "sample_size": r.sample_size,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in db.query(LearningRecommendation).order_by(LearningRecommendation.created_at.desc()).limit(20).all()
    ]
    reports = [
        {
            "id": rep.id,
            "week_start": rep.week_start.isoformat(),
            "week_end": rep.week_end.isoformat(),
            "summary": rep.summary,
            "metrics": rep.metrics,
            "recommendations": rep.recommendations,
            "created_at": rep.created_at.isoformat(),
        }
        for rep in db.query(WeeklyReport).order_by(WeeklyReport.created_at.desc()).limit(10).all()
    ]

    return {
        "has_live_data": len(ts_rows) > 0,
        "platform_comparison": platform_comparison,
        "timeseries": list(series_map.values()),
        "category_performance": [{"name": k, "views": v} for k, v in sorted(cat_perf.items(), key=lambda x: x[1], reverse=True)],
        "series_performance": [{"name": k, "views": v} for k, v in sorted(series_perf.items(), key=lambda x: x[1], reverse=True)],
        "recommendations": recs,
        "weekly_reports": reports,
    }


@router.post("/sync")
def sync_analytics(db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    return collect_platform_analytics(db)


@router.post("/weekly-report")
def create_weekly_report(db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    rep = generate_weekly_report(db)
    return {"id": rep.id, "week_start": rep.week_start.isoformat(), "week_end": rep.week_end.isoformat(), "summary": rep.summary, "metrics": rep.metrics}


@router.post("/recommendations/refresh")
def refresh_recommendations(db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    recs = compute_learning_recommendations(db)
    return {"generated": len(recs)}


@router.patch("/recommendations/{rec_id}")
def update_recommendation(rec_id: int, status: str, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    if status not in ("proposed", "accepted", "dismissed"):
        raise HTTPException(status_code=400, detail="Invalid recommendation status")
    rec = db.query(LearningRecommendation).filter(LearningRecommendation.id == rec_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    rec.status = status
    db.commit()
    return {"id": rec.id, "status": rec.status}
