from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ContentCategory(Base):
    __tablename__ = "content_categories"
    __table_args__ = (UniqueConstraint("account_id", "slug", name="uq_category_account_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    color_hex: Mapped[str] = mapped_column(String(16), default="#FF6B2B", nullable=False)
    icon: Mapped[str] = mapped_column(String(50), default="sparkles", nullable=False)
    target_audience: Mapped[str] = mapped_column(String(255), default="Indian engineering students & developers", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    default_duration_sec: Mapped[int] = mapped_column(Integer, default=55, nullable=False)
    default_language: Mapped[str] = mapped_column(String(30), default="telugu-english", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    series: Mapped[list["Series"]] = relationship(back_populates="category", cascade="all, delete-orphan")


class Series(Base):
    __tablename__ = "series"
    __table_args__ = (UniqueConstraint("account_id", "slug", name="uq_series_account_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("content_categories.id", ondelete="CASCADE"), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    prompt_template: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tone: Mapped[str] = mapped_column(String(80), default="funny, relatable, conversational", nullable=False)
    default_duration_sec: Mapped[int] = mapped_column(Integer, default=55, nullable=False)
    default_language: Mapped[str] = mapped_column(String(30), default="telugu-english", nullable=False)
    default_background_slug: Mapped[str] = mapped_column(String(80), default="dev-office", nullable=False)
    default_characters: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    example_concepts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    category: Mapped["ContentCategory"] = relationship(back_populates="series")


class ResearchSource(Base):
    __tablename__ = "research_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), default="rss", nullable=False)  # rss, hn_api, github_api, devto_api, arxiv_api, manual
    url: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    credibility_score: Mapped[float] = mapped_column(Float, default=0.8, nullable=False)
    category_slug: Mapped[str] = mapped_column(String(80), default="technology-trends", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("content_categories.id", ondelete="SET NULL"), nullable=True, index=True)
    series_id: Mapped[Optional[int]] = mapped_column(ForeignKey("series.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    key_facts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    source_url: Mapped[str] = mapped_column(String(700), default="", nullable=False)
    source_name: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    corroborating_sources: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(40), default="unverified", nullable=False)  # verified, partial, unverified, evergreen
    fingerprint: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)

    # Scoring breakdown (0-100)
    score_total: Mapped[float] = mapped_column(Float, default=0.0, nullable=False, index=True)
    score_relevance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_educational: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_entertainment: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_timeliness: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_shareability: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_credibility: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    duplicate_similarity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    status: Mapped[str] = mapped_column(String(40), default="discovered", nullable=False, index=True)  # discovered, approved, rejected, scripted, published, duplicate
    created_by: Mapped[str] = mapped_column(String(40), default="research_agent", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class VoiceProfile(Base):
    __tablename__ = "voice_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), default="edge_tts", nullable=False)  # edge_tts, espeak_ng, azure, elevenlabs, openai
    voice_id: Mapped[str] = mapped_column(String(150), nullable=False)
    language: Mapped[str] = mapped_column(String(30), default="en-IN", nullable=False)
    gender: Mapped[str] = mapped_column(String(20), default="male", nullable=False)
    speaking_rate: Mapped[str] = mapped_column(String(20), default="+4%", nullable=False)
    pitch: Mapped[str] = mapped_column(String(20), default="+0Hz", nullable=False)
    style_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sample_text: Mapped[str] = mapped_column(Text, default="Namaskaram! Welcome to Axisora Forge. Learn, Build, Laugh, Grow!", nullable=False)
    consent_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Character(Base):
    __tablename__ = "characters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    personality: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    appearance: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    expressions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    animation_presets: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    voice_profile_id: Mapped[Optional[int]] = mapped_column(ForeignKey("voice_profiles.id", ondelete="SET NULL"), nullable=True)
    reference_asset_path: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    asset_version: Mapped[str] = mapped_column(String(40), default="v2-cinematic-shaded", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    voice_profile: Mapped[Optional["VoiceProfile"]] = relationship()


class Background(Base):
    __tablename__ = "backgrounds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    theme_palette: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    svg_style: Mapped[str] = mapped_column(String(60), default="dev-office", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Script(Base):
    __tablename__ = "scripts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    topic_id: Mapped[Optional[int]] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("content_categories.id", ondelete="SET NULL"), nullable=True, index=True)
    series_id: Mapped[Optional[int]] = mapped_column(ForeignKey("series.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    target_audience: Mapped[str] = mapped_column(String(255), default="Indian engineering students and software developers", nullable=False)
    content_objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    language: Mapped[str] = mapped_column(String(30), default="telugu-english", nullable=False)
    target_duration_sec: Mapped[int] = mapped_column(Integer, default=55, nullable=False)
    hook: Mapped[str] = mapped_column(Text, default="", nullable=False)
    full_dialogue: Mapped[str] = mapped_column(Text, default="", nullable=False)
    closing_statement: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cta: Mapped[str] = mapped_column(Text, default="Follow @axisoraforge for more tech comedy and engineering breakdowns!", nullable=False)
    supporting_sources: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    metadata_pack: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # yt_title, ig_caption, description, hashtags, tags
    current_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    ai_provider_used: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    story_arc: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    story_validation: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    subtitle_style: Mapped[str] = mapped_column(String(40), default="comedy", nullable=False)  # educational, comedy, word_emphasis, character_dialogue
    audio_mix: Mapped[dict] = mapped_column(JSON, default=lambda: {"dialogue_gain": 1.0, "bgm_gain": 0.16, "sfx_gain": 0.42}, nullable=False)
    hook_style: Mapped[str] = mapped_column(String(50), default="problem_first", nullable=False)
    hook_candidates: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    selected_hook_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False, index=True)  # draft, approved, rendering, rendered, archived
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    category: Mapped[Optional["ContentCategory"]] = relationship()
    series: Mapped[Optional["Series"]] = relationship()
    scenes: Mapped[list["Scene"]] = relationship(
        back_populates="script",
        cascade="all, delete-orphan",
        order_by="Scene.scene_order",
    )
    versions: Mapped[list["ScriptVersion"]] = relationship(
        back_populates="script",
        cascade="all, delete-orphan",
        order_by="ScriptVersion.version_number.desc()",
    )


class ScriptVersion(Base):
    __tablename__ = "script_versions"
    __table_args__ = (UniqueConstraint("script_id", "version_number", name="uq_script_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    change_summary: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), default="system", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    script: Mapped["Script"] = relationship(back_populates="versions")


class Scene(Base):
    __tablename__ = "scenes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True)
    scene_order: Mapped[int] = mapped_column(Integer, nullable=False)
    heading: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    visual_instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    background_slug: Mapped[str] = mapped_column(String(80), default="dev-office", nullable=False)
    character_slug: Mapped[str] = mapped_column(String(80), default="junior-java-dev", nullable=False)
    secondary_character_slug: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    expression: Mapped[str] = mapped_column(String(40), default="neutral", nullable=False)
    animation_preset: Mapped[str] = mapped_column(String(40), default="slide_up", nullable=False)
    visual_type: Mapped[str] = mapped_column(String(40), default="character", nullable=False)  # character, code, diagram, terminal, browser, title_card
    code_snippet: Mapped[str] = mapped_column(Text, default="", nullable=False)
    dialogue_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    voice_instructions: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    voice_profile_id: Mapped[Optional[int]] = mapped_column(ForeignKey("voice_profiles.id", ondelete="SET NULL"), nullable=True)
    sound_effect: Mapped[str] = mapped_column(String(60), default="", nullable=False)  # whoosh, pop, error_buzz, typing, laugh_sting, ding, vine_boom, none
    subtitle_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    pause_after_ms: Mapped[int] = mapped_column(Integer, default=220, nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, default=6.0, nullable=False)
    audio_path: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    actual_audio_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    frame_path: Mapped[str] = mapped_column(String(500), default="", nullable=False)

    # Upgraded animation, storyboard, camera, multi-speaker & lip-sync fields
    location: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    shot_type: Mapped[str] = mapped_column(String(40), default="medium", nullable=False)
    camera_direction: Mapped[str] = mapped_column(String(60), default="zoom_in", nullable=False)
    character_action: Mapped[str] = mapped_column(String(40), default="talk", nullable=False)
    secondary_character_action: Mapped[str] = mapped_column(String(40), default="idle", nullable=False)
    character_position: Mapped[str] = mapped_column(String(30), default="center", nullable=False)
    emotion: Mapped[str] = mapped_column(String(40), default="neutral", nullable=False)
    transition_out: Mapped[str] = mapped_column(String(30), default="cut", nullable=False)
    on_screen_text: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    dialogue_lines: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    lip_sync_data: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    music_cue: Mapped[str] = mapped_column(String(60), default="comedy", nullable=False)
    required_assets: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    highlight_keywords: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    scene_clip_path: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    is_rewind_flashback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    script: Mapped["Script"] = relationship(back_populates="scenes")


class PronunciationEntry(Base):
    __tablename__ = "pronunciation_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    term: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    phonetic_en: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    phonetic_te: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    notes: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
