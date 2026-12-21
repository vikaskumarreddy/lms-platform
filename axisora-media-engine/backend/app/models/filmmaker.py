from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ReferenceSheet(Base):
    """Consistent multi-view reference sheets (inspired by Sheet Maker workflow):
    - character: 3 views (headless front outfit + back + single face portrait)
    - prop: 3 views (exact counts/colors, no text/labels)
    - location: 2 views (matched lighting, clutter-free, dynamic subjects omitted)
    """

    __tablename__ = "reference_sheets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # character | prop | location
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    view_count: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    style_preset: Mapped[str] = mapped_column(String(40), default="cinematic_3d", nullable=False)  # photorealistic | cinematic_3d | handheld_phone
    lighting_mood: Mapped[str] = mapped_column(String(80), default="dusk_office_warm_teal", nullable=False)
    outfit_or_prop_rules: Mapped[str] = mapped_column(Text, default="", nullable=False)
    single_face_lock: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    prompt_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    negative_prompt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    image_storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    asset_version: Mapped[str] = mapped_column(String(40), default="v1", nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class FilmmakerProject(Base):
    """Free multi-shot continuity filmmaking project with strict reference ordering & cloud GPU bundle export."""

    __tablename__ = "filmmaker_projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scripts.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    look_preset: Mapped[str] = mapped_column(String(40), default="handheld_phone", nullable=False)  # handheld_phone | cinematic_3d | cinematic_film
    target_model: Mapped[str] = mapped_column(String(50), default="wan22_ti2v_5b_free", nullable=False)  # wan22_ti2v_5b_free | ltx_video_free | liveportrait_free | local_cpu_rig
    aspect_ratio: Mapped[str] = mapped_column(String(16), default="9:16", nullable=False)  # 9:16 | 16:9
    lighting_mood: Mapped[str] = mapped_column(String(80), default="dusk_office_warm_teal", nullable=False)
    reference_order: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # Ordered list of ReferenceSheet IDs
    voice_lock_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    estimated_cost_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False, index=True)  # draft | bundle_ready | clips_imported | assembled
    bundle_storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    assembled_video_id: Mapped[Optional[int]] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"), nullable=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    shots: Mapped[list["FilmmakerShot"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="FilmmakerShot.shot_order.asc()",
    )


class FilmmakerShot(Base):
    """Individual shot with dense chronological prompt, ordered references, @voice_ref & last-frame chaining."""

    __tablename__ = "filmmaker_shots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("filmmaker_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    scene_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True)
    shot_order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    speaker_slug: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    dialogue_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    camera_direction: Mapped[str] = mapped_column(String(80), default="handheld_medium", nullable=False)
    action_beats: Mapped[str] = mapped_column(Text, default="", nullable=False)
    dense_prompt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    negative_prompt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reference_indices: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # 1-based indexes matching project.reference_order
    voice_ref_shot_order: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    chain_from_last_frame: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_frame_storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    audio_storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    generated_clip_storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    clip_source: Mapped[str] = mapped_column(String(40), default="pending", nullable=False)  # pending | imported_gpu | local_cpu
    status: Mapped[str] = mapped_column(String(40), default="planned", nullable=False)  # planned | exported | clip_imported
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped["FilmmakerProject"] = relationship(back_populates="shots")
