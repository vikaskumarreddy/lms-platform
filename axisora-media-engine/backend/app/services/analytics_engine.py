import logging
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret
from app.models.analytics import LearningRecommendation, VideoAnalytics, WeeklyReport
from app.models.content import ContentCategory, Script, Series
from app.models.media import Video
from app.models.publishing import PlatformAccount, PublishingJob
from app.services.publishing_engine import _refresh_youtube_token

logger = logging.getLogger(__name__)


def collect_platform_analytics(db: Session) -> dict:
    """Pull real metrics from authorized YouTube & Instagram APIs for published jobs.
    Never fabricates analytics when accounts aren't connected.
    """
    today = date.today()
    published = db.query(PublishingJob).filter(PublishingJob.status == "Published", PublishingJob.external_video_id != "").all()
    synced = 0
    skipped = 0
    errors: list[dict] = []

    for job in published:
        acct = db.query(PlatformAccount).filter(PlatformAccount.id == job.platform_account_id).first() if job.platform_account_id else None
        if not acct or acct.status != "connected":
            skipped += 1
            continue
        try:
            if job.platform == "youtube":
                token = _refresh_youtube_token(db, acct)
                with httpx.Client(timeout=15.0) as client:
                    resp = client.get(
                        "https://www.googleapis.com/youtube/v3/videos",
                        params={"part": "statistics", "id": job.external_video_id},
                        headers={"Authorization": f"Bearer {token}"},
                    )
                    resp.raise_for_status()
                    items = resp.json().get("items", [])
                    if not items:
                        continue
                    stats = items[0].get("statistics", {})
                views = int(stats.get("viewCount", 0))
                likes = int(stats.get("likeCount", 0))
                comments = int(stats.get("commentCount", 0))
                shares = 0
                raw = stats
            else:
                token = decrypt_secret(acct.access_token_enc)
                ver = settings.INSTAGRAM_GRAPH_VERSION
                with httpx.Client(timeout=15.0) as client:
                    resp = client.get(
                        f"https://graph.facebook.com/{ver}/{job.external_video_id}/insights",
                        params={"metric": "plays,likes,comments,shares", "access_token": token},
                    )
                    resp.raise_for_status()
                    data = resp.json().get("data", [])
                vals = {m["name"]: int(m["values"][0]["value"]) for m in data if m.get("values")}
                views = vals.get("plays", 0)
                likes = vals.get("likes", 0)
                comments = vals.get("comments", 0)
                shares = vals.get("shares", 0)
                raw = vals

            existing = (
                db.query(VideoAnalytics)
                .filter(
                    VideoAnalytics.video_id == job.video_id,
                    VideoAnalytics.platform == job.platform,
                    VideoAnalytics.metric_date == today,
                )
                .first()
            )
            if not existing:
                existing = VideoAnalytics(
                    video_id=job.video_id,
                    publishing_job_id=job.id,
                    platform=job.platform,
                    metric_date=today,
                    source="api",
                )
                db.add(existing)
            existing.views = views
            existing.likes = likes
            existing.comments = comments
            existing.shares = shares
            existing.raw_payload = raw
            existing.collected_at = datetime.now(timezone.utc)
            db.commit()
            synced += 1
        except Exception as exc:
            err = str(exc)[:300]
            errors.append({"job_id": job.id, "platform": job.platform, "error": err})
            logger.warning("Analytics sync failed for job #%s: %s", job.id, err)

    return {
        "published_jobs_checked": len(published),
        "synced": synced,
        "skipped_disconnected": skipped,
        "errors": errors,
        "note": "No simulated metrics generated. Connect YouTube/Instagram OAuth accounts to sync live data." if synced == 0 and len(published) == 0 else "",
    }


def compute_learning_recommendations(db: Session) -> list[LearningRecommendation]:
    """Analyze real historical video analytics (explicitly non-causal correlations)
    and propose actionable recommendations for admin review.
    """
    rows = db.query(VideoAnalytics).all()
    if len(rows) < 2:
        return []

    videos = {v.id: v for v in db.query(Video).all()}
    scripts = {s.id: s for s in db.query(Script).all()}
    cats = {c.id: c.name for c in db.query(ContentCategory).all()}

    cat_views: dict[str, list[int]] = defaultdict(list)
    lang_views: dict[str, list[int]] = defaultdict(list)
    dur_buckets: dict[str, list[int]] = defaultdict(list)

    for r in rows:
        vid = videos.get(r.video_id)
        scr = scripts.get(vid.script_id) if vid and vid.script_id else None
        if scr:
            cname = cats.get(scr.category_id, "Uncategorized")
            cat_views[cname].append(r.views)
            lang_views[scr.language].append(r.views)
        if vid:
            bucket = "short_15_35s" if vid.duration_sec <= 35 else ("mid_36_65s" if vid.duration_sec <= 65 else "long_66s+")
            dur_buckets[bucket].append(r.views)

    proposals: list[LearningRecommendation] = []
    if cat_views:
        ranked = sorted(((k, sum(v) / len(v), len(v)) for k, v in cat_views.items()), key=lambda x: x[1], reverse=True)
        top_cat, top_avg, sample = ranked[0]
        proposals.append(
            LearningRecommendation(
                dimension="category",
                title=f"Top correlated category: {top_cat}",
                insight=f"Observed average of {top_avg:.0f} views across {sample} data point(s). Correlation only — not proven causation.",
                action=f"Consider prioritizing 1 extra topic per week in '{top_cat}' after admin review.",
                confidence=round(min(0.9, 0.35 + sample * 0.05), 2),
                sample_size=sample,
                status="proposed",
                meta={"breakdown": [{"category": k, "avg_views": round(a, 1), "samples": n} for k, a, n in ranked]},
            )
        )

    if lang_views:
        ranked = sorted(((k, sum(v) / len(v), len(v)) for k, v in lang_views.items()), key=lambda x: x[1], reverse=True)
        top_lang, top_avg, sample = ranked[0]
        proposals.append(
            LearningRecommendation(
                dimension="language",
                title=f"Language performance signal: {top_lang}",
                insight=f"Videos in '{top_lang}' averaged {top_avg:.0f} views ({sample} records). Monitor retention alongside views.",
                action=f"Test A/B hooks in '{top_lang}' vs secondary languages without altering brand voice automatically.",
                confidence=round(min(0.85, 0.3 + sample * 0.05), 2),
                sample_size=sample,
                status="proposed",
                meta={"breakdown": [{"language": k, "avg_views": round(a, 1), "samples": n} for k, a, n in ranked]},
            )
        )

    if dur_buckets:
        ranked = sorted(((k, sum(v) / len(v), len(v)) for k, v in dur_buckets.items()), key=lambda x: x[1], reverse=True)
        top_b, top_avg, sample = ranked[0]
        proposals.append(
            LearningRecommendation(
                dimension="duration",
                title=f"Optimal observed duration bucket: {top_b}",
                insight=f"Average {top_avg:.0f} views across {sample} observation(s). Verify watch-time percentage before changing defaults.",
                action=f"Keep experimenting with {top_b} pacing on upcoming scripts.",
                confidence=round(min(0.8, 0.3 + sample * 0.04), 2),
                sample_size=sample,
                status="proposed",
            )
        )

    for p in proposals:
        db.add(p)
    db.commit()
    return proposals


def generate_weekly_report(db: Session) -> WeeklyReport:
    end = date.today()
    start = end - timedelta(days=6)
    totals = (
        db.query(
            func.coalesce(func.sum(VideoAnalytics.views), 0),
            func.coalesce(func.sum(VideoAnalytics.likes), 0),
            func.coalesce(func.sum(VideoAnalytics.comments), 0),
            func.coalesce(func.sum(VideoAnalytics.shares), 0),
            func.coalesce(func.sum(VideoAnalytics.subscribers_gained), 0),
            func.coalesce(func.avg(VideoAnalytics.avg_retention_pct), 0.0),
        )
        .filter(VideoAnalytics.metric_date >= start, VideoAnalytics.metric_date <= end)
        .one()
    )
    recs = compute_learning_recommendations(db)
    videos_rendered = int(
        db.query(func.count(Video.id))
        .filter(Video.created_at >= datetime.now(timezone.utc) - timedelta(days=7))
        .scalar()
        or 0
    )
    metrics = {
        "views": int(totals[0]),
        "likes": int(totals[1]),
        "comments": int(totals[2]),
        "shares": int(totals[3]),
        "subscribers_gained": int(totals[4]),
        "avg_retention_pct": round(float(totals[5]), 2),
        "videos_rendered": videos_rendered,
    }
    summary = (
        f"Week {start.isoformat()} to {end.isoformat()}: {videos_rendered} video(s) rendered, "
        f"{metrics['views']} total views, {metrics['likes']} likes, {metrics['comments']} comments, "
        f"{metrics['shares']} shares across connected platforms. "
        "Note: Learning suggestions reflect observed correlations and require admin authorization before changing strategy."
    )
    report = WeeklyReport(
        week_start=start,
        week_end=end,
        summary=summary,
        metrics=metrics,
        recommendations=[{"title": r.title, "insight": r.insight, "action": r.action, "confidence": r.confidence} for r in recs],
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def get_category_learning_boosts(db: Session) -> dict[str, float]:
    """Small bounded score boosts (-3 to +6) ONLY from admin-accepted recommendations."""
    accepted = db.query(LearningRecommendation).filter(LearningRecommendation.status == "accepted", LearningRecommendation.dimension == "category").all()
    boosts: dict[str, float] = {}
    for rec in accepted:
        meta = rec.meta or {}
        breakdown = meta.get("breakdown") or []
        if breakdown:
            top = breakdown[0].get("category", "").lower()
            if "comedy" in top:
                boosts["developer-comedy"] = 4.0
            elif "how" in top:
                boosts["how-tech-works"] = 4.0
            elif "career" in top:
                boosts["career-placement"] = 4.0
            elif "trend" in top:
                boosts["technology-trends"] = 4.0
    return boosts
