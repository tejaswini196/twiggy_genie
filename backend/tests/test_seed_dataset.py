"""Tests for official dataset seeding (exact IDs, counts, spice_level=0, idempotency)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant
from scripts.seed_dataset import seed_dataset


def test_seed_dataset_preserves_counts_ids_and_is_idempotent(db_session: Session) -> None:
    r_count, d_count = seed_dataset(db_session)
    assert r_count == 120
    assert d_count == 3000

    # Run a second time to verify idempotency
    seed_dataset(db_session)

    assert db_session.scalar(select(func.count()).select_from(Restaurant)) == 120
    assert db_session.scalar(select(func.count()).select_from(Dish)) == 3000

    # Exact IDs used by automated competition tests
    r001 = db_session.get(Restaurant, "R001")
    d0001 = db_session.get(Dish, "D0001")
    assert r001 is not None and r001.city == "Bengaluru" and r001.is_open is True
    assert d0001 is not None and d0001.restaurant_id == "R001" and d0001.name == "Mysore Masala Dosa"

    # Closed restaurants preserved
    closed_count = db_session.scalar(select(func.count()).select_from(Restaurant).where(Restaurant.is_open.is_(False)))
    assert closed_count == 9

    # Spice level 0 dishes preserved
    zero_spice = db_session.scalar(select(func.count()).select_from(Dish).where(Dish.spice_level == 0))
    assert zero_spice == 430

    # Duplicate dish names within the same restaurant preserved (R001 has two "Rava Upma")
    d0003 = db_session.get(Dish, "D0003")
    d0004 = db_session.get(Dish, "D0004")
    assert d0003 is not None and d0004 is not None
    assert d0003.name == d0004.name == "Rava Upma"
    assert d0003.price != d0004.price

