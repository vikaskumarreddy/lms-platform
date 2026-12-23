from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GeneratedAsset(Base):
    __tablename__ = "generated_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    script_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scripts.id", ondelete="SET NULL"), nullable=True, index=True)
    scene_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True, index=True)
    asset_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # audio, image, svg, subtitle, thumbnail, video, bgm, sfx
    storage_backend: Mapped[str] = mapped_column(String(20), default="local", nullable=False)
    storage_key: Mapped[str] = mapped_column(String(600), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), default="application/octet-stream", nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    script_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scripts.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    format_preset: Mapped[str] = mapped_column(String(40), default="reels_9x16", nullable=False)  # reels_9x16, shorts_9x16, youtube_16x9
    width: Mapped[int] = mapped_column(Integer, default=1080, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=1920, nullable=False)
    fps: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    video_storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    thumbnail_storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    subtitle_storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    audio_storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)
    # Lifecycle status matching prompt Section 11
    status: Mapped[str] = mapped_column(String(40), default="Draft", nullable=False, index=True)
    # Draft, Generating, Quality Check, Awaiting Approval, Scheduled, Publishing, Published, Failed, Archived
    qa_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    qa_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    render_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    render_cost_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    metadata_pack: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    video_version_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    metadata_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    render_progress_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    render_stage: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(40), default="Pending Review", nullable=False, index=True)
    # Pending Review, Approved, Rejected, Changes Requested, Invalidated
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    creative_qa_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    technical_qa_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    script: Mapped[Optional["Script"]] = relationship("Script")
    quality_reports: Mapped[list["QualityReport"]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
        order_by="QualityReport.created_at.desc()",
    )
    approvals: Mapped[list["VideoApproval"]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
        order_by="VideoApproval.decided_at.desc()",
    )
    covers: Mapped[list["VideoCover"]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
        order_by="VideoCover.created_at.desc()",
    )


class VideoCover(Base):
    __tablename__ = "video_covers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    platform_format: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # reel_cover_9x16 | youtube_thumb_16x9
    concept_name: Mapped[str] = mapped_column(String(80), default="Crisis Alert", nullable=False)
    headline: Mapped[str] = mapped_column(String(120), nullable=False)
    subline: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    character_slug: Mapped[str] = mapped_column(String(80), default="junior-java-dev", nullable=False)
    secondary_character_slug: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    background_slug: Mapped[str] = mapped_column(String(80), default="prod-monitoring", nullable=False)
    headline_position: Mapped[str] = mapped_column(String(30), default="top", nullable=False)  # top | center | bottom
    logo_position: Mapped[str] = mapped_column(String(30), default="top_right", nullable=False)  # top_left | top_right | bottom_right
    storage_key: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=1080, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=1920, nullable=False)
    score_total: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    video: Mapped["Video"] = relationship(back_populates="covers")


class VideoApproval(Base):
    __tablename__ = "video_approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    video_version_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    metadata_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    decision: Mapped[str] = mapped_column(String(40), nullable=False)  # approved, rejected, changes_requested, invalidated
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decided_by: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    video: Mapped["Video"] = relationship(back_populates="approvals")


class QualityReport(Base):
    __tablename__ = "quality_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)
    overall_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    checks: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    failures: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    ffprobe_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    video: Mapped["Video"] = relationship(back_populates="quality_reports")
