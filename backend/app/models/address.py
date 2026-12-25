"""User delivery addresses and configurable restaurant PIN-code coverage models."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

ADDRESS_TYPES = ("Home", "Work", "Other")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserAddress(Base):
    """Saved delivery address belonging to a specific user."""

    __tablename__ = "user_addresses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(20), nullable=False)
    pin_code: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    area_locality: Mapped[str] = mapped_column(String(160), nullable=False)
    house_flat_no: Mapped[str] = mapped_column(String(120), nullable=False)
    building_street: Mapped[str] = mapped_column(String(200), nullable=False)
    landmark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    address_type: Mapped[str] = mapped_column(String(16), nullable=False, default="Home")
    formatted_address: Mapped[str] = mapped_column(String(500), nullable=False)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class RestaurantPinCoverage(Base):
    """Configurable delivery PIN-code coverage per restaurant."""

    __tablename__ = "restaurant_pin_coverage"
    __table_args__ = (UniqueConstraint("restaurant_id", "pin_code", name="uq_restaurant_pin_coverage"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    restaurant_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pin_code: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False, default=35)
    min_order_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_travel_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
