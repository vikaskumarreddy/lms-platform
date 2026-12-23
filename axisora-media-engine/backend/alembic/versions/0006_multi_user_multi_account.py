"""Multi-user & Multi-account (Channel Workspace) isolation with user-scoped credentials.

Revision ID: 0006_multi_user_multi_account
Revises: 0005_video_editor_and_stock
Create Date: 2026-12-23
"""
from alembic import op
import sqlalchemy as sa


revision = "0006_multi_user_multi_account"
down_revision = "0005_video_editor_and_stock"
branch_labels = None
depends_on = None

ACCOUNT_TABLES = [
    "content_categories",
    "series",
    "topics",
    "scripts",
    "generated_assets",
    "videos",
    "platform_accounts",
    "publishing_jobs",
    "media_assets",
    "editor_projects",
    "video_analytics",
    "learning_recommendations",
    "weekly_reports",
    "workflow_executions",
    "api_usage",
    "budget_limits",
    "notifications",
]


def _drop_unique_on_column(table: str, column: str) -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    for uq in insp.get_unique_constraints(table):
        if uq.get("column_names") == [column] and uq.get("name"):
            op.drop_constraint(uq["name"], table, type_="unique")
    for idx in insp.get_indexes(table):
        if idx.get("unique") and idx.get("column_names") == [column] and idx.get("name"):
            op.drop_index(idx["name"], table_name=table)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if "accounts" not in insp.get_table_names():
        op.create_table(
            "accounts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("slug", sa.String(80), nullable=False),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("handle", sa.String(80), nullable=False, server_default=""),
            sa.Column("tagline", sa.String(180), nullable=False, server_default="Learn. Build. Laugh. Grow."),
            sa.Column("accent_color", sa.String(16), nullable=False, server_default="#FF6B2B"),
            sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("meta", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("user_id", "slug", name="uq_account_user_slug"),
        )
        op.create_index("ix_accounts_user_id", "accounts", ["user_id"])
        op.create_index("ix_accounts_slug", "accounts", ["slug"])

    # Create default Account for existing first user (if present)
    first_user = bind.execute(sa.text("SELECT id FROM users ORDER BY id ASC LIMIT 1")).fetchone()
    default_user_id = first_user[0] if first_user else None
    default_account_id = None
    if default_user_id is not None:
        existing_acct = bind.execute(
            sa.text("SELECT id FROM accounts WHERE user_id = :uid ORDER BY is_default DESC, id ASC LIMIT 1"),
            {"uid": default_user_id},
        ).fetchone()
        if existing_acct:
            default_account_id = existing_acct[0]
        else:
            res = bind.execute(
                sa.text(
                    "INSERT INTO accounts (user_id, slug, name, handle, tagline, accent_color, is_default, is_active, meta) "
                    "VALUES (:uid, 'axisora-forge', 'Axisora Forge', '@axisoraforge', 'Learn. Build. Laugh. Grow.', '#FF6B2B', true, true, '{}') "
                    "RETURNING id"
                ),
                {"uid": default_user_id},
            )
            default_account_id = res.fetchone()[0]

    # Add account_id FK to all account-isolated tables + backfill existing rows cleanly
    for tbl in ACCOUNT_TABLES:
        if tbl not in insp.get_table_names():
            continue
        cols = {c["name"] for c in insp.get_columns(tbl)}
        if "account_id" not in cols:
            op.add_column(tbl, sa.Column("account_id", sa.Integer(), nullable=True))
            op.create_foreign_key(f"fk_{tbl}_account_id", tbl, "accounts", ["account_id"], ["id"], ondelete="CASCADE")
            op.create_index(f"ix_{tbl}_account_id", tbl, ["account_id"])
        if default_account_id is not None:
            bind.execute(sa.text(f"UPDATE {tbl} SET account_id = :aid WHERE account_id IS NULL"), {"aid": default_account_id})

    # Swap global unique constraints -> per-account composite uniques
    _drop_unique_on_column("content_categories", "slug")
    if "uq_category_account_slug" not in {u.get("name") for u in insp.get_unique_constraints("content_categories")}:
        op.create_unique_constraint("uq_category_account_slug", "content_categories", ["account_id", "slug"])

    _drop_unique_on_column("series", "slug")
    if "uq_series_account_slug" not in {u.get("name") for u in insp.get_unique_constraints("series")}:
        op.create_unique_constraint("uq_series_account_slug", "series", ["account_id", "slug"])

    _drop_unique_on_column("budget_limits", "scope")
    if "uq_budget_account_scope" not in {u.get("name") for u in insp.get_unique_constraints("budget_limits")}:
        op.create_unique_constraint("uq_budget_account_scope", "budget_limits", ["account_id", "scope"])

    # Add user_id to system_settings (keys & secrets are USER-level, NOT account-level!)
    ss_cols = {c["name"] for c in insp.get_columns("system_settings")}
    if "user_id" not in ss_cols:
        op.add_column("system_settings", sa.Column("user_id", sa.Integer(), nullable=True))
        op.create_foreign_key("fk_system_settings_user_id", "system_settings", "users", ["user_id"], ["id"], ondelete="CASCADE")
        op.create_index("ix_system_settings_user_id", "system_settings", ["user_id"])
    if default_user_id is not None:
        bind.execute(sa.text("UPDATE system_settings SET user_id = :uid WHERE user_id IS NULL"), {"uid": default_user_id})
    _drop_unique_on_column("system_settings", "key")
    if "uq_setting_user_key" not in {u.get("name") for u in insp.get_unique_constraints("system_settings")}:
        op.create_unique_constraint("uq_setting_user_key", "system_settings", ["user_id", "key"])


def downgrade() -> None:
    pass
