"""Persistent conversation session and message ORM models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, JSONBType, new_uuid, utc_now


class ConversationSessionModel(Base):
    __tablename__ = "conversation_sessions"
    __table_args__ = (
        UniqueConstraint("user_id", "session_id", name="uq_conversation_user_session"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    pending_confirmation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pending_high_value: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    high_value_prompted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_order_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_restaurant_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    location_context: Mapped[dict | None] = mapped_column(JSONBType, nullable=True)
    tool_history: Mapped[list[dict]] = mapped_column(JSONBType, nullable=False, default=list)
    total_prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        index=True,
    )

    messages: Mapped[list["ConversationMessageModel"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ConversationMessageModel.created_at, ConversationMessageModel.id",
    )


class ConversationMessageModel(Base):
    __tablename__ = "conversation_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversation_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tool_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tool_call_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tool_calls_meta: Mapped[list[dict] | None] = mapped_column(JSONBType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    session: Mapped["ConversationSessionModel"] = relationship(back_populates="messages")
