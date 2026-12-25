"""Add revoked_tokens table for server-side JWT logout revocation.

Revision ID: 0006_revoked_tokens
Revises: 0005_conv_location_context
Create Date: 2026-12-25
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_revoked_tokens"
down_revision = "0005_conv_location_context"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "revoked_tokens",
        sa.Column("jti", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_revoked_tokens_user_id", "revoked_tokens", ["user_id"])
    op.create_index("ix_revoked_tokens_expires_at", "revoked_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_table("revoked_tokens")
