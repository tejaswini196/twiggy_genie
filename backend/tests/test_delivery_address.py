"""Tests for delivery address validation (no invented fallbacks)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from scripts.seed_dataset import seed_dataset


@pytest.fixture()
def seeded_db(db_session: Session) -> Session:
    seed_dataset(db_session)
    return db_session


def _register(client: TestClient, *, email: str, city: str = "Bengaluru", delivery_address: str = "") -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Test User",
            "city": city,
            "delivery_address": delivery_address,
            "diet": "veg",
        },
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_user_with_valid_delivery_address_can_preview_and_order(client: TestClient, seeded_db: Session) -> None:
    headers = _register(client, email="addr_ok@example.com", delivery_address="12th Main, Indiranagar, Bengaluru")
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    prev = client.post("/api/orders/preview", headers=headers, json={})
    assert prev.status_code == 200
    assert prev.json()["delivery_address"] == "12th Main, Indiranagar, Bengaluru"

    placed = client.post("/api/orders", headers=headers, json={"confirmation_id": prev.json()["confirmation_id"]})
    assert placed.status_code == 201
    assert placed.json()["delivery_address"] == "12th Main, Indiranagar, Bengaluru"


def test_user_without_delivery_address_has_empty_address_no_city_fallback(client: TestClient, seeded_db: Session) -> None:
    headers = _register(client, email="addr_none@example.com", city="Bengaluru", delivery_address="")
    profile = client.get("/api/profile", headers=headers).json()
    assert profile["delivery_address"] == ""
    assert "Central" not in profile["delivery_address"]

    eval_tok = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Mumbai"}).json()["token"]
    eval_prof = client.get("/api/profile", headers={"Authorization": f"Bearer {eval_tok}"}).json()
    assert eval_prof["delivery_address"] == ""


def test_user_providing_address_during_conversation_via_preview(client: TestClient, seeded_db: Session) -> None:
    headers = _register(client, email="addr_conv@example.com", city="Bengaluru", delivery_address="")
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})

    prev = client.post("/api/orders/preview", headers=headers, json={"delivery_address": "42 Church Street, Bengaluru"})
    assert prev.status_code == 200
    assert prev.json()["delivery_address"] == "42 Church Street, Bengaluru"

    placed = client.post("/api/orders", headers=headers, json={"confirmation_id": prev.json()["confirmation_id"]})
    assert placed.status_code == 201
    assert placed.json()["delivery_address"] == "42 Church Street, Bengaluru"


def test_user_changing_delivery_address(client: TestClient, seeded_db: Session) -> None:
    headers = _register(client, email="addr_chg@example.com", delivery_address="Old Address, Bengaluru")
    upd = client.put("/api/profile", headers=headers, json={"delivery_address": "New Koramangala 4th Block"})
    assert upd.status_code == 200
    assert upd.json()["delivery_address"] == "New Koramangala 4th Block"

    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    prev = client.post("/api/orders/preview", headers=headers, json={})
    assert prev.status_code == 200
    assert prev.json()["delivery_address"] == "New Koramangala 4th Block"


def test_user_attempting_order_without_address_is_blocked(client: TestClient, seeded_db: Session) -> None:
    headers = _register(client, email="addr_blk@example.com", city="Bengaluru", delivery_address="")
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})

    prev = client.post("/api/orders/preview", headers=headers, json={})
    assert prev.status_code == 400
    assert prev.json()["detail"]["code"] == "MISSING_DELIVERY_ADDRESS"
