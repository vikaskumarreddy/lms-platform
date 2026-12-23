from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MediaAsset(Base):
    """Searchable Media Library asset (user uploads, licensed Pexels/Pixabay stock, AI clips, audio)."""

    __tablename__ = "media_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    # upload | pexels | pixabay | ai_video | scene_frame | code_card | audio | sfx
    media_kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # video | image | audio
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(600), nullable=False)
    thumbnail_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), default="application/octet-stream", nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    license_name: Mapped[str] = mapped_column(String(120), default="User Owned", nullable=False)
    attribution: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    external_id: Mapped[str] = mapped_column(String(120), default="", nullable=False, index=True)
    cost_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EditorProject(Base):
    """Persistent multi-track video editing project inspired by YouTube Create."""

    __tablename__ = "editor_projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    script_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scripts.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="Editing", nullable=False, index=True)
    # Topic proposed | Topic approved | Script generated | Storyboard ready | Generation in progress | Editing | QA pending | Approval pending | Approved | Published | Archived
    aspect_ratio: Mapped[str] = mapped_column(String(16), default="9:16", nullable=False)  # 9:16 | 16:9
    width: Mapped[int] = mapped_column(Integer, default=1080, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=1920, nullable=False)
    fps: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    bg_color: Mapped[str] = mapped_column(String(20), default="#070B14", nullable=False)
    export_preset: Mapped[str] = mapped_column(String(40), default="reels_9x16", nullable=False)
    last_video_id: Mapped[Optional[int]] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"), nullable=True)
    cost_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    undo_stack: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    redo_stack: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    tracks: Mapped[list["EditorTrack"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="EditorTrack.track_order.asc()",
    )


class EditorTrack(Base):
    __tablename__ = "editor_tracks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("editor_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    track_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    # video_main | video_broll | overlay_text | caption | audio_dialogue | audio_music | audio_sfx
    track_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_muted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    volume: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    project: Mapped["EditorProject"] = relationship(back_populates="tracks")
    clips: Mapped[list["EditorClip"]] = relationship(
        back_populates="track",
        cascade="all, delete-orphan",
        order_by="EditorClip.start_time_sec.asc()",
    )


class EditorClip(Base):
    __tablename__ = "editor_clips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("editor_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("editor_tracks.id", ondelete="CASCADE"), nullable=False, index=True)
    media_asset_id: Mapped[Optional[int]] = mapped_column(ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True)
    scene_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True)
    label: Mapped[str] = mapped_column(String(160), default="Clip", nullable=False)
    media_type: Mapped[str] = mapped_column(String(20), nullable=False)  # video | image | audio | text | caption
    storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    source_provider: Mapped[str] = mapped_column(String(40), default="local", nullable=False)
    license_name: Mapped[str] = mapped_column(String(120), default="Axisora Original", nullable=False)
    start_time_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, default=4.0, nullable=False)
    trim_in_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    trim_out_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    position_x: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    position_y: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    scale: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    opacity: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    volume: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    fade_in_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    fade_out_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    transition_in: Mapped[str] = mapped_column(String(30), default="cut", nullable=False)  # cut | fade | dissolve | wipe | zoom
    effect_config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # {exposure: 0, contrast: 1.0, saturation: 1.0, temperature: 0, blur: 0, vignette: false}
    text_content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    text_style: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # {font_size: 46, color: "#FFFFFF", highlight_color: "#FACC15", bg_color: "#050914", position: "bottom", bold: true}
    cost_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    track: Mapped["EditorTrack"] = relationship(back_populates="clips")
