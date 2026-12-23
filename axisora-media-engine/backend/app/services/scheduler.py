"""Duplicate-proof IST daily scheduler for Axisora Forge Media Engine.

Runs as a lightweight background daemon thread inside FastAPI lifespan (~2 MB RAM).
Responsibilities on each tick (default every 30s):
  1. Evaluate every active User's `daily_track_schedule` (in Asia/Kolkata IST) across
     each of their active Accounts. For each enabled track whose `time_ist` <= now_ist
     and hasn't already fired today (guarded by BOTH Redis SET NX and DB check), enqueue
     `job_run_scheduled_track` on the `render` RQ queue.
     Approval-First lock: videos render & run QA automatically, then land in
     'Awaiting Approval' with an account-scoped notification.
  2. Pick up due, approved, unpaused `PublishingJob` rows (`status == 'Scheduled'` and
     `scheduled_for <= now_utc`) and enqueue `job_publish_video` on the `publishing` queue.
  3. Reconcile any `WorkflowExecution` stuck in 'queued'/'running' whose RQ job already
     ended in `failed` (e.g. AbandonedJobError after a container restart).
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from rq.job import Job
from rq.registry import FailedJobRegistry
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.redis_client import get_queue, get_redis
from app.models.content import Series, Topic
from app.models.operations import SystemSetting, WorkflowExecution
from app.models.publishing import PublishingJob
from app.models.user import Account, User
from app.services.budget import get_budget_summary
from app.services.notifications import create_notification
from app.workers.jobs import job_publish_video, job_run_scheduled_track

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
ALL_RQ_QUEUES = ("default", "jobs", "render", "publishing", "research", "analytics", "audio", "qa")

_stop_event = threading.Event()
_thread: Optional[threading.Thread] = None
_state: dict[str, Any] = {
    "enabled": False,
    "running": False,
    "interval_sec": 30,
    "last_tick_utc": None,
    "last_tick_ist": None,
    "last_error": "",
    "ticks_total": 0,
    "last_summary": {},
}


def _parse_hhmm(val: str) -> Optional[tuple[int, int]]:
    if not val or ":" not in str(val):
        return None
    try:
        parts = str(val).strip().split(":")
        h, m = int(parts[0]), int(parts[1])
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m
    except Exception:
        return None
    return None


def _slot_already_recorded(db: Session, account_id: int, series_slug: str, date_ist: str) -> bool:
    """DB-level idempotency check (survives Redis restarts/flushes)."""
    since = datetime.now(timezone.utc) - timedelta(hours=36)
    rows = (
        db.query(WorkflowExecution)
        .filter(
            WorkflowExecution.account_id == account_id,
            WorkflowExecution.workflow_name == "scheduled_track_render",
            WorkflowExecution.created_at >= since,
        )
        .all()
    )
    for w in rows:
        inp = w.input_payload or {}
        if inp.get("series_slug") == series_slug and inp.get("schedule_date_ist") == date_ist:
            return True
    return False


def _claim_redis_slot(redis_client, key: str, ttl_seconds: int = 172800) -> bool:
    """Atomically claim a daily slot in Redis. Falls back to True if Redis unavailable (DB check still guards)."""
    if redis_client is None:
        return True
    try:
        return bool(redis_client.set(f"axisora:sched:{key}", "1", nx=True, ex=ttl_seconds))
    except Exception as exc:
        logger.warning("Redis slot lock failed for %s: %s", key, exc)
        return True


def reconcile_stale_executions(db: Session, redis_client=None) -> int:
    """Mark WorkflowExecutions stuck in queued/running whose RQ job already failed/vanished."""
    if redis_client is None:
        try:
            redis_client = get_redis()
        except Exception:
            return 0

    fixed = 0
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=2)
    stale_rows = (
        db.query(WorkflowExecution)
        .filter(
            WorkflowExecution.status.in_(["queued", "running"]),
            WorkflowExecution.rq_job_id != "",
            WorkflowExecution.created_at <= cutoff,
        )
        .all()
    )
    for wf in stale_rows:
        try:
            job = Job.fetch(wf.rq_job_id, connection=redis_client)
            st = job.get_status()
            if st == "failed":
                wf.status = "failed"
                wf.finished_at = datetime.now(timezone.utc)
                tail = (job.exc_info or "").strip().splitlines()[-1:] or ["RQ job failed"]
                if not wf.error_message:
                    wf.error_message = f"Recovered stale RQ failure: {tail[0][:400]}"
                fixed += 1
            elif st == "finished" and wf.status in ("queued", "running"):
                wf.status = "succeeded"
                wf.finished_at = wf.finished_at or datetime.now(timezone.utc)
                fixed += 1
        except Exception:
            # Job expired from Redis; only mark failed if older than 3 hours
            if wf.created_at <= datetime.now(timezone.utc) - timedelta(hours=3):
                wf.status = "failed"
                wf.finished_at = datetime.now(timezone.utc)
                if not wf.error_message:
                    wf.error_message = "RQ job missing/expired after restart"
                fixed += 1
    if fixed:
        db.commit()
    return fixed


def run_scheduler_tick(
    db: Session,
    now_utc: Optional[datetime] = None,
    use_redis_lock: bool = True,
    enqueue_fn=None,
) -> dict[str, Any]:
    """Execute one scheduler evaluation pass (safe & idempotent; directly unit-testable)."""
    now_u = now_utc or datetime.now(timezone.utc)
    if now_u.tzinfo is None:
        now_u = now_u.replace(tzinfo=timezone.utc)
    now_ist = now_u.astimezone(IST)
    date_ist = now_ist.strftime("%Y-%m-%d")
    now_hm = (now_ist.hour, now_ist.minute)

    redis_client = None
    if use_redis_lock:
        try:
            redis_client = get_redis()
        except Exception:
            redis_client = None

    summary: dict[str, Any] = {
        "date_ist": date_ist,
        "time_ist": now_ist.strftime("%H:%M:%S"),
        "tracks_triggered": [],
        "tracks_skipped": [],
        "pub_jobs_triggered": [],
        "stale_reconciled": 0,
    }

    # 1. Reconcile failed/abandoned RQ jobs whose workflow rows stayed stuck
    if use_redis_lock and redis_client is not None:
        summary["stale_reconciled"] = reconcile_stale_executions(db, redis_client=redis_client)

    # 2. Evaluate each active user's daily_track_schedule across their active accounts
    budget = get_budget_summary(db)
    users = db.query(User).filter(User.is_active.is_(True)).all()
    for user in users:
        sched_row = (
            db.query(SystemSetting)
            .filter(SystemSetting.user_id == user.id, SystemSetting.key == "daily_track_schedule")
            .first()
        )
        if not sched_row or not isinstance(sched_row.value_json, dict):
            continue
        tracks_cfg = sched_row.value_json.get("tracks") or []
        if not tracks_cfg:
            continue

        accounts = (
            db.query(Account)
            .filter(Account.user_id == user.id, Account.is_active.is_(True))
            .order_by(Account.id.asc())
            .all()
        )
        for acct in accounts:
            for tcfg in tracks_cfg:
                if not isinstance(tcfg, dict) or not tcfg.get("enabled", True):
                    continue
                slug = str(tcfg.get("series_slug") or "").strip()
                time_str = str(tcfg.get("time_ist") or "").strip()
                slot_hm = _parse_hhmm(time_str)
                if not slug or not slot_hm:
                    continue
                if now_hm < slot_hm:
                    continue  # Not due yet today

                if _slot_already_recorded(db, acct.id, slug, date_ist):
                    summary["tracks_skipped"].append({"account_id": acct.id, "series_slug": slug, "reason": "already_ran_today"})
                    continue

                if budget["is_paused"]:
                    lock_k = f"budget_pause:{acct.id}:{slug}:{date_ist}"
                    if _claim_redis_slot(redis_client, lock_k):
                        create_notification(
                            db,
                            f"Scheduled Track Paused (Budget): {slug}",
                            f"Monthly spend ₹{budget['monthly_spend_inr']:.2f} hit cap ₹{budget['monthly_limit_inr']:.2f}.",
                            level="error",
                            category="budget",
                            account_id=acct.id,
                        )
                    summary["tracks_skipped"].append({"account_id": acct.id, "series_slug": slug, "reason": "budget_paused"})
                    continue

                series = (
                    db.query(Series)
                    .filter(Series.account_id == acct.id, Series.slug == slug, Series.is_active.is_(True))
                    .first()
                )
                if not series:
                    continue

                topic = (
                    db.query(Topic)
                    .filter(Topic.series_id == series.id, Topic.status == "approved")
                    .order_by(Topic.title.asc(), Topic.id.asc())
                    .first()
                )
                if not topic:
                    summary["tracks_skipped"].append({"account_id": acct.id, "series_slug": slug, "reason": "no_approved_topics"})
                    continue

                lock_k = f"track:{acct.id}:{slug}:{date_ist}"
                if not _claim_redis_slot(redis_client, lock_k):
                    summary["tracks_skipped"].append({"account_id": acct.id, "series_slug": slug, "reason": "locked"})
                    continue

                lang = str(tcfg.get("language") or series.default_language or "telugu-english")
                dur = int(tcfg.get("duration_sec") or series.default_duration_sec or 55)
                fmt = str(tcfg.get("format_preset") or "reels_9x16")

                exec_rec = WorkflowExecution(
                    account_id=acct.id,
                    workflow_name="scheduled_track_render",
                    trigger_source="schedule",
                    status="queued",
                    input_payload={
                        "account_id": acct.id,
                        "user_id": user.id,
                        "series_id": series.id,
                        "series_slug": slug,
                        "topic_id": topic.id,
                        "topic_title": topic.title,
                        "schedule_date_ist": date_ist,
                        "slot_time_ist": time_str,
                        "format_preset": fmt,
                    },
                )
                db.add(exec_rec)
                db.commit()
                db.refresh(exec_rec)

                try:
                    if enqueue_fn is not None:
                        rq_job_id = enqueue_fn(
                            "render",
                            job_run_scheduled_track,
                            exec_rec.id,
                            acct.id,
                            user.id,
                            series.id,
                            topic.id,
                            lang,
                            dur,
                            fmt,
                        )
                    else:
                        q = get_queue("render")
                        rq_job = q.enqueue(
                            job_run_scheduled_track,
                            exec_rec.id,
                            acct.id,
                            user.id,
                            series.id,
                            topic.id,
                            lang,
                            dur,
                            fmt,
                            job_timeout=1200,
                        )
                        rq_job_id = rq_job.id
                    exec_rec.rq_job_id = str(rq_job_id)
                    db.commit()
                    logger.info(
                        "Scheduler queued track '%s' (%s IST) for account #%s -> topic #%s (exec #%s)",
                        slug, time_str, acct.id, topic.id, exec_rec.id,
                    )
                    summary["tracks_triggered"].append({
                        "account_id": acct.id,
                        "series_slug": slug,
                        "slot_time_ist": time_str,
                        "topic_id": topic.id,
                        "topic_title": topic.title,
                        "execution_id": exec_rec.id,
                        "rq_job_id": str(rq_job_id),
                    })
                except Exception as exc:
                    logger.exception("Failed to enqueue scheduled track '%s'", slug)
                    exec_rec.status = "failed"
                    exec_rec.error_message = f"Enqueue failed: {exc}"[:500]
                    exec_rec.finished_at = datetime.now(timezone.utc)
                    db.commit()
                    # Release Redis lock so next tick can retry if Redis recovers
                    if redis_client is not None:
                        try:
                            redis_client.delete(f"axisora:sched:{lock_k}")
                        except Exception:
                            pass

    # 3. Dispatch due approved Scheduled PublishingJobs
    due_pub_jobs = (
        db.query(PublishingJob)
        .filter(
            PublishingJob.status == "Scheduled",
            PublishingJob.paused.is_(False),
            PublishingJob.scheduled_for.isnot(None),
            PublishingJob.scheduled_for <= now_u,
        )
        .order_by(PublishingJob.scheduled_for.asc())
        .limit(10)
        .all()
    )
    for pj in due_pub_jobs:
        if not _claim_redis_slot(redis_client, f"pub:{pj.id}", ttl_seconds=600):
            continue
        try:
            if enqueue_fn is not None:
                rq_job_id = enqueue_fn("publishing", job_publish_video, pj.id)
            else:
                rq_job = get_queue("publishing").enqueue(job_publish_video, pj.id, job_timeout=600)
                rq_job_id = rq_job.id
            summary["pub_jobs_triggered"].append({"publishing_job_id": pj.id, "platform": pj.platform, "rq_job_id": str(rq_job_id)})
            logger.info("Scheduler queued due PublishingJob #%s (%s) on queue 'publishing'", pj.id, pj.platform)
        except Exception as exc:
            logger.warning("Failed to enqueue due PublishingJob #%s: %s", pj.id, exc)

    _state["last_tick_utc"] = now_u.isoformat()
    _state["last_tick_ist"] = now_ist.isoformat()
    _state["ticks_total"] += 1
    _state["last_summary"] = summary
    _state["last_error"] = ""
    return summary


def _scheduler_loop(interval_sec: int) -> None:
    logger.info("Axisora IST scheduler loop started (interval=%ss, tz=Asia/Kolkata)", interval_sec)
    _state["running"] = True
    # Short warm-up delay so DB & workers finish starting cleanly
    if _stop_event.wait(5):
        _state["running"] = False
        return

    while not _stop_event.is_set():
        db = SessionLocal()
        try:
            run_scheduler_tick(db)
        except Exception as exc:
            logger.exception("Scheduler tick error")
            _state["last_error"] = str(exc)[:300]
        finally:
            db.close()
        _stop_event.wait(interval_sec)

    _state["running"] = False
    logger.info("Axisora IST scheduler loop stopped")


def start_scheduler() -> None:
    global _thread
    enabled = bool(getattr(settings, "SCHEDULER_ENABLED", True)) and settings.APP_ENV.lower() != "test"
    interval = max(15, int(getattr(settings, "SCHEDULER_INTERVAL_SEC", 30)))
    _state["enabled"] = enabled
    _state["interval_sec"] = interval
    if not enabled:
        logger.info("Axisora IST scheduler disabled (SCHEDULER_ENABLED=%s, APP_ENV=%s)", enabled, settings.APP_ENV)
        return
    if _thread is not None and _thread.is_alive():
        return
    _stop_event.clear()
    _thread = threading.Thread(target=_scheduler_loop, args=(interval,), name="axisora-ist-scheduler", daemon=True)
    _thread.start()


def stop_scheduler() -> None:
    _stop_event.set()
    if _thread is not None and _thread.is_alive():
        _thread.join(timeout=3)


def get_scheduler_status(db: Session, account_id: Optional[int] = None, user_id: Optional[int] = None) -> dict[str, Any]:
    now_ist = datetime.now(timezone.utc).astimezone(IST)
    date_ist = now_ist.strftime("%Y-%m-%d")

    queues: dict[str, dict[str, int]] = {}
    try:
        r = get_redis()
        for qn in ALL_RQ_QUEUES:
            q = get_queue(qn)
            freg = FailedJobRegistry(queue=q)
            queues[qn] = {"queued": len(q), "failed": len(freg.get_job_ids())}
    except Exception as exc:
        queues = {"_error": {"queued": -1, "failed": -1}}
        logger.warning("Failed to inspect RQ queues: %s", exc)

    today_slots: list[dict[str, Any]] = []
    if user_id is not None and account_id is not None:
        sched_row = (
            db.query(SystemSetting)
            .filter(SystemSetting.user_id == user_id, SystemSetting.key == "daily_track_schedule")
            .first()
        )
        for tcfg in (sched_row.value_json.get("tracks") if sched_row and isinstance(sched_row.value_json, dict) else []) or []:
            slug = str(tcfg.get("series_slug") or "")
            ran_today = _slot_already_recorded(db, account_id, slug, date_ist)
            today_slots.append({
                "series_slug": slug,
                "name": tcfg.get("name", slug),
                "time_ist": tcfg.get("time_ist", ""),
                "enabled": bool(tcfg.get("enabled", True)),
                "ran_today": ran_today,
            })

    return {
        **_state,
        "now_ist": now_ist.isoformat(),
        "date_ist": date_ist,
        "queues": queues,
        "today_slots": today_slots,
    }
