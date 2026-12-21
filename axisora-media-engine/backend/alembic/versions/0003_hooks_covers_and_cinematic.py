"""Hook-first fields, character reference assets, rewind flashback flag, and separate video_covers table.

Revision ID: 0003_hooks_covers_and_cinematic
Revises: 0002_video_quality_upgrade
Create Date: 2026-12-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_hooks_covers_and_cinematic"
down_revision: Union[str, None] = "0002_video_quality_upgrade"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, col: str) -> bool:
    insp = sa.inspect(op.get_bind())
    return any(c["name"] == col for c in insp.get_columns(table))


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def upgrade() -> None:
    for col_name, col in [
        ("reference_asset_path", sa.Column("reference_asset_path", sa.String(500), nullable=False, server_default="")),
        ("asset_version", sa.Column("asset_version", sa.String(40), nullable=False, server_default="v2-cinematic-shaded")),
    ]:
        if not _has_column("characters", col_name):
            op.add_column("characters", col)

    for col_name, col in [
        ("hook_style", sa.Column("hook_style", sa.String(50), nullable=False, server_default="problem_first")),
        ("hook_candidates", sa.Column("hook_candidates", sa.JSON(), nullable=False, server_default="[]")),
        ("selected_hook_index", sa.Column("selected_hook_index", sa.Integer(), nullable=False, server_default="0")),
    ]:
        if not _has_column("scripts", col_name):
            op.add_column("scripts", col)

    if not _has_column("scenes", "is_rewind_flashback"):
        op.add_column("scenes", sa.Column("is_rewind_flashback", sa.Boolean(), nullable=False, server_default="false"))

    if not _has_table("video_covers"):
        op.create_table(
            "video_covers",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("video_id", sa.Integer(), sa.ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("platform_format", sa.String(40), nullable=False, index=True),
            sa.Column("concept_name", sa.String(80), nullable=False, server_default="Crisis Alert"),
            sa.Column("headline", sa.String(120), nullable=False),
            sa.Column("subline", sa.String(120), nullable=False, server_default=""),
            sa.Column("character_slug", sa.String(80), nullable=False, server_default="junior-java-dev"),
            sa.Column("secondary_character_slug", sa.String(80), nullable=False, server_default=""),
            sa.Column("background_slug", sa.String(80), nullable=False, server_default="prod-monitoring"),
            sa.Column("headline_position", sa.String(30), nullable=False, server_default="top"),
            sa.Column("logo_position", sa.String(30), nullable=False, server_default="top_right"),
            sa.Column("storage_key", sa.String(600), nullable=False, server_default=""),
            sa.Column("width", sa.Integer(), nullable=False, server_default="1080"),
            sa.Column("height", sa.Integer(), nullable=False, server_default="1920"),
            sa.Column("score_total", sa.Float(), nullable=False, server_default="0"),
            sa.Column("is_selected", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    if _has_table("video_covers"):
        op.drop_table("video_covers")
