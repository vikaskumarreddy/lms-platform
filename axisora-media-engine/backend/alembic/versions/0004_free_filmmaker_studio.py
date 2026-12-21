"""Free AI Filmmaker Studio: reference_sheets, filmmaker_projects, filmmaker_shots.

Revision ID: 0004_free_filmmaker_studio
Revises: 0003_hooks_covers_and_cinematic
Create Date: 2026-12-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_free_filmmaker_studio"
down_revision: Union[str, None] = "0003_hooks_covers_and_cinematic"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def upgrade() -> None:
    if not _has_table("reference_sheets"):
        op.create_table(
            "reference_sheets",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("kind", sa.String(30), nullable=False, index=True),
            sa.Column("name", sa.String(140), nullable=False),
            sa.Column("slug", sa.String(100), nullable=False, unique=True, index=True),
            sa.Column("view_count", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("style_preset", sa.String(40), nullable=False, server_default="cinematic_3d"),
            sa.Column("lighting_mood", sa.String(80), nullable=False, server_default="dusk_office_warm_teal"),
            sa.Column("outfit_or_prop_rules", sa.Text(), nullable=False, server_default=""),
            sa.Column("single_face_lock", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("prompt_text", sa.Text(), nullable=False, server_default=""),
            sa.Column("negative_prompt", sa.Text(), nullable=False, server_default=""),
            sa.Column("image_storage_key", sa.String(600), nullable=False, server_default=""),
            sa.Column("asset_version", sa.String(40), nullable=False, server_default="v1"),
            sa.Column("is_locked", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not _has_table("filmmaker_projects"):
        op.create_table(
            "filmmaker_projects",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("script_id", sa.Integer(), sa.ForeignKey("scripts.id", ondelete="SET NULL"), nullable=True, index=True),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("look_preset", sa.String(40), nullable=False, server_default="handheld_phone"),
            sa.Column("target_model", sa.String(50), nullable=False, server_default="wan22_ti2v_5b_free"),
            sa.Column("aspect_ratio", sa.String(16), nullable=False, server_default="9:16"),
            sa.Column("lighting_mood", sa.String(80), nullable=False, server_default="dusk_office_warm_teal"),
            sa.Column("reference_order", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("voice_lock_enabled", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("estimated_cost_inr", sa.Float(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(40), nullable=False, server_default="draft", index=True),
            sa.Column("bundle_storage_key", sa.String(600), nullable=False, server_default=""),
            sa.Column("assembled_video_id", sa.Integer(), sa.ForeignKey("videos.id", ondelete="SET NULL"), nullable=True),
            sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not _has_table("filmmaker_shots"):
        op.create_table(
            "filmmaker_shots",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("project_id", sa.Integer(), sa.ForeignKey("filmmaker_projects.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("scene_id", sa.Integer(), sa.ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True),
            sa.Column("shot_order", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("duration_sec", sa.Float(), nullable=False, server_default="5"),
            sa.Column("speaker_slug", sa.String(80), nullable=False, server_default=""),
            sa.Column("dialogue_text", sa.Text(), nullable=False, server_default=""),
            sa.Column("camera_direction", sa.String(80), nullable=False, server_default="handheld_medium"),
            sa.Column("action_beats", sa.Text(), nullable=False, server_default=""),
            sa.Column("dense_prompt", sa.Text(), nullable=False, server_default=""),
            sa.Column("negative_prompt", sa.Text(), nullable=False, server_default=""),
            sa.Column("reference_indices", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("voice_ref_shot_order", sa.Integer(), nullable=True),
            sa.Column("chain_from_last_frame", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("last_frame_storage_key", sa.String(600), nullable=False, server_default=""),
            sa.Column("audio_storage_key", sa.String(600), nullable=False, server_default=""),
            sa.Column("generated_clip_storage_key", sa.String(600), nullable=False, server_default=""),
            sa.Column("clip_source", sa.String(40), nullable=False, server_default="pending"),
            sa.Column("status", sa.String(40), nullable=False, server_default="planned"),
            sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    for tbl in ("filmmaker_shots", "filmmaker_projects", "reference_sheets"):
        if _has_table(tbl):
            op.drop_table(tbl)
