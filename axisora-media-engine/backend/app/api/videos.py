from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_active_account, get_current_user, require_roles
from app.models.user import Account, User
from app.core.database import get_db
from app.core.redis_client import get_queue
from app.models.content import Script
from app.models.media import Video, VideoApproval, VideoCover
from app.models.operations import WorkflowExecution
from app.models.user import User
from app.services.cover_engine import generate_cover_suite, regenerate_single_cover
from app.services.qa_engine import run_quality_checks
from app.services.video_engine import (
    FORMAT_PRESETS,
    compute_metadata_hash,
    invalidate_video_approval,
    render_video_from_script,
    rerender_single_scene,
)
from app.workers.jobs import job_render_video

router = APIRouter(prefix="/api/videos", tags=["videos"])


class RenderRequest(BaseModel):
    script_id: int
    format_preset: str = "reels_9x16"
    include_bgm: bool = True
    async_mode: bool = True
    anim_fps: int = 15


class ApprovalDecisionReq(BaseModel):
    notes: str = ""


class MetadataUpdateReq(BaseModel):
    title: Optional[str] = None
    metadata_pack: Optional[dict] = None


def _serialize_video(v: Video, include_qa: bool = False) -> dict:
    out = {
        "id": v.id,
        "script_id": v.script_id,
        "title": v.title,
        "format_preset": v.format_preset,
        "width": v.width,
        "height": v.height,
        "fps": v.fps,
        "duration_sec": v.duration_sec,
        "file_size_bytes": v.file_size_bytes,
        "status": v.status,
        "qa_score": v.qa_score,
        "qa_passed": v.qa_passed,
        "technical_qa_score": v.technical_qa_score,
        "creative_qa_score": v.creative_qa_score,
        "render_attempts": v.render_attempts,
        "render_progress_pct": v.render_progress_pct,
        "render_stage": v.render_stage,
        "version_number": v.version_number,
        "video_version_hash": v.video_version_hash,
        "metadata_hash": v.metadata_hash,
        "approval_status": v.approval_status,
        "approved_at": v.approved_at.isoformat() if v.approved_at else None,
        "approved_by": v.approved_by,
        "error_message": v.error_message,
        "render_cost_inr": v.render_cost_inr,
        "script_provider": (v.script.ai_provider_used if getattr(v, "script", None) else ""),
        "metadata_pack": v.metadata_pack,
        "video_url": f"/api/media/stream/{v.video_storage_key}" if v.video_storage_key else None,
        "thumbnail_url": f"/api/media/stream/{v.thumbnail_storage_key}" if v.thumbnail_storage_key else None,
        "subtitle_url": f"/api/media/stream/{v.subtitle_storage_key}" if v.subtitle_storage_key else None,
        "audio_url": f"/api/media/stream/{v.audio_storage_key}" if v.audio_storage_key else None,
        "created_at": v.created_at.isoformat(),
        "updated_at": v.updated_at.isoformat(),
    }
    if include_qa:
        out["quality_reports"] = [
            {
                "id": q.id,
                "overall_score": q.overall_score,
                "passed": q.passed,
                "checks": q.checks,
                "failures": q.failures,
                "warnings": q.warnings,
                "ffprobe_summary": q.ffprobe_summary,
                "created_at": q.created_at.isoformat(),
            }
            for q in v.quality_reports
        ]
        out["approvals"] = [
            {
                "id": a.id,
                "version_number": a.version_number,
                "decision": a.decision,
                "notes": a.notes,
                "decided_by": a.decided_by,
                "is_active": a.is_active,
                "decided_at": a.decided_at.isoformat(),
            }
            for a in v.approvals
        ]
        out["covers"] = [
            {
                "id": c.id,
                "platform_format": c.platform_format,
                "concept_name": c.concept_name,
                "headline": c.headline,
                "subline": c.subline,
                "character_slug": c.character_slug,
                "secondary_character_slug": c.secondary_character_slug,
                "background_slug": c.background_slug,
                "headline_position": c.headline_position,
                "logo_position": c.logo_position,
                "width": c.width,
                "height": c.height,
                "score_total": c.score_total,
                "is_selected": c.is_selected,
                "image_url": f"/api/media/stream/{c.storage_key}" if c.storage_key else None,
            }
            for c in v.covers
        ]
    return out


@router.get("/presets")
def get_presets():
    return FORMAT_PRESETS


@router.get("")
def list_videos(
    status: Optional[str] = None,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
    acct: Account = Depends(get_active_account),
):
    q = db.query(Video).filter(Video.account_id == acct.id)
    if status:
        q = q.filter(Video.status == status)
    return [_serialize_video(v) for v in q.order_by(Video.created_at.desc()).limit(limit).all()]


@router.get("/{video_id}")
def get_video(video_id: int, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    v = db.query(Video).filter(Video.id == video_id, Video.account_id == acct.id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    return _serialize_video(v, include_qa=True)


@router.post("/render", status_code=202)
def trigger_render(
    body: RenderRequest,
    db: Session = Depends(get_db),
    acct: Account = Depends(get_active_account),
):
    script = db.query(Script).filter(Script.id == body.script_id, Script.account_id == acct.id).first()
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    preset = FORMAT_PRESETS.get(body.format_preset)
    if not preset:
        raise HTTPException(status_code=400, detail=f"Invalid format preset. Use one of: {', '.join(FORMAT_PRESETS)}")

    video = Video(
        account_id=acct.id,
        script_id=script.id,
        title=script.title,
        format_preset=body.format_preset,
        width=preset["width"],
        height=preset["height"],
        fps=preset["fps"],
        status="Generating",
        approval_status="Pending Review",
        render_stage="Queued for animation worker",
        metadata_pack=script.metadata_pack or {},
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    exec_rec = WorkflowExecution(
        account_id=acct.id,
        workflow_name="animated_video_render",
        trigger_source="manual",
        status="queued" if body.async_mode else "running",
        input_payload={"video_id": video.id, "script_id": script.id, "account_id": acct.id, "format_preset": body.format_preset},
    )
    db.add(exec_rec)
    db.commit()
    db.refresh(exec_rec)

    if body.async_mode:
        try:
            q = get_queue("render")
            job = q.enqueue(job_render_video, video.id, script.id, body.format_preset, exec_rec.id, body.include_bgm, job_timeout=900)
            exec_rec.rq_job_id = job.id
            db.commit()
            return {"mode": "async", "video_id": video.id, "execution_id": exec_rec.id, "rq_job_id": job.id, "status": "Generating"}
        except Exception:
            pass

    rendered = render_video_from_script(db, script, format_preset=body.format_preset, existing_video=video, include_bgm=body.include_bgm, anim_fps=body.anim_fps)
    exec_rec.status = "succeeded"
    exec_rec.result_payload = {"video_id": rendered.id, "qa_score": rendered.qa_score, "qa_passed": rendered.qa_passed}
    db.commit()
    return {"mode": "sync", **_serialize_video(rendered, include_qa=True)}


@router.post("/batch-render-tracks", status_code=202)
def batch_render_one_per_track(
    format_preset: str = Query("reels_9x16"),
    include_bgm: bool = Query(True),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
    acct: Account = Depends(get_active_account),
):
    """Generate script + queue 1 video render from EACH active track inside the ACTIVE account."""
    from app.models.content import Series, Topic
    from app.services.content_engine import generate_script_from_topic, resolve_visual_mode

    preset = FORMAT_PRESETS.get(format_preset, FORMAT_PRESETS["reels_9x16"])
    track_slugs = ["docker-visual", "java-basics", "spring-boot-basics", "mysql-basics", "office-memes"]
    series_rows = db.query(Series).filter(Series.account_id == acct.id, Series.slug.in_(track_slugs), Series.is_active.is_(True)).all()
    by_slug = {s.slug: s for s in series_rows}
    ordered = [by_slug[sl] for sl in track_slugs if sl in by_slug]
    if not ordered:
        raise HTTPException(status_code=404, detail="No active 5-track series found. Seed tracks first.")

    q = None
    try:
        q = get_queue("render")
    except Exception:
        pass

    results = []
    for ser in ordered:
        topic = (
            db.query(Topic)
            .filter(Topic.series_id == ser.id, Topic.status == "approved")
            .order_by(Topic.title.asc(), Topic.id.asc())
            .first()
        )
        if not topic:
            topic = (
                db.query(Topic)
                .filter(Topic.series_id == ser.id)
                .order_by(Topic.title.asc(), Topic.id.asc())
                .first()
            )
        if not topic:
            results.append({"series_slug": ser.slug, "status": "skipped", "reason": "No topics found"})
            continue

        script = generate_script_from_topic(
            db=db,
            topic=topic,
            series_id=ser.id,
            language=ser.default_language,
            target_duration_sec=ser.default_duration_sec,
            created_by=user.email,
        )
        video = Video(
            account_id=acct.id,
            script_id=script.id,
            title=script.title,
            format_preset=format_preset,
            width=preset["width"],
            height=preset["height"],
            fps=preset["fps"],
            status="Generating",
            approval_status="Pending Review",
            render_stage="Queued in 5-track batch",
            metadata_pack=script.metadata_pack or {},
        )
        db.add(video)
        db.commit()
        db.refresh(video)

        exec_rec = WorkflowExecution(
            account_id=acct.id,
            workflow_name="batch_5_track_render",
            trigger_source="batch_manual",
            status="queued",
            input_payload={"video_id": video.id, "script_id": script.id, "account_id": acct.id, "series_slug": ser.slug, "format_preset": format_preset},
        )
        db.add(exec_rec)
        db.commit()
        db.refresh(exec_rec)

        if q:
            job = q.enqueue(job_render_video, video.id, script.id, format_preset, exec_rec.id, include_bgm, job_timeout=900)
            exec_rec.rq_job_id = job.id
            db.commit()

        results.append({
            "series_slug": ser.slug,
            "series_name": ser.name,
            "visual_mode": resolve_visual_mode(ser),
            "topic_title": topic.title,
            "script_id": script.id,
            "video_id": video.id,
            "status": "queued" if q else "created",
        })

    return {"queued_count": sum(1 for r in results if r.get("video_id")), "items": results}


@router.patch("/{video_id}/metadata")
def update_video_metadata(
    video_id: int,
    body: MetadataUpdateReq,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    v = db.query(Video).filter(Video.id == video_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    old_hash = v.metadata_hash
    if body.title is not None:
        v.title = body.title.strip()[:255]
    if body.metadata_pack is not None:
        v.metadata_pack = body.metadata_pack
    new_hash = compute_metadata_hash(v)
    v.metadata_hash = new_hash
    db.commit()
    if old_hash and old_hash != new_hash:
        invalidate_video_approval(db, v, reason="Title or publishing metadata changed after approval.")
    db.refresh(v)
    return _serialize_video(v, include_qa=True)


@router.post("/{video_id}/qa")
def rerun_qa(video_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    v = db.query(Video).filter(Video.id == video_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    script = db.query(Script).filter(Script.id == v.script_id).first() if v.script_id else None
    report = run_quality_checks(db, v, script)
    v.qa_score = report.overall_score
    v.qa_passed = report.passed
    v.status = "Awaiting Approval" if report.passed else "Failed"
    db.commit()
    return {
        "video_id": v.id,
        "overall_score": report.overall_score,
        "technical_qa_score": v.technical_qa_score,
        "creative_qa_score": v.creative_qa_score,
        "passed": report.passed,
        "checks": report.checks,
        "failures": report.failures,
        "warnings": report.warnings,
    }


@router.post("/{video_id}/approve")
def approve_video(
    video_id: int,
    body: ApprovalDecisionReq = ApprovalDecisionReq(),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
):
    v = db.query(Video).filter(Video.id == video_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    if not v.qa_passed:
        raise HTTPException(status_code=400, detail=f"Cannot approve: QA score {v.qa_score}/100 failed threshold (80/100) or critical checks failed.")
    if not v.video_version_hash:
        v.video_version_hash = v.content_hash
    v.metadata_hash = compute_metadata_hash(v)

    db.query(VideoApproval).filter(VideoApproval.video_id == v.id, VideoApproval.is_active.is_(True)).update({"is_active": False})
    approval = VideoApproval(
        video_id=v.id,
        version_number=v.version_number,
        video_version_hash=v.video_version_hash,
        metadata_hash=v.metadata_hash,
        decision="approved",
        notes=body.notes,
        decided_by=user.email,
        is_active=True,
    )
    db.add(approval)
    v.approval_status = "Approved"
    v.approved_at = datetime.now(timezone.utc)
    v.approved_by = user.email
    v.status = "Scheduled"
    db.commit()
    db.refresh(v)
    return _serialize_video(v, include_qa=True)


@router.post("/{video_id}/reject")
def reject_video(
    video_id: int,
    body: ApprovalDecisionReq = ApprovalDecisionReq(),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
):
    v = db.query(Video).filter(Video.id == video_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    db.query(VideoApproval).filter(VideoApproval.video_id == v.id, VideoApproval.is_active.is_(True)).update({"is_active": False})
    db.add(VideoApproval(
        video_id=v.id,
        version_number=v.version_number,
        video_version_hash=v.video_version_hash,
        metadata_hash=v.metadata_hash,
        decision="rejected",
        notes=body.notes or "Rejected by reviewer.",
        decided_by=user.email,
        is_active=True,
    ))
    v.approval_status = "Rejected"
    v.approved_at = None
    v.approved_by = ""
    v.status = "Draft"
    db.commit()
    db.refresh(v)
    return _serialize_video(v, include_qa=True)


@router.post("/{video_id}/request-changes")
def request_changes(
    video_id: int,
    body: ApprovalDecisionReq = ApprovalDecisionReq(),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
):
    v = db.query(Video).filter(Video.id == video_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    db.query(VideoApproval).filter(VideoApproval.video_id == v.id, VideoApproval.is_active.is_(True)).update({"is_active": False})
    db.add(VideoApproval(
        video_id=v.id,
        version_number=v.version_number,
        video_version_hash=v.video_version_hash,
        metadata_hash=v.metadata_hash,
        decision="changes_requested",
        notes=body.notes or "Changes requested.",
        decided_by=user.email,
        is_active=True,
    ))
    v.approval_status = "Changes Requested"
    v.approved_at = None
    v.approved_by = ""
    v.status = "Draft"
    db.commit()
    db.refresh(v)
    return _serialize_video(v, include_qa=True)


@router.post("/{video_id}/rescript-and-rerender", status_code=202)
def rescript_and_rerender_video(
    video_id: int,
    body: ApprovalDecisionReq = ApprovalDecisionReq(),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
):
    """Take reviewer feedback notes, regenerate a brand-new AI script incorporating the feedback,
    link it to this Video, invalidate prior approval, and immediately queue a full re-render!
    """
    from app.models.content import Topic
    from app.services.content_engine import generate_script_from_topic

    v = db.query(Video).filter(Video.id == video_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    old_script = db.query(Script).filter(Script.id == v.script_id).first() if v.script_id else None
    if not old_script or not old_script.topic_id:
        raise HTTPException(status_code=400, detail="Video has no linked topic to re-script from. Edit script in Content Studio instead.")
    topic = db.query(Topic).filter(Topic.id == old_script.topic_id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Linked topic not found.")

    feedback = (body.notes or "").strip() or "Make the technical explanation deeper, concrete, and accurate with real code/examples. No generic filler."
    new_script = generate_script_from_topic(
        db=db,
        topic=topic,
        series_id=old_script.series_id,
        language=old_script.language,
        target_duration_sec=old_script.target_duration_sec,
        created_by=user.email,
        user_feedback=feedback,
    )
    if new_script.ai_provider_used == "template_offline":
        raise HTTPException(
            status_code=503,
            detail="Live AI provider hit a temporary quota/rate limit and fell back to offline template. Please retry in a moment.",
        )

    invalidate_video_approval(db, v, reason=f"Re-scripted from reviewer feedback: {feedback[:120]}")
    db.query(VideoApproval).filter(VideoApproval.video_id == v.id, VideoApproval.is_active.is_(True)).update({"is_active": False})
    db.add(VideoApproval(
        video_id=v.id,
        version_number=v.version_number,
        video_version_hash=v.video_version_hash,
        metadata_hash=v.metadata_hash,
        decision="changes_requested",
        notes=f"[Auto Re-Script → S#{new_script.id}] {feedback}",
        decided_by=user.email,
        is_active=True,
    ))

    v.script_id = new_script.id
    v.title = new_script.title
    v.metadata_pack = new_script.metadata_pack or {}
    v.version_number = (v.version_number or 1) + 1
    v.status = "Generating"
    v.approval_status = "Pending Review"
    v.error_message = ""
    v.render_progress_pct = 2.0
    v.render_stage = "Re-queued with fresh AI script"
    db.commit()
    db.refresh(v)

    exec_rec = WorkflowExecution(
        workflow_name="feedback_rescript_rerender",
        trigger_source="reviewer_feedback",
        status="queued",
        input_payload={"video_id": v.id, "script_id": new_script.id, "feedback": feedback[:240]},
    )
    db.add(exec_rec)
    db.commit()
    db.refresh(exec_rec)

    try:
        q = get_queue("render")
        job = q.enqueue(job_render_video, v.id, new_script.id, v.format_preset, exec_rec.id, True, job_timeout=900)
        exec_rec.rq_job_id = job.id
        db.commit()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Script regenerated (#{new_script.id}), but queue failed: {exc}")

    return {
        "video_id": v.id,
        "new_script_id": new_script.id,
        "ai_provider_used": new_script.ai_provider_used,
        "status": "Generating",
        "version_number": v.version_number,
    }


@router.post("/{video_id}/archive")
def archive_video(video_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    v = db.query(Video).filter(Video.id == video_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    v.status = "Archived"
    db.commit()
    return {"id": v.id, "status": v.status}


@router.post("/{video_id}/covers/generate")
def generate_covers_endpoint(video_id: int, custom_headline: Optional[str] = None, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    v = db.query(Video).filter(Video.id == video_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    covers = generate_cover_suite(db, v, custom_headline=custom_headline)
    return {"video_id": v.id, "generated": len(covers)}


@router.patch("/covers/{cover_id}")
def update_cover_endpoint(cover_id: int, body: dict, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    c = db.query(VideoCover).filter(VideoCover.id == cover_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Cover not found")
    updated = regenerate_single_cover(db, c, body)
    return {
        "id": updated.id, "headline": updated.headline, "subline": updated.subline,
        "image_url": f"/api/media/stream/{updated.storage_key}",
    }


@router.post("/covers/{cover_id}/select")
def select_cover_endpoint(cover_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    c = db.query(VideoCover).filter(VideoCover.id == cover_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Cover not found")
    db.query(VideoCover).filter(VideoCover.video_id == c.video_id, VideoCover.platform_format == c.platform_format).update({"is_selected": False})
    c.is_selected = True
    db.commit()
    return {"id": c.id, "is_selected": True, "platform_format": c.platform_format}


@router.post("/{video_id}/rerender-scene/{scene_order}")
def rerender_scene_endpoint(video_id: int, scene_order: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    v = db.query(Video).filter(Video.id == video_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    try:
        updated = rerender_single_scene(db, v, scene_order=scene_order)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _serialize_video(updated, include_qa=True)
