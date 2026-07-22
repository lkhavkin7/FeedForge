"""Phase 1 security spine: users, user_accounts, session_tokens,
subscription_preferences, audit_entries.

Revision ID: 0001
Revises:
Create Date: 2026-07-21

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(60), nullable=False),
        sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("account_status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("lockout_expiry", sa.DateTime(timezone=True), nullable=True),
        sa.Column("role", sa.String(10), nullable=False, server_default="USER"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("account_status IN ('ACTIVE','LOCKED','DEACTIVATED')", name="ck_users_account_status"),
        sa.CheckConstraint("role IN ('USER','ADMIN')", name="ck_users_role"),
    )
    op.create_index("ix_users_email", "users", ["email"])

    op.create_table(
        "user_accounts",
        sa.Column("account_id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("last_login", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivery_method", sa.String(10), nullable=False, server_default="EMAIL"),
        sa.CheckConstraint("delivery_method IN ('EMAIL','DASHBOARD')", name="ck_user_accounts_delivery_method"),
    )

    op.create_table(
        "session_tokens",
        sa.Column("token_id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("token_value", sa.String(64), nullable=False, unique=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_valid", sa.Boolean(), nullable=False, server_default="true"),
    )
    op.create_index("ix_session_tokens_user_id", "session_tokens", ["user_id"])
    op.create_index("ix_session_tokens_token_value", "session_tokens", ["token_value"])

    op.create_table(
        "subscription_preferences",
        sa.Column("preference_id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, unique=True),
        sa.Column("sectors", sa.ARRAY(sa.String(20)), nullable=False, server_default="{}"),
        sa.Column("delivery_method", sa.String(10), nullable=False, server_default="EMAIL"),
        sa.CheckConstraint("delivery_method IN ('EMAIL','DASHBOARD')", name="ck_subscription_preferences_delivery_method"),
    )

    op.create_table(
        "audit_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("type", sa.String(64), nullable=False),
        sa.Column("details", sa.String(512), nullable=False),
        sa.Column("actor", sa.String(255), nullable=False),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_audit_entries_type", "audit_entries", ["type"])
    op.create_index("ix_audit_entries_actor", "audit_entries", ["actor"])
    op.create_index("ix_audit_entries_timestamp", "audit_entries", ["timestamp"])


def downgrade() -> None:
    op.drop_table("audit_entries")
    op.drop_table("subscription_preferences")
    op.drop_table("session_tokens")
    op.drop_table("user_accounts")
    op.drop_table("users")
