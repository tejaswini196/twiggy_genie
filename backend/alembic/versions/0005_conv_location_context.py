"""Add location_context JSONB column to conversation_sessions.

Revision ID: 0005_conv_location_context
Revises: 0004_addresses_and_pin_cov
Create Date: 2026-12-25
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_conv_location_context"
down_revision = "0004_addresses_and_pin_cov"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversation_sessions", sa.Column("location_context", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("conversation_sessions", "location_context")
