"""Add user_addresses, restaurant_pin_coverage, and order delivery PIN columns.

Revision ID: 0004_addresses_and_pin_cov
Revises: 0003_budget_and_idempotency
Create Date: 2026-12-25
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_addresses_and_pin_cov"
down_revision = "0003_budget_and_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_addresses",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_name", sa.String(length=120), nullable=False),
        sa.Column("mobile_number", sa.String(length=20), nullable=False),
        sa.Column("pin_code", sa.String(length=6), nullable=False),
        sa.Column("state", sa.String(length=80), nullable=False),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("area_locality", sa.String(length=160), nullable=False),
        sa.Column("house_flat_no", sa.String(length=120), nullable=False),
        sa.Column("building_street", sa.String(length=200), nullable=False),
        sa.Column("landmark", sa.String(length=200), nullable=True),
        sa.Column("address_type", sa.String(length=16), nullable=False, server_default="Home"),
        sa.Column("formatted_address", sa.String(length=500), nullable=False),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_addresses_user_id", "user_addresses", ["user_id"])
    op.create_index("ix_user_addresses_pin_code", "user_addresses", ["pin_code"])
    op.create_index("ix_user_addresses_city", "user_addresses", ["city"])

    op.create_table(
        "restaurant_pin_coverage",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "restaurant_id",
            sa.String(length=16),
            sa.ForeignKey("restaurants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("pin_code", sa.String(length=6), nullable=False),
        sa.Column("delivery_fee", sa.Integer(), nullable=False, server_default="35"),
        sa.Column("min_order_amount", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_travel_minutes", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("restaurant_id", "pin_code", name="uq_restaurant_pin_coverage"),
    )
    op.create_index("ix_restaurant_pin_coverage_restaurant_id", "restaurant_pin_coverage", ["restaurant_id"])
    op.create_index("ix_restaurant_pin_coverage_pin_code", "restaurant_pin_coverage", ["pin_code"])

    op.add_column("order_confirmations", sa.Column("delivery_pin_code", sa.String(length=6), nullable=True))
    op.add_column("order_confirmations", sa.Column("delivery_address_id", sa.String(length=36), nullable=True))
    op.add_column("orders", sa.Column("delivery_pin_code", sa.String(length=6), nullable=True))
    op.add_column("orders", sa.Column("delivery_address_id", sa.String(length=36), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "delivery_address_id")
    op.drop_column("orders", "delivery_pin_code")
    op.drop_column("order_confirmations", "delivery_address_id")
    op.drop_column("order_confirmations", "delivery_pin_code")
    op.drop_table("restaurant_pin_coverage")
    op.drop_table("user_addresses")
