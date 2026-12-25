"""Add budget range columns to user_preferences and cart_idempotency_records table.

Revision ID: 0003_budget_prefs_and_idempotency
Revises: 0002_conversation_and_preferences
Create Date: 2026-12-21
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_budget_prefs_and_idempotency"
down_revision = "0002_conversation_and_preferences"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("user_preferences", sa.Column("preferred_budget_min", sa.Integer(), nullable=True))
    op.add_column("user_preferences", sa.Column("preferred_budget_max", sa.Integer(), nullable=True))

    op.create_table(
        "cart_idempotency_records",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("cart_id", sa.String(length=36), sa.ForeignKey("carts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idempotency_key", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("cart_id", "idempotency_key", name="uq_cart_idempotency_key"),
    )
    op.create_index("ix_cart_idempotency_records_cart_id", "cart_idempotency_records", ["cart_id"])


def downgrade() -> None:
    op.drop_table("cart_idempotency_records")
    op.drop_column("user_preferences", "preferred_budget_max")
    op.drop_column("user_preferences", "preferred_budget_min")
