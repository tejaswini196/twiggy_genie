"""Tests for persistent user food preferences (Step 6)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from scripts.seed_dataset import seed_dataset


@pytest.fixture()
def seeded_db(db_session: Session) -> Session:
    seed_dataset(db_session)
    return db_session


def _register(client: TestClient, email: str, city: str = "Bengaluru") -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "city": city,
            "delivery_address": f"100ft Rd, {city}",
            "diet": "veg",
        },
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_persistent_preferences_crud_isolation_and_order_history(
    client: TestClient, seeded_db: Session
) -> None:
    user_a = _register(client, "pref_a@example.com")
    user_b = _register(client, "pref_b@example.com")

    # 1. Remember preferred cuisine & spice level
    upd = client.put(
        "/api/profile/preferences",
        headers=user_a,
        json={
            "preferred_cuisines": ["South Indian", "Biryani"],
            "preferred_spice_level": 4,
            "favorite_dishes": ["Mysore Masala Dosa"],
            "custom_notes": "Extra crispy",
        },
    )
    assert upd.status_code == 200
    prefs_a = upd.json()
    assert prefs_a["explicit_preferences"]["preferred_cuisines"] == ["South Indian", "Biryani"]
    assert prefs_a["explicit_preferences"]["preferred_spice_level"] == 4
    assert prefs_a["explicit_preferences"]["favorite_dishes"] == ["Mysore Masala Dosa"]

    # 2. Remember frequently ordered dish from order history
    client.post("/api/cart/items", headers=user_a, json={"dish_id": "D0001", "quantity": 3})
    conf_id = client.post("/api/orders/preview", headers=user_a, json={}).json()["confirmation_id"]
    client.post("/api/orders", headers=user_a, json={"confirmation_id": conf_id})

    fetched_a = client.get("/api/profile/preferences", headers=user_a).json()
    assert fetched_a["has_history"] is True
    assert fetched_a["usual_dishes"][0]["dish_id"] == "D0001"
    assert fetched_a["explicit_preferences"]["preferred_cuisines"] == ["South Indian", "Biryani"]

    # 3. User isolation: User B cannot see User A's preferences
    fetched_b = client.get("/api/profile/preferences", headers=user_b).json()
    assert fetched_b["has_history"] is False
    assert fetched_b["explicit_preferences"]["preferred_cuisines"] == []
    assert fetched_b["explicit_preferences"]["preferred_spice_level"] is None

    # 4. Update a preference
    upd2 = client.put(
        "/api/profile/preferences",
        headers=user_a,
        json={"preferred_cuisines": ["Healthy"], "preferred_spice_level": 2},
    )
    assert upd2.status_code == 200
    assert upd2.json()["explicit_preferences"]["preferred_cuisines"] == ["Healthy"]
    assert upd2.json()["explicit_preferences"]["preferred_spice_level"] == 2

    # 5. Delete explicit preferences
    deleted = client.delete("/api/profile/preferences", headers=user_a)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["explicit_preferences"]["preferred_cuisines"] == []
