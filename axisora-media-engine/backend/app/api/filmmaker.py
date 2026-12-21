"""Free AI Filmmaker Studio API (₹0.00 / video — Sheets, Prompts, Free GPU Bundle & Clip Assembler)."""
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.content import Script
from app.models.filmmaker import FilmmakerProject, FilmmakerShot, ReferenceSheet
from app.models.user import User
from app.services.filmmaker_engine import (
    FREE_MODEL_CATALOG,
    assemble_project_video,
    create_project_from_script,
    export_free_gpu_bundle,
    import_shot_clip,
    recompile_project_prompts,
)
from app.services.prompt_compiler import LOOK_PRESETS
from app.services.sheet_engine import create_reference_sheet, seed_default_sheets

router = APIRouter(prefix="/api/filmmaker", tags=["filmmaker"])


class SheetCreateReq(BaseModel):
    kind: str = "character"  # character | prop | location
    name: str
    outfit_or_prop_rules: str
    lighting_mood: str = "dusk_office_warm_teal"
    style_preset: str = "photorealistic"
    single_face_lock: bool = True
    prompt_text: str = ""


class ProjectFromScriptReq(BaseModel):
    script_id: int
    look_preset: str = "handheld_phone"
    target_model: str = "wan22_ti2v_5b_free"
    aspect_ratio: str = "9:16"
    voice_lock_enabled: bool = True


class RecompileReq(BaseModel):
    look_preset: Optional[str] = None
    target_model: Optional[str] = None
    aspect_ratio: Optional[str] = None
    lighting_mood: Optional[str] = None
    voice_lock_enabled: Optional[bool] = None
    reference_order: Optional[list[int]] = None


class ShotUpdateReq(BaseModel):
    action_beats: Optional[str] = None
    dialogue_text: Optional[str] = None
    camera_direction: Optional[str] = None
    chain_from_last_frame: Optional[bool] = None
    voice_ref_shot_order: Optional[int] = None


def _ser_sheet(s: ReferenceSheet) -> dict:
    return {
        "id": s.id,
        "kind": s.kind,
        "name": s.name,
        "slug": s.slug,
        "view_count": s.view_count,
        "style_preset": s.style_preset,
        "lighting_mood": s.lighting_mood,
        "outfit_or_prop_rules": s.outfit_or_prop_rules,
        "single_face_lock": s.single_face_lock,
        "prompt_text": s.prompt_text,
        "negative_prompt": s.negative_prompt,
        "image_url": f"/api/media/stream/{s.image_storage_key}" if s.image_storage_key else None,
        "asset_version": s.asset_version,
        "is_locked": s.is_locked,
        "created_at": s.created_at.isoformat(),
    }


def _ser_project(p: FilmmakerProject, include_shots: bool = False) -> dict:
    out = {
        "id": p.id,
        "script_id": p.script_id,
        "title": p.title,
        "look_preset": p.look_preset,
        "target_model": p.target_model,
        "aspect_ratio": p.aspect_ratio,
        "lighting_mood": p.lighting_mood,
        "reference_order": p.reference_order or [],
        "voice_lock_enabled": p.voice_lock_enabled,
        "estimated_cost_inr": 0.0,
        "status": p.status,
        "bundle_ready": bool(p.bundle_storage_key),
        "assembled_video_id": p.assembled_video_id,
        "shot_count": len(p.shots),
        "imported_count": sum(1 for sh in p.shots if sh.status == "clip_imported"),
        "meta": p.meta or {},
        "created_at": p.created_at.isoformat(),
        "updated_at": p.updated_at.isoformat(),
    }
    if include_shots:
        out["shots"] = [
            {
                "id": sh.id,
                "shot_order": sh.shot_order,
                "scene_id": sh.scene_id,
                "title": sh.title,
                "duration_sec": sh.duration_sec,
                "speaker_slug": sh.speaker_slug,
                "dialogue_text": sh.dialogue_text,
                "camera_direction": sh.camera_direction,
                "action_beats": sh.action_beats,
                "dense_prompt": sh.dense_prompt,
                "negative_prompt": sh.negative_prompt,
                "reference_indices": sh.reference_indices or [],
                "voice_ref_shot_order": sh.voice_ref_shot_order,
                "chain_from_last_frame": sh.chain_from_last_frame,
                "last_frame_url": f"/api/media/stream/{sh.last_frame_storage_key}" if sh.last_frame_storage_key else None,
                "audio_url": f"/api/media/stream/{sh.audio_storage_key}" if sh.audio_storage_key else None,
                "clip_url": f"/api/media/stream/{sh.generated_clip_storage_key}" if sh.generated_clip_storage_key else None,
                "clip_source": sh.clip_source,
                "status": sh.status,
                "meta": sh.meta or {},
            }
            for sh in sorted(p.shots, key=lambda x: x.shot_order)
        ]
    return out


@router.get("/free-stack")
def get_free_stack_info(_: User = Depends(get_current_user)):
    return {
        "cost_policy": "₹0.00 / video (Free open-source generation only — zero paid video APIs enabled)",
        "look_presets": LOOK_PRESETS,
        "models": FREE_MODEL_CATALOG,
        "cloud_gpu_options": [
            {"provider": "Kaggle Notebooks", "gpu": "GPU T4 x2 (free weekly quota)", "cost_inr": 0.0, "best_model": "Wan 2.2 TI2V-5B / LTX-Video / LivePortrait"},
            {"provider": "Google Colab", "gpu": "NVIDIA T4 16GB (free tier w/ session timeout)", "cost_inr": 0.0, "best_model": "LivePortrait / LTX-Video"},
            {"provider": "Axisora Local Engine", "gpu": "Intel i5-11320H CPU (no GPU required)", "cost_inr": 0.0, "best_model": "Axisora 3D Cutout Rig + Facial Warp"},
        ],
    }


@router.get("/sheets")
def list_sheets(kind: Optional[str] = None, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    q = db.query(ReferenceSheet)
    if kind:
        q = q.filter(ReferenceSheet.kind == kind)
    rows = q.order_by(ReferenceSheet.kind.asc(), ReferenceSheet.id.asc()).all()
    if not rows and not kind:
        rows = seed_default_sheets(db)
    return [_ser_sheet(s) for s in rows]


@router.post("/sheets/seed-defaults")
def seed_sheets(db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    rows = seed_default_sheets(db)
    return {"seeded": len(rows), "sheets": [_ser_sheet(s) for s in rows]}


@router.post("/sheets", status_code=201)
def create_sheet(body: SheetCreateReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    if not body.name.strip():
        raise HTTPException(status_code=400, detail="Sheet name is required")
    sheet = create_reference_sheet(
        db=db,
        kind=body.kind,
        name=body.name,
        outfit_or_prop_rules=body.outfit_or_prop_rules,
        lighting_mood=body.lighting_mood,
        style_preset=body.style_preset,
        single_face_lock=body.single_face_lock,
        prompt_text=body.prompt_text,
    )
    return _ser_sheet(sheet)


@router.delete("/sheets/{sheet_id}")
def delete_sheet(sheet_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    s = db.query(ReferenceSheet).filter(ReferenceSheet.id == sheet_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Reference sheet not found")
    db.delete(s)
    db.commit()
    return {"deleted": True, "id": sheet_id}


@router.get("/projects")
def list_projects(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(FilmmakerProject).order_by(FilmmakerProject.created_at.desc()).all()
    return [_ser_project(p, include_shots=False) for p in rows]


@router.post("/projects/from-script", status_code=201)
def create_from_script(body: ProjectFromScriptReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    script = db.query(Script).filter(Script.id == body.script_id).first()
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    proj = create_project_from_script(
        db=db,
        script=script,
        look_preset=body.look_preset,
        target_model=body.target_model,
        aspect_ratio=body.aspect_ratio,
        voice_lock_enabled=body.voice_lock_enabled,
    )
    return _ser_project(proj, include_shots=True)


@router.get("/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    proj = db.query(FilmmakerProject).filter(FilmmakerProject.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Filmmaker project not found")
    return _ser_project(proj, include_shots=True)


@router.post("/projects/{project_id}/recompile")
def recompile_project(project_id: int, body: RecompileReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    proj = db.query(FilmmakerProject).filter(FilmmakerProject.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Filmmaker project not found")
    if body.look_preset in LOOK_PRESETS:
        proj.look_preset = body.look_preset
    if body.target_model is not None:
        proj.target_model = body.target_model
    if body.aspect_ratio in ("9:16", "16:9"):
        proj.aspect_ratio = body.aspect_ratio
    if body.lighting_mood is not None:
        proj.lighting_mood = body.lighting_mood
    if body.voice_lock_enabled is not None:
        proj.voice_lock_enabled = body.voice_lock_enabled
    if body.reference_order is not None:
        proj.reference_order = body.reference_order
    db.commit()
    proj = recompile_project_prompts(db, proj)
    return _ser_project(proj, include_shots=True)


@router.patch("/projects/{project_id}/shots/{shot_id}")
def update_shot(project_id: int, shot_id: int, body: ShotUpdateReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    sh = db.query(FilmmakerShot).filter(FilmmakerShot.id == shot_id, FilmmakerShot.project_id == project_id).first()
    if not sh:
        raise HTTPException(status_code=404, detail="Shot not found")
    if body.action_beats is not None:
        sh.action_beats = body.action_beats
    if body.dialogue_text is not None:
        sh.dialogue_text = body.dialogue_text
    if body.camera_direction is not None:
        sh.camera_direction = body.camera_direction
    if body.chain_from_last_frame is not None:
        sh.chain_from_last_frame = body.chain_from_last_frame
    if body.voice_ref_shot_order is not None:
        sh.voice_ref_shot_order = body.voice_ref_shot_order or None
    db.commit()
    proj = db.query(FilmmakerProject).filter(FilmmakerProject.id == project_id).first()
    proj = recompile_project_prompts(db, proj)
    return _ser_project(proj, include_shots=True)


@router.get("/projects/{project_id}/export-bundle")
def download_free_gpu_bundle(project_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    proj = db.query(FilmmakerProject).filter(FilmmakerProject.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Filmmaker project not found")
    zip_path = export_free_gpu_bundle(db, proj)
    return FileResponse(path=str(zip_path), filename=f"axisora_free_gpu_bundle_p{proj.id}.zip", media_type="application/zip")


@router.post("/projects/{project_id}/shots/{shot_id}/upload-clip")
async def upload_shot_clip(
    project_id: int,
    shot_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    proj = db.query(FilmmakerProject).filter(FilmmakerProject.id == project_id).first()
    sh = db.query(FilmmakerShot).filter(FilmmakerShot.id == shot_id, FilmmakerShot.project_id == project_id).first()
    if not proj or not sh:
        raise HTTPException(status_code=404, detail="Project or shot not found")
    data = await file.read()
    if not data or len(data) < 1024:
        raise HTTPException(status_code=400, detail="Uploaded file is empty or too small to be a valid MP4 clip.")
    if len(data) > 250 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Clip exceeds 250MB limit.")
    try:
        res = import_shot_clip(db, proj, sh, data, filename=file.filename or "clip.mp4")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"uploaded": True, **res}


@router.post("/projects/{project_id}/assemble")
def assemble_film(project_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    proj = db.query(FilmmakerProject).filter(FilmmakerProject.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Filmmaker project not found")
    try:
        video = assemble_project_video(db, proj)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "video_id": video.id,
        "title": video.title,
        "duration_sec": video.duration_sec,
        "qa_score": video.qa_score,
        "qa_passed": video.qa_passed,
        "status": video.status,
        "approval_status": video.approval_status,
        "cost_inr": 0.0,
        "video_url": f"/api/media/stream/{video.video_storage_key}" if video.video_storage_key else None,
        "meta": proj.meta or {},
    }
