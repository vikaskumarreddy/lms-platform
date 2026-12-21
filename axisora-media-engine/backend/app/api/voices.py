import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.content import PronunciationEntry, Scene, VoiceProfile
from app.models.user import User
from app.services.storage import get_storage, get_temp_dir
from app.services.tts_engine import synthesize_dialogue

router = APIRouter(prefix="/api/voices", tags=["voices"])


class VoicePreviewReq(BaseModel):
    voice_profile_id: int
    text: str
    speaking_rate: Optional[str] = None
    pitch: Optional[str] = None
    emotion: str = "neutral"
    pause_after_ms: int = 200


class PronunciationReq(BaseModel):
    term: str
    phonetic_en: str = ""
    phonetic_te: str = ""
    notes: str = ""


class VoiceProfileUpdate(BaseModel):
    speaking_rate: Optional[str] = None
    pitch: Optional[str] = None
    style_notes: Optional[str] = None
    sample_text: Optional[str] = None
    is_active: Optional[bool] = None


@router.get("")
def list_voices(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(VoiceProfile).order_by(VoiceProfile.id).all()
    return [
        {
            "id": v.id,
            "slug": v.slug,
            "name": v.name,
            "provider": v.provider,
            "voice_id": v.voice_id,
            "language": v.language,
            "gender": v.gender,
            "speaking_rate": v.speaking_rate,
            "pitch": v.pitch,
            "style_notes": v.style_notes,
            "sample_text": v.sample_text,
            "consent_verified": v.consent_verified,
            "is_active": v.is_active,
        }
        for v in rows
    ]


@router.patch("/{voice_id}")
def update_voice(
    voice_id: int,
    body: VoiceProfileUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    vp = db.query(VoiceProfile).filter(VoiceProfile.id == voice_id).first()
    if not vp:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(vp, k, v)
    db.commit()
    return {"id": vp.id, "speaking_rate": vp.speaking_rate, "pitch": vp.pitch}


@router.post("/preview")
def preview_voice(
    body: VoicePreviewReq,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    vp = db.query(VoiceProfile).filter(VoiceProfile.id == body.voice_profile_id).first()
    if not vp:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    tmp_wav = get_temp_dir("voice_previews") / f"preview_{uuid.uuid4().hex[:10]}.wav"
    meta = synthesize_dialogue(
        db=db,
        text=body.text[:500],
        out_wav=tmp_wav,
        voice_profile=vp,
        override_rate=body.speaking_rate,
        override_pitch=body.pitch,
        emotion=body.emotion,
        pause_after_ms=body.pause_after_ms,
    )
    storage = get_storage()
    key, size, _ = storage.put_file(tmp_wav, f"previews/{tmp_wav.name}", "audio/wav")
    tmp_wav.unlink(missing_ok=True)
    return {
        "audio_url": f"/api/media/stream/{key}",
        "duration_sec": meta["duration_sec"],
        "provider_used": meta["provider_used"],
        "size_bytes": size,
    }


@router.post("/scene/{scene_id}/generate")
def regenerate_scene_audio(
    scene_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    scene = db.query(Scene).filter(Scene.id == scene_id).first()
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    vp = db.query(VoiceProfile).filter(VoiceProfile.id == scene.voice_profile_id).first() if scene.voice_profile_id else None
    tmp_wav = get_temp_dir("scene_audio") / f"scene_{scene.id}_{uuid.uuid4().hex[:8]}.wav"
    meta = synthesize_dialogue(db=db, text=scene.dialogue_text, out_wav=tmp_wav, voice_profile=vp, pause_after_ms=scene.pause_after_ms)
    storage = get_storage()
    key, _, _ = storage.put_file(tmp_wav, f"scenes/{scene.id}/dialogue.wav", "audio/wav")
    tmp_wav.unlink(missing_ok=True)
    scene.audio_path = key
    scene.actual_audio_sec = meta["duration_sec"]
    db.commit()
    return {"scene_id": scene.id, "audio_url": f"/api/media/stream/{key}", "duration_sec": meta["duration_sec"], "provider_used": meta["provider_used"]}


@router.get("/pronunciation/list")
def list_pronunciations(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(PronunciationEntry).order_by(PronunciationEntry.term).all()
    return [{"id": r.id, "term": r.term, "phonetic_en": r.phonetic_en, "phonetic_te": r.phonetic_te, "notes": r.notes, "is_active": r.is_active} for r in rows]


@router.post("/pronunciation", status_code=201)
def add_pronunciation(body: PronunciationReq, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    existing = db.query(PronunciationEntry).filter(PronunciationEntry.term == body.term.strip()).first()
    if existing:
        existing.phonetic_en = body.phonetic_en
        existing.phonetic_te = body.phonetic_te
        existing.notes = body.notes
        db.commit()
        return {"id": existing.id, "term": existing.term}
    entry = PronunciationEntry(term=body.term.strip(), phonetic_en=body.phonetic_en, phonetic_te=body.phonetic_te, notes=body.notes)
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return {"id": entry.id, "term": entry.term}


@router.delete("/pronunciation/{entry_id}")
def delete_pronunciation(entry_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    row = db.query(PronunciationEntry).filter(PronunciationEntry.id == entry_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Entry not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}
