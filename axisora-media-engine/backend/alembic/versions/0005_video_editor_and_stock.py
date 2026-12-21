"""Multi-track Video Studio Editor & Media Library tables.

Revision ID: 0005_video_editor_and_stock
Revises: 0004_free_filmmaker_studio
Create Date: 2026-12-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_video_editor_and_stock"
down_revision: Union[str, None] = "0004_free_filmmaker_studio"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def upgrade() -> None:
    if not _has_table("media_assets"):
        op.create_table(
            "media_assets",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("source_type", sa.String(40), nullable=False, index=True),
            sa.Column("media_kind", sa.String(20), nullable=False, index=True),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("storage_key", sa.String(600), nullable=False),
            sa.Column("thumbnail_key", sa.String(600), nullable=False, server_default=""),
            sa.Column("duration_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("width", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("height", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("mime_type", sa.String(100), nullable=False, server_default="application/octet-stream"),
            sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("license_name", sa.String(120), nullable=False, server_default="User Owned"),
            sa.Column("attribution", sa.String(300), nullable=False, server_default=""),
            sa.Column("source_url", sa.String(600), nullable=False, server_default=""),
            sa.Column("external_id", sa.String(120), nullable=False, server_default="", index=True),
            sa.Column("cost_inr", sa.Float(), nullable=False, server_default="0"),
            sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not _has_table("editor_projects"):
        op.create_table(
            "editor_projects",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("script_id", sa.Integer(), sa.ForeignKey("scripts.id", ondelete="SET NULL"), nullable=True, index=True),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("status", sa.String(40), nullable=False, server_default="Editing", index=True),
            sa.Column("aspect_ratio", sa.String(16), nullable=False, server_default="9:16"),
            sa.Column("width", sa.Integer(), nullable=False, server_default="1080"),
            sa.Column("height", sa.Integer(), nullable=False, server_default="1920"),
            sa.Column("fps", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("duration_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("bg_color", sa.String(20), nullable=False, server_default="#070B14"),
            sa.Column("export_preset", sa.String(40), nullable=False, server_default="reels_9x16"),
            sa.Column("last_video_id", sa.Integer(), sa.ForeignKey("videos.id", ondelete="SET NULL"), nullable=True),
            sa.Column("cost_inr", sa.Float(), nullable=False, server_default="0"),
            sa.Column("undo_stack", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("redo_stack", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not _has_table("editor_tracks"):
        op.create_table(
            "editor_tracks",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("project_id", sa.Integer(), sa.ForeignKey("editor_projects.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("name", sa.String(80), nullable=False),
            sa.Column("track_type", sa.String(30), nullable=False, index=True),
            sa.Column("track_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_locked", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("is_visible", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("is_muted", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("volume", sa.Float(), nullable=False, server_default="1"),
        )

    if not _has_table("editor_clips"):
        op.create_table(
            "editor_clips",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("project_id", sa.Integer(), sa.ForeignKey("editor_projects.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("track_id", sa.Integer(), sa.ForeignKey("editor_tracks.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("media_asset_id", sa.Integer(), sa.ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True),
            sa.Column("scene_id", sa.Integer(), sa.ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True),
            sa.Column("label", sa.String(160), nullable=False, server_default="Clip"),
            sa.Column("media_type", sa.String(20), nullable=False),
            sa.Column("storage_key", sa.String(600), nullable=False, server_default=""),
            sa.Column("source_provider", sa.String(40), nullable=False, server_default="local"),
            sa.Column("license_name", sa.String(120), nullable=False, server_default="Axisora Original"),
            sa.Column("start_time_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("duration_sec", sa.Float(), nullable=False, server_default="4"),
            sa.Column("trim_in_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("trim_out_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("position_x", sa.Float(), nullable=False, server_default="0"),
            sa.Column("position_y", sa.Float(), nullable=False, server_default="0"),
            sa.Column("scale", sa.Float(), nullable=False, server_default="1"),
            sa.Column("opacity", sa.Float(), nullable=False, server_default="1"),
            sa.Column("volume", sa.Float(), nullable=False, server_default="1"),
            sa.Column("fade_in_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("fade_out_sec", sa.Float(), nullable=False, server_default="0"),
            sa.Column("transition_in", sa.String(30), nullable=False, server_default="cut"),
            sa.Column("effect_config", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("text_content", sa.Text(), nullable=False, server_default=""),
            sa.Column("text_style", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("cost_inr", sa.Float(), nullable=False, server_default="0"),
            sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    for tbl in ("editor_clips", "editor_tracks", "editor_projects", "media_assets"):
        if _has_table(tbl):
            op.drop_table(tbl)
