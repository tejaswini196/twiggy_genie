"""Tests for persistent PostgreSQL/SQLAlchemy conversation storage (Step 3)."""

from __future__ import annotations

import concurrent.futures
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[2]
AGENT_DIR = ROOT_DIR / "genie-agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from app.models import Base, User  # noqa: E402
from app.models.conversation import ConversationSessionModel  # noqa: E402
from app.security.password import hash_password  # noqa: E402
from conversation import ConversationStore  # noqa: E402


@pytest.fixture()
def persistent_factory(tmp_path: Path):
    db_path = tmp_path / "conversations.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _configure(dbapi_conn, _rec) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    Base.metadata.create_all(bind=engine)
    Factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with Factory() as db:
        db.add(
            User(
                id="user-a",
                email="a@example.com",
                password_hash=hash_password("Password123!"),
                city="Bengaluru",
                delivery_address="Indiranagar",
                diet="veg",
                allergens=[],
            )
        )
        db.add(
            User(
                id="user-b",
                email="b@example.com",
                password_hash=hash_password("Password123!"),
                city="Mumbai",
                delivery_address="Bandra",
                diet="nonveg",
                allergens=[],
            )
        )
        db.commit()

    yield Factory
    engine.dispose()


def test_create_append_retrieve_and_restart_persistence(persistent_factory) -> None:
    store1 = ConversationStore(session_factory=persistent_factory)
    sess = store1.get_or_create("user-a", "sess-persist-1")
    assert sess.messages == []

    store1.append_message("user-a", "sess-persist-1", {"role": "user", "content": "Order veg dosa Bearer secret_jwt_token_123"})
    store1.append_message("user-a", "sess-persist-1", {"role": "assistant", "content": "Found Mysore Masala Dosa."})
    sess.pending_confirmation_id = "conf_abc"
    store1.save_session_state(sess)

    # Simulate application restart with a brand new ConversationStore instance
    store2 = ConversationStore(session_factory=persistent_factory)
    restored = store2.get("user-a", "sess-persist-1")
    assert restored is not None
    assert len(restored.messages) == 2
    assert "[REDACTED]" in restored.messages[0]["content"]
    assert "secret_jwt_token_123" not in restored.messages[0]["content"]
    assert restored.messages[1]["content"] == "Found Mysore Masala Dosa."
    assert restored.pending_confirmation_id == "conf_abc"


def test_conversation_user_isolation_and_invalid_session(persistent_factory) -> None:
    store = ConversationStore(session_factory=persistent_factory)
    store.get_or_create("user-a", "shared-name")
    store.append_message("user-a", "shared-name", {"role": "user", "content": "Private A message"})

    # User B cannot read User A's conversation even with the same session_id
    assert store.get("user-b", "shared-name") is None
    assert store.get("user-a", "nonexistent-session") is None
    assert store.get("user-a", "") is None

    with pytest.raises(ValueError):
        store.get_or_create("user-a", "   ")


def test_conversation_retention_purge(persistent_factory) -> None:
    store = ConversationStore(session_factory=persistent_factory, retention_days=7)
    store.get_or_create("user-a", "old-sess")
    store.get_or_create("user-a", "new-sess")

    with persistent_factory() as db:
        old_row = db.query(ConversationSessionModel).filter_by(session_id="old-sess").one()
        old_row.updated_at = datetime.now(timezone.utc) - timedelta(days=10)
        db.commit()

    purged = store.purge_expired()
    assert purged == 1
    assert store.get("user-a", "old-sess") is None
    assert store.get("user-a", "new-sess") is not None


def test_concurrent_conversation_updates(persistent_factory) -> None:
    store = ConversationStore(session_factory=persistent_factory)
    store.get_or_create("user-a", "conc-sess")

    def _write(i: int) -> None:
        store.append_message("user-a", "conc-sess", {"role": "user", "content": f"msg-{i}"})

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(_write, range(10)))

    loaded = store.get("user-a", "conc-sess")
    assert loaded is not None
    assert len(loaded.messages) == 10
