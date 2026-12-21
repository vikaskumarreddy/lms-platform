"""Video quality upgrade: story arc, animation actions, lip-sync, multi-line dialogue, pronunciation dict, versioned approvals.

Revision ID: 0002_video_quality_upgrade
Revises: 0001_initial_schema
Create Date: 2026-12-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_video_quality_upgrade"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, col: str) -> bool:
    insp = sa.inspect(op.get_bind())
    return any(c["name"] == col for c in insp.get_columns(table))


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def upgrade() -> None:
    # scripts upgrades
    for col_name, col in [
        ("story_arc", sa.Column("story_arc", sa.JSON(), nullable=False, server_default="{}")),
        ("story_validation", sa.Column("story_validation", sa.JSON(), nullable=False, server_default="{}")),
        ("subtitle_style", sa.Column("subtitle_style", sa.String(40), nullable=False, server_default="comedy")),
        ("audio_mix", sa.Column("audio_mix", sa.JSON(), nullable=False, server_default='{"dialogue_gain": 1.0, "bgm_gain": 0.16, "sfx_gain": 0.42}')),
    ]:
        if not _has_column("scripts", col_name):
            op.add_column("scripts", col)

    # scenes upgrades
    for col_name, col in [
        ("location", sa.Column("location", sa.String(120), nullable=False, server_default="")),
        ("shot_type", sa.Column("shot_type", sa.String(40), nullable=False, server_default="medium")),
        ("camera_direction", sa.Column("camera_direction", sa.String(60), nullable=False, server_default="zoom_in")),
        ("character_action", sa.Column("character_action", sa.String(40), nullable=False, server_default="talk")),
        ("secondary_character_action", sa.Column("secondary_character_action", sa.String(40), nullable=False, server_default="idle")),
        ("character_position", sa.Column("character_position", sa.String(30), nullable=False, server_default="center")),
        ("emotion", sa.Column("emotion", sa.String(40), nullable=False, server_default="neutral")),
        ("transition_out", sa.Column("transition_out", sa.String(30), nullable=False, server_default="cut")),
        ("on_screen_text", sa.Column("on_screen_text", sa.String(255), nullable=False, server_default="")),
        ("dialogue_lines", sa.Column("dialogue_lines", sa.JSON(), nullable=False, server_default="[]")),
        ("lip_sync_data", sa.Column("lip_sync_data", sa.JSON(), nullable=False, server_default="[]")),
        ("music_cue", sa.Column("music_cue", sa.String(60), nullable=False, server_default="comedy")),
        ("required_assets", sa.Column("required_assets", sa.JSON(), nullable=False, server_default="[]")),
        ("highlight_keywords", sa.Column("highlight_keywords", sa.JSON(), nullable=False, server_default="[]")),
        ("scene_clip_path", sa.Column("scene_clip_path", sa.String(500), nullable=False, server_default="")),
    ]:
        if not _has_column("scenes", col_name):
            op.add_column("scenes", col)

    # videos upgrades
    for col_name, col in [
        ("version_number", sa.Column("version_number", sa.Integer(), nullable=False, server_default="1")),
        ("video_version_hash", sa.Column("video_version_hash", sa.String(64), nullable=False, server_default="")),
        ("metadata_hash", sa.Column("metadata_hash", sa.String(64), nullable=False, server_default="")),
        ("render_progress_pct", sa.Column("render_progress_pct", sa.Float(), nullable=False, server_default="0")),
        ("render_stage", sa.Column("render_stage", sa.String(100), nullable=False, server_default="")),
        ("approval_status", sa.Column("approval_status", sa.String(40), nullable=False, server_default="Pending Review")),
        ("approved_at", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True)),
        ("approved_by", sa.Column("approved_by", sa.String(120), nullable=False, server_default="")),
        ("creative_qa_score", sa.Column("creative_qa_score", sa.Float(), nullable=False, server_default="0")),
        ("technical_qa_score", sa.Column("technical_qa_score", sa.Float(), nullable=False, server_default="0")),
    ]:
        if not _has_column("videos", col_name):
            op.add_column("videos", col)

    if not _has_table("video_approvals"):
        op.create_table(
            "video_approvals",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("video_id", sa.Integer(), sa.ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("video_version_hash", sa.String(64), nullable=False, server_default=""),
            sa.Column("metadata_hash", sa.String(64), nullable=False, server_default=""),
            sa.Column("decision", sa.String(40), nullable=False),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("decided_by", sa.String(120), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False, index=True),
        )

    if not _has_table("pronunciation_entries"):
        op.create_table(
            "pronunciation_entries",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("term", sa.String(120), nullable=False, unique=True, index=True),
            sa.Column("phonetic_en", sa.String(200), nullable=False, server_default=""),
            sa.Column("phonetic_te", sa.String(200), nullable=False, server_default=""),
            sa.Column("notes", sa.String(255), nullable=False, server_default=""),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    if _has_table("pronunciation_entries"):
        op.drop_table("pronunciation_entries")
    if _has_table("video_approvals"):
        op.drop_table("video_approvals")
