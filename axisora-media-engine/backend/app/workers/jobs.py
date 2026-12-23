"""RQ background job entrypoints for Axisora Forge Autonomous AI Media Engine."""
import logging
from datetime import datetime, timezone
from typing import Optional

from app.core.database import SessionLocal
from app.models.content import Script, Topic
from app.models.media import Video
from app.models.operations import WorkflowExecution
from app.services.analytics_engine import (
    collect_platform_analytics,
    generate_weekly_report,
    get_category_learning_boosts,
)
from app.services.budget import get_budget_summary
from app.services.content_engine import generate_script_from_topic
from app.services.notifications import create_notification
from app.services.publishing_engine import enqueue_publishing_job, execute_publishing_job
from app.services.qa_engine import run_quality_checks
from app.services.research_engine import run_research_cycle
from app.services.storage import cleanup_temp_files
from app.services.video_engine import render_video_from_script

logger = logging.getLogger(__name__)


def _mark_exec(db, exec_id: Optional[int], status: str, result: Optional[dict] = None, error: str = "") -> None:
    if not exec_id:
        return
    wf = db.query(WorkflowExecution).filter(WorkflowExecution.id == exec_id).first()
    if not wf:
        return
    wf.status = status
    if status == "running":
        wf.started_at = datetime.now(timezone.utc)
    if status in ("succeeded", "failed", "cancelled"):
        wf.finished_at = datetime.now(timezone.utc)
    if result is not None:
        wf.result_payload = result
    if error:
        wf.error_message = error[:1000]
    db.commit()


def job_run_research(exec_id: Optional[int] = None, max_per_source: int = 10, source_ids: Optional[list[int]] = None) -> dict:
    db = SessionLocal()
    try:
        _mark_exec(db, exec_id, "running")
        boosts = get_category_learning_boosts(db)
        res = run_research_cycle(db, max_per_source=max_per_source, source_ids=source_ids, learning_boosts=boosts)
        _mark_exec(db, exec_id, "succeeded", result=res)
        create_notification(
            db,
            "Research Run Complete",
            f"Discovered {res['topics_created']} new topic(s) from {res['sources_checked']} source(s).",
            level="info",
            category="research",
            meta=res,
        )
        return res
    except Exception as exc:
        logger.exception("Research job failed")
        _mark_exec(db, exec_id, "failed", error=str(exc))
        raise
    finally:
        db.close()


def job_render_video(video_id: int, script_id: int, format_preset: str = "reels_9x16", exec_id: Optional[int] = None, include_bgm: bool = True) -> dict:
    db = SessionLocal()
    try:
        _mark_exec(db, exec_id, "running")
        script = db.query(Script).filter(Script.id == script_id).first()
        video = db.query(Video).filter(Video.id == video_id).first()
        if not script or not video:
            raise ValueError("Script or Video record not found.")
        rendered = render_video_from_script(db, script, format_preset=format_preset, existing_video=video, include_bgm=include_bgm)
        res = {"video_id": rendered.id, "status": rendered.status, "qa_score": rendered.qa_score, "duration_sec": rendered.duration_sec}
        _mark_exec(db, exec_id, "succeeded", result=res)
        return res
    except Exception as exc:
        logger.exception("Render job failed for video #%s", video_id)
        _mark_exec(db, exec_id, "failed", error=str(exc))
        raise
    finally:
        db.close()


def job_run_qa(video_id: int, exec_id: Optional[int] = None) -> dict:
    db = SessionLocal()
    try:
        _mark_exec(db, exec_id, "running")
        video = db.query(Video).filter(Video.id == video_id).first()
        if not video:
            raise ValueError(f"Video #{video_id} not found")
        script = db.query(Script).filter(Script.id == video.script_id).first() if video.script_id else None
        report = run_quality_checks(db, video, script)
        video.qa_score = report.overall_score
        video.qa_passed = report.passed
        video.status = "Awaiting Approval" if report.passed else "Failed"
        db.commit()
        res = {"video_id": video.id, "report_id": report.id, "score": report.overall_score, "passed": report.passed}
        _mark_exec(db, exec_id, "succeeded", result=res)
        return res
    except Exception as exc:
        _mark_exec(db, exec_id, "failed", error=str(exc))
        raise
    finally:
        db.close()


def job_publish_video(publishing_job_id: int, exec_id: Optional[int] = None) -> dict:
    db = SessionLocal()
    try:
        _mark_exec(db, exec_id, "running")
        pj = execute_publishing_job(db, publishing_job_id)
        res = {"publishing_job_id": pj.id, "status": pj.status, "external_video_id": pj.external_video_id, "error": pj.last_error}
        _mark_exec(db, exec_id, "succeeded" if pj.status == "Published" else "failed", result=res, error=pj.last_error)
        return res
    except Exception as exc:
        _mark_exec(db, exec_id, "failed", error=str(exc))
        raise
    finally:
        db.close()


def job_collect_analytics(exec_id: Optional[int] = None, build_weekly: bool = False) -> dict:
    db = SessionLocal()
    try:
        _mark_exec(db, exec_id, "running")
        res = collect_platform_analytics(db)
        if build_weekly:
            rep = generate_weekly_report(db)
            res["weekly_report_id"] = rep.id
        _mark_exec(db, exec_id, "succeeded", result=res)
        return res
    except Exception as exc:
        _mark_exec(db, exec_id, "failed", error=str(exc))
        raise
    finally:
        db.close()


def job_run_scheduled_track(
    exec_id: Optional[int],
    account_id: int,
    user_id: int,
    series_id: int,
    topic_id: int,
    language: str = "telugu-english",
    duration_sec: int = 55,
    format_preset: str = "reels_9x16",
    include_bgm: bool = True,
) -> dict:
    """Scheduled IST daily track job: generate script -> render video -> QA -> Awaiting Approval."""
    from app.models.content import Series
    from app.services.video_engine import FORMAT_PRESETS

    db = SessionLocal()
    try:
        _mark_exec(db, exec_id, "running")
        budget = get_budget_summary(db)
        if budget["is_paused"]:
            msg = f"Scheduled track paused: monthly spend ₹{budget['monthly_spend_inr']:.2f} hit cap ₹{budget['monthly_limit_inr']:.2f}."
            create_notification(db, "Scheduled Track Paused (Budget)", msg, level="error", category="budget", account_id=account_id)
            _mark_exec(db, exec_id, "failed", error=msg)
            return {"paused": True, "reason": msg}

        series = db.query(Series).filter(Series.id == series_id, Series.account_id == account_id).first()
        topic = db.query(Topic).filter(Topic.id == topic_id, Topic.account_id == account_id).first()
        if not series or not topic:
            raise ValueError(f"Series #{series_id} or Topic #{topic_id} not found for account #{account_id}")

        script = generate_script_from_topic(
            db=db,
            topic=topic,
            series_id=series.id,
            language=language,
            target_duration_sec=duration_sec,
            created_by="scheduler",
            user_id=user_id,
        )
        preset = FORMAT_PRESETS.get(format_preset, FORMAT_PRESETS["reels_9x16"])
        video = Video(
            account_id=account_id,
            script_id=script.id,
            title=script.title,
            format_preset=format_preset,
            width=preset["width"],
            height=preset["height"],
            fps=preset["fps"],
            status="Generating",
            approval_status="Pending Review",
            render_stage="Scheduled render started",
            metadata_pack=script.metadata_pack or {},
        )
        db.add(video)
        db.commit()
        db.refresh(video)

        rendered = render_video_from_script(
            db,
            script,
            format_preset=format_preset,
            existing_video=video,
            include_bgm=include_bgm,
        )
        res = {
            "series_slug": series.slug,
            "topic_id": topic.id,
            "script_id": script.id,
            "script_provider": script.ai_provider_used,
            "video_id": rendered.id,
            "status": rendered.status,
            "approval_status": rendered.approval_status,
            "qa_score": rendered.qa_score,
            "qa_passed": rendered.qa_passed,
            "duration_sec": rendered.duration_sec,
            "note": "Approval-First enabled: review & approve in Video Studio before publishing.",
        }
        _mark_exec(db, exec_id, "succeeded", result=res)
        create_notification(
            db,
            f"Scheduled Video Ready: {series.name}",
            f"{rendered.title} (QA {rendered.qa_score:.0f}/100) is ready for your approval in Video Studio.",
            level="success" if rendered.qa_passed else "warning",
            category="qa",
            meta=res,
            account_id=account_id,
        )
        return res
    except Exception as exc:
        logger.exception("Scheduled track job failed (series=%s, topic=%s)", series_id, topic_id)
        _mark_exec(db, exec_id, "failed", error=str(exc))
        create_notification(
            db,
            "Scheduled Track Render Failed",
            f"Topic #{topic_id} failed during scheduled run: {str(exc)[:220]}",
            level="error",
            category="system",
            account_id=account_id,
        )
        raise
    finally:
        db.close()


def job_daily_autonomous_pipeline(exec_id: Optional[int] = None, format_preset: str = "reels_9x16", account_id: Optional[int] = None, user_id: Optional[int] = None) -> dict:
    """Coordinate morning-to-publish daily pipeline respecting the ₹1,000/month hard cap."""
    db = SessionLocal()
    try:
        _mark_exec(db, exec_id, "running")
        budget = get_budget_summary(db)
        if budget["is_paused"]:
            msg = f"Autonomous pipeline paused: monthly spend ₹{budget['monthly_spend_inr']:.2f} reached cap ₹{budget['monthly_limit_inr']:.2f}."
            create_notification(db, "Pipeline Paused (Budget)", msg, level="error", category="budget", account_id=account_id)
            _mark_exec(db, exec_id, "failed", error=msg)
            return {"paused": True, "reason": msg}

        boosts = get_category_learning_boosts(db)
        research_res = run_research_cycle(db, max_per_source=6, learning_boosts=boosts)

        # Pick top approved or highest-scored non-duplicate discovered topic
        tq = db.query(Topic).filter(Topic.status.in_(["approved", "discovered"]))
        if account_id is not None:
            tq = tq.filter(Topic.account_id == account_id)
        topic = (
            tq.order_by((Topic.status == "approved").desc(), Topic.score_total.desc())
            .first()
        )
        if not topic:
            res = {"research": research_res, "message": "No eligible topic available for generation."}
            _mark_exec(db, exec_id, "succeeded", result=res)
            return res

        script = generate_script_from_topic(db, topic, created_by="daily_pipeline", user_id=user_id)
        video = render_video_from_script(db, script, format_preset=format_preset)

        # APPROVAL-FIRST LOCK: Never auto-queue publishing. Leave QA-passed videos in 'Awaiting Approval'.
        res = {
            "research": research_res,
            "topic_id": topic.id,
            "script_id": script.id,
            "video_id": video.id,
            "qa_score": video.qa_score,
            "qa_passed": video.qa_passed,
            "approval_status": video.approval_status,
            "note": "Approval-First enabled: review and explicitly approve in Video Studio before publishing.",
            "temp_files_cleaned": cleanup_temp_files(),
        }
        _mark_exec(db, exec_id, "succeeded", result=res)
        return res
    except Exception as exc:
        logger.exception("Daily autonomous pipeline failed")
        _mark_exec(db, exec_id, "failed", error=str(exc))
        raise
    finally:
        db.close()
