"""Persistent multi-turn conversation storage backed by PostgreSQL/SQLAlchemy with strict user isolation."""

from __future__ import annotations

import os
import re
import sys
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal  # noqa: E402
from app.models.conversation import ConversationMessageModel, ConversationSessionModel  # noqa: E402

_SECRET_REDACTION_RE = re.compile(
    r"(Bearer\s+[A-Za-z0-9\-._~+/]+=*|AIza[0-9A-Za-z\-_]{20,}|sk-[A-Za-z0-9\-_]{16,})",
    re.IGNORECASE,
)


def _redact_secrets(text: str) -> str:
    return _SECRET_REDACTION_RE.sub("[REDACTED]", text or "")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class ConversationSession:
    user_id: str
    session_id: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    pending_confirmation_id: str | None = None
    pending_high_value: bool = False
    high_value_prompted: bool = False
    last_order_id: str | None = None
    last_restaurant_id: str | None = None
    location_context: dict[str, Any] = field(default_factory=dict)
    tool_history: list[dict[str, Any]] = field(default_factory=list)
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def clear_pending_confirmation(self) -> None:
        self.pending_confirmation_id = None
        self.pending_high_value = False
        self.high_value_prompted = False

    def update_location_context(self, updates: dict[str, Any]) -> bool:
        """Update structured delivery location context; returns True if PIN or address changed."""
        if not updates:
            return False
        prev_pin = self.location_context.get("delivery_pin_code")
        prev_addr = self.location_context.get("delivery_address")

        matched = updates.get("matched_saved_address")
        if isinstance(matched, dict):
            self.location_context.update(matched)
        else:
            for key in (
                "delivery_pin_code",
                "delivery_address",
                "delivery_city",
                "delivery_address_id",
                "recipient_label",
            ):
                if updates.get(key):
                    self.location_context[key] = updates[key]
            if "address_complete" in updates:
                self.location_context["address_complete"] = bool(updates["address_complete"])
            elif updates.get("delivery_pin_code") and updates["delivery_pin_code"] != prev_pin and not updates.get("delivery_address"):
                # New PIN without a matching street address -> must ask for full address
                self.location_context.pop("delivery_address", None)
                self.location_context.pop("delivery_address_id", None)
                self.location_context["address_complete"] = False

        changed = (
            self.location_context.get("delivery_pin_code") != prev_pin
            or self.location_context.get("delivery_address") != prev_addr
            or bool(updates.get("location_changed"))
        )
        if changed:
            self.clear_pending_confirmation()
        return changed

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "messages": self.messages,
            "pending_confirmation_id": self.pending_confirmation_id,
            "pending_high_value": self.pending_high_value,
            "last_order_id": self.last_order_id,
            "location_context": self.location_context,
            "tool_history": self.tool_history,
            "metrics": {
                "total_prompt_tokens": self.total_prompt_tokens,
                "total_completion_tokens": self.total_completion_tokens,
                "estimated_cost_usd": round(self.estimated_cost_usd, 6),
                "total_tool_calls": len(self.tool_history),
            },
            "updated_at": _ensure_utc(self.updated_at).isoformat(),
        }


class ConversationStore:
    """Thread-safe, DB-persisted conversation store isolated strictly by (user_id, session_id)."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session] | None = None,
        max_history_messages: int = 40,
        retention_days: int | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._session_factory = session_factory or SessionLocal
        self.max_history_messages = max_history_messages
        self.retention_days = (
            retention_days
            if retention_days is not None
            else int(os.environ.get("CONVERSATION_RETENTION_DAYS", "30"))
        )

    def _to_dataclass(self, row: ConversationSessionModel) -> ConversationSession:
        msgs: list[dict[str, Any]] = []
        for m in row.messages[-self.max_history_messages :]:
            entry: dict[str, Any] = {
                "role": m.role,
                "content": m.content,
                "timestamp": _ensure_utc(m.created_at).isoformat(),
            }
            if m.tool_name:
                entry["name"] = m.tool_name
            if m.tool_call_id:
                entry["tool_call_id"] = m.tool_call_id
            if m.tool_calls_meta:
                entry["tool_calls"] = m.tool_calls_meta
            msgs.append(entry)

        return ConversationSession(
            user_id=row.user_id,
            session_id=row.session_id,
            messages=msgs,
            pending_confirmation_id=row.pending_confirmation_id,
            pending_high_value=row.pending_high_value,
            high_value_prompted=row.high_value_prompted,
            last_order_id=row.last_order_id,
            last_restaurant_id=row.last_restaurant_id,
            location_context=dict(row.location_context or {}),
            tool_history=list(row.tool_history or []),
            total_prompt_tokens=row.total_prompt_tokens,
            total_completion_tokens=row.total_completion_tokens,
            estimated_cost_usd=row.estimated_cost_usd,
            updated_at=_ensure_utc(row.updated_at),
        )

    def purge_expired(self) -> int:
        if self.retention_days <= 0:
            return 0
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.retention_days)
        with self._lock:
            with self._session_factory() as db:
                res = db.execute(
                    delete(ConversationSessionModel).where(
                        ConversationSessionModel.updated_at < cutoff
                    )
                )
                db.commit()
                return int(res.rowcount or 0)

    def get_or_create(self, user_id: str, session_id: str) -> ConversationSession:
        if not session_id or not session_id.strip():
            raise ValueError("session_id must be a non-empty string.")
        clean_sid = session_id.strip()[:64]
        with self._lock:
            with self._session_factory() as db:
                row = db.scalar(
                    select(ConversationSessionModel)
                    .options(selectinload(ConversationSessionModel.messages))
                    .where(
                        ConversationSessionModel.user_id == user_id,
                        ConversationSessionModel.session_id == clean_sid,
                    )
                )
                if row is None:
                    row = ConversationSessionModel(
                        user_id=user_id,
                        session_id=clean_sid,
                        tool_history=[],
                    )
                    db.add(row)
                    try:
                        db.commit()
                    except IntegrityError:
                        db.rollback()
                    row = db.scalar(
                        select(ConversationSessionModel)
                        .options(selectinload(ConversationSessionModel.messages))
                        .where(
                            ConversationSessionModel.user_id == user_id,
                            ConversationSessionModel.session_id == clean_sid,
                        )
                    )
                assert row is not None
                return self._to_dataclass(row)

    def append_message(self, user_id: str, session_id: str, message: dict[str, Any]) -> None:
        clean_sid = session_id.strip()[:64]
        with self._lock:
            with self._session_factory() as db:
                row = db.scalar(
                    select(ConversationSessionModel).where(
                        ConversationSessionModel.user_id == user_id,
                        ConversationSessionModel.session_id == clean_sid,
                    )
                )
                if row is None:
                    row = ConversationSessionModel(user_id=user_id, session_id=clean_sid, tool_history=[])
                    db.add(row)
                    db.flush()

                db.add(
                    ConversationMessageModel(
                        conversation_id=row.id,
                        role=str(message.get("role", "user")),
                        content=_redact_secrets(str(message.get("content", ""))),
                        tool_name=message.get("name"),
                        tool_call_id=message.get("tool_call_id"),
                        tool_calls_meta=message.get("tool_calls"),
                    )
                )
                row.updated_at = datetime.now(timezone.utc)
                db.commit()

    def save_session_state(self, session: ConversationSession) -> None:
        with self._lock:
            with self._session_factory() as db:
                row = db.scalar(
                    select(ConversationSessionModel).where(
                        ConversationSessionModel.user_id == session.user_id,
                        ConversationSessionModel.session_id == session.session_id,
                    )
                )
                if row is None:
                    return
                row.pending_confirmation_id = session.pending_confirmation_id
                row.pending_high_value = session.pending_high_value
                row.high_value_prompted = session.high_value_prompted
                row.last_order_id = session.last_order_id
                row.last_restaurant_id = session.last_restaurant_id
                row.location_context = dict(session.location_context or {})
                row.tool_history = list(session.tool_history[-100:])
                row.total_prompt_tokens = session.total_prompt_tokens
                row.total_completion_tokens = session.total_completion_tokens
                row.estimated_cost_usd = session.estimated_cost_usd
                row.updated_at = datetime.now(timezone.utc)
                db.commit()

    def get(self, user_id: str, session_id: str) -> ConversationSession | None:
        if not session_id or not session_id.strip():
            return None
        clean_sid = session_id.strip()[:64]
        with self._lock:
            with self._session_factory() as db:
                row = db.scalar(
                    select(ConversationSessionModel)
                    .options(selectinload(ConversationSessionModel.messages))
                    .where(
                        ConversationSessionModel.user_id == user_id,
                        ConversationSessionModel.session_id == clean_sid,
                    )
                )
                return self._to_dataclass(row) if row is not None else None

    def delete(self, user_id: str, session_id: str) -> bool:
        if not session_id or not session_id.strip():
            return False
        clean_sid = session_id.strip()[:64]
        with self._lock:
            with self._session_factory() as db:
                row = db.scalar(
                    select(ConversationSessionModel).where(
                        ConversationSessionModel.user_id == user_id,
                        ConversationSessionModel.session_id == clean_sid,
                    )
                )
                if row is None:
                    return False
                db.delete(row)
                db.commit()
                return True

    def trim(self, session: ConversationSession) -> None:
        if len(session.messages) > self.max_history_messages:
            session.messages = session.messages[-self.max_history_messages :]
