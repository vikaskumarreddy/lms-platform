"""Professional Multi-Track Video Studio Editor & Media Library API (Phase 2 & 3)."""
import copy
import shutil
from pathlib import Path
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_active_account, get_current_user, require_roles
from app.models.user import Account, User
from app.core.database import get_db
from app.models.content import Scene, Script
from app.models.editor import EditorClip, EditorProject, EditorTrack, MediaAsset
from app.models.user import User
from app.services.editor_renderer import export_editor_project
from app.services.media_providers import fal_video_provider, pexels_provider, pixabay_provider
from app.services.media_providers.base import probe_media_file
from app.services.storage import get_storage, get_temp_dir

router = APIRouter(prefix="/api/editor", tags=["editor"])

DEFAULT_TRACKS = [
    ("Main Video", "video_main", 0),
    ("B-Roll / Overlays", "video_broll", 1),
    ("Text Overlays", "overlay_text", 2),
    ("Captions", "caption", 3),
    ("Dialogue Audio", "audio_dialogue", 4),
    ("Background Music", "audio_music", 5),
    ("Sound Effects", "audio_sfx", 6),
]

MAX_UNDO = 20


class ProjectCreateReq(BaseModel):
    title: str
    aspect_ratio: str = "9:16"
    fps: int = 30
    bg_color: str = "#070B14"


class ProjectPatchReq(BaseModel):
    title: Optional[str] = None
    status: Optional[str] = None
    aspect_ratio: Optional[str] = None
    fps: Optional[int] = None
    bg_color: Optional[str] = None
    export_preset: Optional[str] = None


class TrackPatchReq(BaseModel):
    is_locked: Optional[bool] = None
    is_visible: Optional[bool] = None
    is_muted: Optional[bool] = None
    volume: Optional[float] = None


class ClipCreateReq(BaseModel):
    track_id: int
    media_asset_id: Optional[int] = None
    label: str = "Clip"
    media_type: str = "video"
    storage_key: str = ""
    start_time_sec: float = 0.0
    duration_sec: float = 4.0
    text_content: str = ""
    text_style: Optional[dict] = None


class ClipPatchReq(BaseModel):
    track_id: Optional[int] = None
    label: Optional[str] = None
    start_time_sec: Optional[float] = None
    duration_sec: Optional[float] = None
    trim_in_sec: Optional[float] = None
    trim_out_sec: Optional[float] = None
    position_x: Optional[float] = None
    position_y: Optional[float] = None
    scale: Optional[float] = None
    opacity: Optional[float] = None
    volume: Optional[float] = None
    fade_in_sec: Optional[float] = None
    fade_out_sec: Optional[float] = None
    transition_in: Optional[str] = None
    effect_config: Optional[dict] = None
    text_content: Optional[str] = None
    text_style: Optional[dict] = None


class StockImportReq(BaseModel):
    provider: str
    external_id: str
    title: str
    download_url: str
    thumbnail_url: str = ""
    duration_sec: float = 0.0
    width: int = 0
    height: int = 0
    license_name: str = ""
    attribution: str = ""
    source_url: str = ""


class SplitClipReq(BaseModel):
    at_time_sec: float


def _ser_asset(a: MediaAsset) -> dict:
    return {
        "id": a.id,
        "source_type": a.source_type,
        "media_kind": a.media_kind,
        "title": a.title,
        "tags": a.tags or [],
        "storage_key": a.storage_key,
        "url": f"/api/media/stream/{a.storage_key}" if a.storage_key else None,
        "thumbnail_url": f"/api/media/stream/{a.thumbnail_key}" if a.thumbnail_key else (a.meta or {}).get("external_thumb"),
        "duration_sec": a.duration_sec,
        "width": a.width,
        "height": a.height,
        "mime_type": a.mime_type,
        "size_bytes": a.size_bytes,
        "license_name": a.license_name,
        "attribution": a.attribution,
        "source_url": a.source_url,
        "cost_inr": a.cost_inr,
        "created_at": a.created_at.isoformat(),
    }


def _snapshot_clips(project: EditorProject) -> list[dict[str, Any]]:
    rows = []
    for tr in project.tracks:
        for cl in tr.clips:
            rows.append({
                "track_id": cl.track_id, "media_asset_id": cl.media_asset_id, "scene_id": cl.scene_id,
                "label": cl.label, "media_type": cl.media_type, "storage_key": cl.storage_key,
                "source_provider": cl.source_provider, "license_name": cl.license_name,
                "start_time_sec": cl.start_time_sec, "duration_sec": cl.duration_sec,
                "trim_in_sec": cl.trim_in_sec, "trim_out_sec": cl.trim_out_sec,
                "position_x": cl.position_x, "position_y": cl.position_y, "scale": cl.scale,
                "opacity": cl.opacity, "volume": cl.volume, "fade_in_sec": cl.fade_in_sec,
                "fade_out_sec": cl.fade_out_sec, "transition_in": cl.transition_in,
                "effect_config": copy.deepcopy(cl.effect_config or {}),
                "text_content": cl.text_content, "text_style": copy.deepcopy(cl.text_style or {}),
                "cost_inr": cl.cost_inr, "meta": copy.deepcopy(cl.meta or {}),
            })
    return rows


def _push_undo(project: EditorProject) -> None:
    stack = list(project.undo_stack or [])
    stack.append(_snapshot_clips(project))
    project.undo_stack = stack[-MAX_UNDO:]
    project.redo_stack = []


def _restore_clips(db: Session, project: EditorProject, snapshot: list[dict[str, Any]]) -> None:
    valid_tracks = {t.id for t in project.tracks}
    db.query(EditorClip).filter(EditorClip.project_id == project.id).delete()
    db.flush()
    for item in snapshot:
        if item.get("track_id") not in valid_tracks:
            continue
        db.add(EditorClip(project_id=project.id, **item))
    db.flush()


def _recalc_duration(project: EditorProject) -> None:
    ends = [float(cl.start_time_sec) + float(cl.duration_sec) for tr in project.tracks for cl in tr.clips]
    project.duration_sec = round(max(ends) if ends else 0.0, 2)


def _ser_project(p: EditorProject, include_tracks: bool = False) -> dict:
    out = {
        "id": p.id, "script_id": p.script_id, "title": p.title, "status": p.status,
        "aspect_ratio": p.aspect_ratio, "width": p.width, "height": p.height, "fps": p.fps,
        "duration_sec": p.duration_sec, "bg_color": p.bg_color, "export_preset": p.export_preset,
        "last_video_id": p.last_video_id, "cost_inr": p.cost_inr,
        "can_undo": len(p.undo_stack or []) > 0, "can_redo": len(p.redo_stack or []) > 0,
        "updated_at": p.updated_at.isoformat(),
    }
    if include_tracks:
        out["tracks"] = [
            {
                "id": t.id, "name": t.name, "track_type": t.track_type, "track_order": t.track_order,
                "is_locked": t.is_locked, "is_visible": t.is_visible, "is_muted": t.is_muted, "volume": t.volume,
                "clips": [
                    {
                        "id": c.id, "track_id": c.track_id, "media_asset_id": c.media_asset_id,
                        "scene_id": c.scene_id, "label": c.label, "media_type": c.media_type,
                        "storage_key": c.storage_key,
                        "url": f"/api/media/stream/{c.storage_key}" if c.storage_key else None,
                        "source_provider": c.source_provider, "license_name": c.license_name,
                        "start_time_sec": round(c.start_time_sec, 2), "duration_sec": round(c.duration_sec, 2),
                        "trim_in_sec": round(c.trim_in_sec, 2), "trim_out_sec": round(c.trim_out_sec, 2),
                        "position_x": c.position_x, "position_y": c.position_y, "scale": c.scale,
                        "opacity": c.opacity, "volume": c.volume,
                        "fade_in_sec": c.fade_in_sec, "fade_out_sec": c.fade_out_sec,
                        "transition_in": c.transition_in, "effect_config": c.effect_config or {},
                        "text_content": c.text_content, "text_style": c.text_style or {},
                        "cost_inr": c.cost_inr,
                    }
                    for c in sorted(t.clips, key=lambda x: x.start_time_sec)
                ],
            }
            for t in sorted(p.tracks, key=lambda x: x.track_order)
        ]
    return out


# ---------------- Provider Status & Licensed Stock ----------------

@router.get("/providers/status")
def providers_status(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return {
        "pexels": {"configured": pexels_provider.is_configured(db), "cost_inr": 0.0, "license": "Pexels Free Commercial"},
        "pixabay": {"configured": pixabay_provider.is_configured(db), "cost_inr": 0.0, "license": "Pixabay Free Commercial"},
        "fal_ai": fal_video_provider.get_provider_status(db),
        "uploads": {"configured": True, "cost_inr": 0.0, "formats": ["mp4", "mov", "png", "jpg", "wav", "mp3"]},
    }


@router.get("/stock/search")
def stock_search(
    provider: str = Query("pexels"),
    query: str = Query("software developer office"),
    orientation: str = Query("portrait"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    prov = provider.lower()
    if prov == "pexels":
        return pexels_provider.search_videos(db, query=query, orientation=orientation)
    if prov == "pixabay":
        return pixabay_provider.search_videos(db, query=query)
    raise HTTPException(status_code=400, detail="Unsupported stock provider. Use 'pexels' or 'pixabay'.")


@router.post("/stock/import", status_code=201)
def stock_import(body: StockImportReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    existing = db.query(MediaAsset).filter(MediaAsset.source_type == body.provider, MediaAsset.external_id == body.external_id).first()
    if existing:
        return _ser_asset(existing)
    storage = get_storage()
    work_dir = get_temp_dir("stock_dl")
    try:
        out_mp4 = work_dir / f"{body.provider}_{body.external_id}.mp4"
        with httpx.Client(timeout=60.0, follow_redirects=True) as client:
            r = client.get(body.download_url)
            r.raise_for_status()
            out_mp4.write_bytes(r.content)
        info = probe_media_file(out_mp4)
        key, sz, _ = storage.put_file(out_mp4, f"library/{body.provider}/{body.external_id}.mp4", "video/mp4")
        asset = MediaAsset(
            source_type=body.provider, media_kind="video", title=body.title[:200],
            storage_key=key, duration_sec=round(info["duration_sec"] or body.duration_sec, 2),
            width=info["width"] or body.width, height=info["height"] or body.height,
            mime_type="video/mp4", size_bytes=sz, license_name=body.license_name or f"{body.provider.title()} Free Commercial",
            attribution=body.attribution, source_url=body.source_url, external_id=body.external_id,
            cost_inr=0.0, meta={"external_thumb": body.thumbnail_url},
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
        return _ser_asset(asset)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# ---------------- Media Library ----------------

@router.get("/media")
def list_media(kind: Optional[str] = None, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    q = db.query(MediaAsset).filter(MediaAsset.account_id == acct.id)
    if kind:
        q = q.filter(MediaAsset.media_kind == kind)
    return [_ser_asset(a) for a in q.order_by(MediaAsset.created_at.desc()).limit(100).all()]


@router.post("/media/upload", status_code=201)
async def upload_media(file: UploadFile = File(...), db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    ext = Path(file.filename or "asset.mp4").suffix.lower()
    if ext not in (".mp4", ".mov", ".png", ".jpg", ".jpeg", ".webp", ".wav", ".mp3"):
        raise HTTPException(status_code=400, detail="Unsupported file type. Use mp4/mov/png/jpg/webp/wav/mp3.")
    data = await file.read()
    if not data or len(data) > 250 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File empty or exceeds 250MB limit.")

    kind = "video" if ext in (".mp4", ".mov") else ("audio" if ext in (".wav", ".mp3") else "image")
    storage = get_storage()
    work_dir = get_temp_dir("lib_upload")
    try:
        import re as _re
        import uuid as _uuid
        raw_stem = Path(file.filename or f"upload{ext}").stem
        clean_stem = _re.sub(r"[^A-Za-z0-9_-]+", "_", raw_stem).strip("_")[:60] or "upload"
        safe_name = f"{clean_stem}_{_uuid.uuid4().hex[:6]}{ext}"
        tmp = work_dir / safe_name
        tmp.write_bytes(data)
        info = probe_media_file(tmp) if kind in ("video", "audio") else {"duration_sec": 4.0, "width": 0, "height": 0}
        guessed_mime = file.content_type or ("video/mp4" if ext == ".mp4" else "application/octet-stream")
        key, sz, _ = storage.put_file(tmp, f"library/uploads/{safe_name}", guessed_mime)
        asset = MediaAsset(
            account_id=acct.id,
            source_type="upload", media_kind=kind, title=raw_stem[:180],
            storage_key=key, duration_sec=round(info["duration_sec"] or 4.0, 2),
            width=info.get("width", 0), height=info.get("height", 0),
            mime_type=guessed_mime, size_bytes=sz,
            license_name="User Uploaded / Owned", cost_inr=0.0,
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
        return _ser_asset(asset)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# ---------------- Editor Projects & Multi-Track Timeline ----------------

@router.get("/projects")
def list_projects(db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    return [_ser_project(p, include_tracks=False) for p in db.query(EditorProject).filter(EditorProject.account_id == acct.id).order_by(EditorProject.updated_at.desc()).all()]


@router.post("/projects", status_code=201)
def create_project(body: ProjectCreateReq, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    w, h = (1080, 1920) if body.aspect_ratio == "9:16" else (1920, 1080)
    proj = EditorProject(
        account_id=acct.id,
        title=body.title.strip()[:255] or "Untitled Axisora Project",
        aspect_ratio=body.aspect_ratio if body.aspect_ratio in ("9:16", "16:9") else "9:16",
        width=w, height=h, fps=body.fps if body.fps in (24, 30, 60) else 30,
        bg_color=body.bg_color, export_preset="reels_9x16" if body.aspect_ratio == "9:16" else "youtube_16x9",
        status="Editing",
    )
    db.add(proj)
    db.flush()
    for name, ttype, order in DEFAULT_TRACKS:
        db.add(EditorTrack(project_id=proj.id, name=name, track_type=ttype, track_order=order, volume=0.18 if ttype == "audio_music" else 1.0))
    db.commit()
    db.refresh(proj)
    return _ser_project(proj, include_tracks=True)


@router.post("/projects/from-script/{script_id}", status_code=201)
def create_from_script(script_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    script = db.query(Script).filter(Script.id == script_id).first()
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    storage = get_storage()
    proj = EditorProject(
        script_id=script.id, title=f"{script.title} — Studio Edit",
        aspect_ratio="9:16", width=1080, height=1920, fps=30,
        export_preset="reels_9x16", status="Editing",
    )
    db.add(proj)
    db.flush()
    tmap: dict[str, EditorTrack] = {}
    scenes = sorted(script.scenes, key=lambda s: s.scene_order)
    has_preburned_clips = any(sc.scene_clip_path and storage.exists(sc.scene_clip_path) for sc in scenes)
    for name, ttype, order in DEFAULT_TRACKS:
        # Hide duplicate editable text/caption tracks by default when loading pre-burned scene clips
        # (toggle them visible anytime when swapping in clean raw stock or AI video clips!)
        is_vis = False if (has_preburned_clips and ttype in ("overlay_text", "caption")) else True
        tr = EditorTrack(project_id=proj.id, name=name, track_type=ttype, track_order=order, is_visible=is_vis, volume=0.18 if ttype == "audio_music" else 1.0)
        db.add(tr)
        db.flush()
        tmap[ttype] = tr

    cursor = 0.0
    for sc in scenes:
        dur = max(1.8, float(sc.actual_audio_sec or sc.duration_sec or 4.0))
        if sc.scene_clip_path and storage.exists(sc.scene_clip_path):
            db.add(EditorClip(
                project_id=proj.id, track_id=tmap["video_main"].id, scene_id=sc.id,
                label=f"S{sc.scene_order}: {sc.heading}", media_type="video",
                storage_key=sc.scene_clip_path, start_time_sec=cursor, duration_sec=dur,
                transition_in="fade" if sc.scene_order > 1 else "cut",
                effect_config={"exposure": 0.0, "contrast": 1.04, "saturation": 1.05, "temperature": 0.0, "blur": 0.0, "vignette": False},
            ))
        elif sc.frame_path and storage.exists(sc.frame_path):
            db.add(EditorClip(
                project_id=proj.id, track_id=tmap["video_main"].id, scene_id=sc.id,
                label=f"S{sc.scene_order}: {sc.heading}", media_type="image",
                storage_key=sc.frame_path, start_time_sec=cursor, duration_sec=dur,
                effect_config={"exposure": 0.0, "contrast": 1.0, "saturation": 1.0, "temperature": 0.0, "blur": 0.0, "vignette": False},
            ))
        if sc.audio_path and storage.exists(sc.audio_path):
            db.add(EditorClip(
                project_id=proj.id, track_id=tmap["audio_dialogue"].id, scene_id=sc.id,
                label=f"VO S{sc.scene_order}", media_type="audio",
                storage_key=sc.audio_path, start_time_sec=cursor, duration_sec=dur,
            ))
        if sc.dialogue_text or sc.subtitle_text:
            db.add(EditorClip(
                project_id=proj.id, track_id=tmap["caption"].id, scene_id=sc.id,
                label=f"Cap S{sc.scene_order}", media_type="caption",
                start_time_sec=cursor, duration_sec=dur,
                text_content=(sc.subtitle_text or sc.dialogue_text)[:200],
                text_style={"font_size": 42, "color": "#FFFFFF", "bg_color": "#060B18", "position": "bottom", "bold": True},
            ))
        if sc.on_screen_text:
            db.add(EditorClip(
                project_id=proj.id, track_id=tmap["overlay_text"].id, scene_id=sc.id,
                label=sc.on_screen_text[:40], media_type="text",
                start_time_sec=cursor, duration_sec=min(dur, 3.0),
                text_content=sc.on_screen_text,
                text_style={"font_size": 50, "color": "#FACC15", "bg_color": "#7F1D1D", "position": "top", "bold": True},
            ))
        cursor += dur

    proj.duration_sec = round(cursor, 2)
    db.commit()
    db.refresh(proj)
    return _ser_project(proj, include_tracks=True)


@router.get("/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    p = db.query(EditorProject).filter(EditorProject.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Editor project not found")
    return _ser_project(p, include_tracks=True)


@router.patch("/projects/{project_id}")
def patch_project(project_id: int, body: ProjectPatchReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    p = db.query(EditorProject).filter(EditorProject.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Editor project not found")
    if body.title is not None:
        p.title = body.title.strip()[:255]
    if body.status is not None:
        p.status = body.status
    if body.aspect_ratio in ("9:16", "16:9"):
        p.aspect_ratio = body.aspect_ratio
        p.width, p.height = (1080, 1920) if body.aspect_ratio == "9:16" else (1920, 1080)
        p.export_preset = "reels_9x16" if body.aspect_ratio == "9:16" else "youtube_16x9"
    if body.fps in (24, 30, 60):
        p.fps = body.fps
    if body.bg_color is not None:
        p.bg_color = body.bg_color
    if body.export_preset is not None:
        p.export_preset = body.export_preset
    db.commit()
    db.refresh(p)
    return _ser_project(p, include_tracks=True)


@router.patch("/tracks/{track_id}")
def patch_track(track_id: int, body: TrackPatchReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    tr = db.query(EditorTrack).filter(EditorTrack.id == track_id).first()
    if not tr:
        raise HTTPException(status_code=404, detail="Track not found")
    for k in ("is_locked", "is_visible", "is_muted", "volume"):
        val = getattr(body, k)
        if val is not None:
            setattr(tr, k, val)
    db.commit()
    p = db.query(EditorProject).filter(EditorProject.id == tr.project_id).first()
    return _ser_project(p, include_tracks=True)


@router.post("/projects/{project_id}/clips", status_code=201)
def add_clip(project_id: int, body: ClipCreateReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    p = db.query(EditorProject).filter(EditorProject.id == project_id).first()
    tr = db.query(EditorTrack).filter(EditorTrack.id == body.track_id, EditorTrack.project_id == project_id).first()
    if not p or not tr:
        raise HTTPException(status_code=404, detail="Project or track not found")
    if tr.is_locked:
        raise HTTPException(status_code=400, detail="Track is locked. Unlock it before adding clips.")
    _push_undo(p)
    key = body.storage_key
    mtype = body.media_type
    dur = max(0.3, float(body.duration_sec))
    prov = "local"
    lic = "Axisora Original"
    if body.media_asset_id:
        a = db.query(MediaAsset).filter(MediaAsset.id == body.media_asset_id).first()
        if a:
            key = a.storage_key
            mtype = a.media_kind
            dur = max(0.5, float(a.duration_sec or dur))
            prov = a.source_type
            lic = a.license_name
    cl = EditorClip(
        project_id=project_id, track_id=tr.id, media_asset_id=body.media_asset_id,
        label=body.label[:160], media_type=mtype, storage_key=key, source_provider=prov,
        license_name=lic, start_time_sec=max(0.0, float(body.start_time_sec)), duration_sec=dur,
        text_content=body.text_content, text_style=body.text_style or {},
        effect_config={"exposure": 0.0, "contrast": 1.0, "saturation": 1.0, "temperature": 0.0, "blur": 0.0, "vignette": False},
    )
    db.add(cl)
    db.flush()
    _recalc_duration(p)
    db.commit()
    db.refresh(p)
    return _ser_project(p, include_tracks=True)


@router.patch("/clips/{clip_id}")
def patch_clip(clip_id: int, body: ClipPatchReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    cl = db.query(EditorClip).filter(EditorClip.id == clip_id).first()
    if not cl:
        raise HTTPException(status_code=404, detail="Clip not found")
    p = db.query(EditorProject).filter(EditorProject.id == cl.project_id).first()
    _push_undo(p)
    for k in (
        "track_id", "label", "start_time_sec", "duration_sec", "trim_in_sec", "trim_out_sec",
        "position_x", "position_y", "scale", "opacity", "volume", "fade_in_sec", "fade_out_sec",
        "transition_in", "effect_config", "text_content", "text_style",
    ):
        val = getattr(body, k)
        if val is not None:
            setattr(cl, k, val)
    cl.duration_sec = max(0.3, float(cl.duration_sec))
    cl.start_time_sec = max(0.0, float(cl.start_time_sec))
    db.flush()
    _recalc_duration(p)
    db.commit()
    db.refresh(p)
    return _ser_project(p, include_tracks=True)


@router.post("/clips/{clip_id}/split")
def split_clip(clip_id: int, body: SplitClipReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    cl = db.query(EditorClip).filter(EditorClip.id == clip_id).first()
    if not cl:
        raise HTTPException(status_code=404, detail="Clip not found")
    offset = float(body.at_time_sec) - float(cl.start_time_sec)
    if offset <= 0.25 or offset >= float(cl.duration_sec) - 0.25:
        raise HTTPException(status_code=400, detail="Split playhead must lie inside the selected clip (≥0.25s from edges).")
    p = db.query(EditorProject).filter(EditorProject.id == cl.project_id).first()
    _push_undo(p)
    rem_dur = round(float(cl.duration_sec) - offset, 2)
    cl.duration_sec = round(offset, 2)
    right = EditorClip(
        project_id=cl.project_id, track_id=cl.track_id, media_asset_id=cl.media_asset_id, scene_id=cl.scene_id,
        label=f"{cl.label} (Part 2)"[:160], media_type=cl.media_type, storage_key=cl.storage_key,
        source_provider=cl.source_provider, license_name=cl.license_name,
        start_time_sec=round(float(cl.start_time_sec) + offset, 2), duration_sec=rem_dur,
        trim_in_sec=round(float(cl.trim_in_sec) + offset, 2), trim_out_sec=cl.trim_out_sec,
        position_x=cl.position_x, position_y=cl.position_y, scale=cl.scale, opacity=cl.opacity,
        volume=cl.volume, transition_in="cut", effect_config=copy.deepcopy(cl.effect_config or {}),
        text_content=cl.text_content, text_style=copy.deepcopy(cl.text_style or {}),
    )
    db.add(right)
    db.flush()
    _recalc_duration(p)
    db.commit()
    db.refresh(p)
    return _ser_project(p, include_tracks=True)


@router.post("/clips/{clip_id}/duplicate")
def duplicate_clip(clip_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    cl = db.query(EditorClip).filter(EditorClip.id == clip_id).first()
    if not cl:
        raise HTTPException(status_code=404, detail="Clip not found")
    p = db.query(EditorProject).filter(EditorProject.id == cl.project_id).first()
    _push_undo(p)
    dup = EditorClip(
        project_id=cl.project_id, track_id=cl.track_id, media_asset_id=cl.media_asset_id, scene_id=cl.scene_id,
        label=f"{cl.label} (Copy)"[:160], media_type=cl.media_type, storage_key=cl.storage_key,
        source_provider=cl.source_provider, license_name=cl.license_name,
        start_time_sec=round(float(cl.start_time_sec) + float(cl.duration_sec), 2), duration_sec=cl.duration_sec,
        trim_in_sec=cl.trim_in_sec, trim_out_sec=cl.trim_out_sec,
        position_x=cl.position_x, position_y=cl.position_y, scale=cl.scale, opacity=cl.opacity,
        volume=cl.volume, fade_in_sec=cl.fade_in_sec, fade_out_sec=cl.fade_out_sec,
        transition_in=cl.transition_in, effect_config=copy.deepcopy(cl.effect_config or {}),
        text_content=cl.text_content, text_style=copy.deepcopy(cl.text_style or {}),
    )
    db.add(dup)
    db.flush()
    _recalc_duration(p)
    db.commit()
    db.refresh(p)
    return _ser_project(p, include_tracks=True)


@router.delete("/clips/{clip_id}")
def delete_clip(clip_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    cl = db.query(EditorClip).filter(EditorClip.id == clip_id).first()
    if not cl:
        raise HTTPException(status_code=404, detail="Clip not found")
    p = db.query(EditorProject).filter(EditorProject.id == cl.project_id).first()
    _push_undo(p)
    db.delete(cl)
    db.flush()
    _recalc_duration(p)
    db.commit()
    db.refresh(p)
    return _ser_project(p, include_tracks=True)


@router.post("/projects/{project_id}/undo")
def undo_edit(project_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    p = db.query(EditorProject).filter(EditorProject.id == project_id).first()
    if not p or not (p.undo_stack or []):
        raise HTTPException(status_code=400, detail="Nothing to undo")
    undo = list(p.undo_stack)
    redo = list(p.redo_stack or [])
    redo.append(_snapshot_clips(p))
    prev = undo.pop()
    p.undo_stack = undo
    p.redo_stack = redo[-MAX_UNDO:]
    _restore_clips(db, p, prev)
    _recalc_duration(p)
    db.commit()
    db.refresh(p)
    return _ser_project(p, include_tracks=True)


@router.post("/projects/{project_id}/redo")
def redo_edit(project_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    p = db.query(EditorProject).filter(EditorProject.id == project_id).first()
    if not p or not (p.redo_stack or []):
        raise HTTPException(status_code=400, detail="Nothing to redo")
    undo = list(p.undo_stack or [])
    redo = list(p.redo_stack)
    undo.append(_snapshot_clips(p))
    nxt = redo.pop()
    p.undo_stack = undo[-MAX_UNDO:]
    p.redo_stack = redo
    _restore_clips(db, p, nxt)
    _recalc_duration(p)
    db.commit()
    db.refresh(p)
    return _ser_project(p, include_tracks=True)


@router.post("/projects/{project_id}/export")
def export_project(project_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    p = db.query(EditorProject).filter(EditorProject.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Editor project not found")
    try:
        video = export_editor_project(db, p)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "video_id": video.id,
        "title": video.title,
        "duration_sec": video.duration_sec,
        "width": video.width,
        "height": video.height,
        "qa_score": video.qa_score,
        "qa_passed": video.qa_passed,
        "status": video.status,
        "approval_status": video.approval_status,
        "video_url": f"/api/media/stream/{video.video_storage_key}" if video.video_storage_key else None,
        "cost_inr": float(p.cost_inr or 0.0),
    }
