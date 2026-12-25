"""Persistent user food preference ORM model (separate from temporary conversation messages)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONBType, new_uuid, utc_now


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    preferred_cuisines: Mapped[list[str]] = mapped_column(JSONBType, nullable=False, default=list)
    preferred_spice_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_budget_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_budget_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    favorite_dishes: Mapped[list[str]] = mapped_column(JSONBType, nullable=False, default=list)
    custom_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )
