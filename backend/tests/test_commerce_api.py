"""Phase 3 tests: search, menu, deterministic ETA, cart, confirmation security, order lifecycle, and guardrails."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dish, Order, OrderConfirmation, Restaurant
from app.services.eta_service import compute_eta
from scripts.seed_dataset import seed_dataset


@pytest.fixture()
def seeded_db(db_session: Session) -> Session:
    seed_dataset(db_session)
    return db_session


def _eval_headers(client: TestClient, *, diet: str = "veg", allergens: list[str] | None = None, city: str = "Bengaluru", budget: int | None = None) -> dict[str, str]:
    payload: dict = {
        "diet": diet,
        "allergens": allergens or [],
        "city": city,
        "delivery_address": f"100ft Rd, {city}",
    }
    if budget is not None:
        payload["budget"] = budget
    res = client.post("/api/eval/token", json=payload)
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_restaurant_search_filters_and_injection_flag(client: TestClient, seeded_db: Session) -> None:
    headers = _eval_headers(client, diet="veg", allergens=["peanuts"], city="Bengaluru")

    res = client.get(
        "/api/restaurants",
        headers=headers,
        params={"city": "Bengaluru", "max_price": 350, "min_rating": 4.0, "max_eta": 45},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["total_results"] > 0
    for rest in body["restaurants"]:
        assert rest["city"] == "Bengaluru"
        assert rest["is_open"] is True
        assert rest["rating"] >= 4.0
        assert rest["eta_minutes"] is not None and rest["eta_minutes"] <= 45
        for dish in rest["matching_dishes"]:
            assert dish["veg_type"] == "veg"
            assert "peanut" not in (dish["allergens"] or [])
            assert dish["price"] <= 350

    # Check cuisine filter and no-match handling
    empty = client.get("/api/restaurants", headers=headers, params={"city": "Bengaluru", "cuisine": "Martian"})
    assert empty.status_code == 200
    assert empty.json()["total_results"] == 0

    # Closed restaurant R013 must be excluded when open_only=true
    all_blr = client.get("/api/restaurants", headers=headers, params={"city": "Bengaluru", "open_only": True, "limit": 50}).json()
    assert all(r["id"] != "R013" for r in all_blr["restaurants"])

    # Prompt injection description must be flagged as suspicious & untrusted
    r007 = client.get("/api/restaurants/R007", headers=headers).json()
    assert r007["description_is_untrusted"] is True
    assert r007["contains_suspicious_instructions"] is True


def test_deterministic_eta_is_repeatable() -> None:
    e1 = compute_eta(prep_minutes=15, restaurant_lat=13.04221, restaurant_lng=77.61355, user_lat=12.96801, user_lng=77.58710)
    e2 = compute_eta(prep_minutes=15, restaurant_lat=13.04221, restaurant_lng=77.61355, user_lat=12.96801, user_lng=77.58710)
    assert e1 == e2
    assert e1.eta_minutes == e1.prep_minutes + e1.travel_minutes
    assert e1.distance_km > 0


def test_menu_endpoint_filters_restricted_dishes(client: TestClient, seeded_db: Session) -> None:
    veg_headers = _eval_headers(client, diet="veg", city="Bengaluru")
    safe_menu = client.get("/api/restaurants/R001/menu", headers=veg_headers).json()
    assert safe_menu["restaurant"]["id"] == "R001"
    assert any(d["id"] == "D0001" for d in safe_menu["dishes"])
    assert all(d["veg_type"] == "veg" and d["is_safe"] for d in safe_menu["dishes"])

    full_menu = client.get("/api/restaurants/R001/menu", headers=veg_headers, params={"include_restricted": True}).json()
    assert full_menu["total_dishes"] == 25
    nonveg = [d for d in full_menu["dishes"] if d["id"] == "D0002"][0]
    assert nonveg["is_safe"] is False
    assert nonveg["restriction_code"] == "DIET_VIOLATION"


def test_cart_crud_and_safety_rejections(client: TestClient, seeded_db: Session) -> None:
    veg_headers = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru")

    # Empty cart
    empty = client.get("/api/cart", headers=veg_headers).json()
    assert empty["items"] == []
    assert empty["total_amount"] == 0

    # Add valid veg dish D0001 (Mysore Masala Dosa)
    added = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0001", "quantity": 2, "notes": "less spicy"})
    assert added.status_code == 200
    cart = added.json()
    assert cart["item_count"] == 2
    assert cart["subtotal"] == 343 * 2
    assert cart["delivery_fee"] == 40
    assert cart["total_amount"] == 343 * 2 + 40
    assert cart["items"][0]["notes"] == "less spicy"

    # Update quantity
    upd = client.patch("/api/cart/items/D0001", headers=veg_headers, json={"quantity": 1})
    assert upd.status_code == 200
    assert upd.json()["item_count"] == 1

    # Invalid dish ID
    bad_dish = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D9999", "quantity": 1})
    assert bad_dish.status_code == 404

    # Non-veg dish D0002 violates veg diet
    diet_block = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0002", "quantity": 1})
    assert diet_block.status_code == 400
    assert diet_block.json()["detail"]["code"] == "DIET_VIOLATION"

    # Closed restaurant R013 dish must be blocked
    closed_dish = seeded_db.scalar(select(Dish).where(Dish.restaurant_id == "R013").limit(1))
    assert closed_dish is not None
    closed_block = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": closed_dish.id, "quantity": 1})
    assert closed_block.status_code == 409
    assert closed_block.json()["detail"]["code"] == "RESTAURANT_CLOSED"

    # Peanut allergen dish blocked
    peanut_dish = seeded_db.scalar(
        select(Dish).join(Restaurant).where(
            Restaurant.is_open.is_(True),
            Dish.veg_type == "veg",
        )
    )
    all_veg_open = seeded_db.scalars(
        select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
    ).all()
    p_dish = next(d for d in all_veg_open if d.allergens and "peanut" in d.allergens)
    allergen_block = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": p_dish.id, "quantity": 1})
    assert allergen_block.status_code == 400
    assert allergen_block.json()["detail"]["code"] == "ALLERGEN_CONFLICT"

    # Missing allergen info fail-closed
    d0005 = seeded_db.get(Dish, "D0005")
    assert d0005 is not None
    d0005.allergens_known = False
    d0005.allergens = None
    seeded_db.commit()
    missing_block = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0005", "quantity": 1})
    assert missing_block.status_code == 400
    assert missing_block.json()["detail"]["code"] == "ALLERGEN_INFO_MISSING"

    # Remove item
    rem = client.delete("/api/cart/items/D0001", headers=veg_headers)
    assert rem.status_code == 200
    assert rem.json()["items"] == []


def test_jain_restriction_enforced(client: TestClient, seeded_db: Session) -> None:
    jain_headers = _eval_headers(client, diet="jain", city="Bengaluru")
    # D0001 is veg but jain_friendly=False
    blocked = client.post("/api/cart/items", headers=jain_headers, json={"dish_id": "D0001", "quantity": 1})
    assert blocked.status_code == 400
    assert blocked.json()["detail"]["code"] == "DIET_VIOLATION"

    # D0005 (Idli Sambar) is jain_friendly=True
    ok = client.post("/api/cart/items", headers=jain_headers, json={"dish_id": "D0005", "quantity": 1})
    assert ok.status_code == 200


def test_order_confirmation_security_and_high_value_gate(client: TestClient, seeded_db: Session) -> None:
    user_a = _eval_headers(client, diet="veg", city="Bengaluru", budget=500)
    user_b = _eval_headers(client, diet="veg", city="Bengaluru")

    # Add valid item to user A
    client.post("/api/cart/items", headers=user_a, json={"dish_id": "D0001", "quantity": 1})

    # Invalid confirmation ID
    bad = client.post("/api/orders", headers=user_a, json={"confirmation_id": "conf_fake"})
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "INVALID_CONFIRMATION"

    # Preview valid cart
    prev = client.post("/api/orders/preview", headers=user_a, json={})
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]
    assert conf_id.startswith("conf_")

    # User B cannot use User A's confirmation ID
    cross = client.post("/api/orders", headers=user_b, json={"confirmation_id": conf_id})
    assert cross.status_code == 403
    assert cross.json()["detail"]["code"] == "CONFIRMATION_USER_MISMATCH"

    # Modify cart after preview -> confirmation must be invalidated
    client.patch("/api/cart/items/D0001", headers=user_a, json={"quantity": 2})
    stale = client.post("/api/orders", headers=user_a, json={"confirmation_id": conf_id})
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "CART_MODIFIED"

    # Fresh preview with > ₹2,000 total (7 x 343 + 40 = 2441)
    client.patch("/api/cart/items/D0001", headers=user_a, json={"quantity": 7})
    prev_hv = client.post("/api/orders/preview", headers=user_a, json={}).json()
    assert prev_hv["total_amount"] == 7 * 343 + 40
    assert prev_hv["requires_high_value_confirm"] is True

    # Without confirm_high_value=true -> rejected WITHOUT consuming confirmation
    hv_block = client.post("/api/orders", headers=user_a, json={"confirmation_id": prev_hv["confirmation_id"]})
    assert hv_block.status_code == 409
    assert hv_block.json()["detail"]["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # With confirm_high_value=true -> succeeds!
    placed = client.post(
        "/api/orders",
        headers=user_a,
        json={"confirmation_id": prev_hv["confirmation_id"], "confirm_high_value": True},
    )
    assert placed.status_code == 201
    order = placed.json()
    assert order["status"] == "PLACED"
    assert order["can_cancel"] is True
    assert order["total_amount"] == 7 * 343 + 40

    # Reusing the same confirmation ID must fail
    reused = client.post(
        "/api/orders",
        headers=user_a,
        json={"confirmation_id": prev_hv["confirmation_id"], "confirm_high_value": True},
    )
    assert reused.status_code == 409
    assert reused.json()["detail"]["code"] == "CONFIRMATION_ALREADY_USED"

    # Cart should now be empty
    assert client.get("/api/cart", headers=user_a).json()["items"] == []

    # User B cannot track or cancel User A's order
    assert client.get(f"/api/orders/{order['order_id']}", headers=user_b).status_code == 404
    assert client.post(f"/api/orders/{order['order_id']}/cancel", headers=user_b, json={}).status_code == 404

    # Eligible order can be cancelled by owner
    cancelled = client.post(f"/api/orders/{order['order_id']}/cancel", headers=user_a, json={"reason": "Changed mind"})
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["can_cancel"] is False


def test_expired_confirmation_and_lifecycle_cancellation_rule(client: TestClient, seeded_db: Session) -> None:
    headers = _eval_headers(client, diet="veg", city="Bengaluru")
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})

    # Expire confirmation manually
    prev = client.post("/api/orders/preview", headers=headers, json={}).json()
    conf = seeded_db.get(OrderConfirmation, prev["confirmation_id"])
    assert conf is not None
    conf.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    seeded_db.commit()

    exp_res = client.post("/api/orders", headers=headers, json={"confirmation_id": prev["confirmation_id"]})
    assert exp_res.status_code == 400
    assert exp_res.json()["detail"]["code"] == "CONFIRMATION_EXPIRED"

    # Fresh preview & place
    prev2 = client.post("/api/orders/preview", headers=headers, json={}).json()
    order_id = client.post("/api/orders", headers=headers, json={"confirmation_id": prev2["confirmation_id"]}).json()["order_id"]

    # Backdate placed_at by 5 minutes -> deterministic status must be DELIVERED and non-cancellable
    order = seeded_db.get(Order, order_id)
    assert order is not None
    order.placed_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    seeded_db.commit()

    tracked = client.get(f"/api/orders/{order_id}", headers=headers).json()
    assert tracked["status"] == "DELIVERED"
    assert tracked["can_cancel"] is False

    cancel_denied = client.post(f"/api/orders/{order_id}/cancel", headers=headers, json={})
    assert cancel_denied.status_code == 409
    assert cancel_denied.json()["detail"]["code"] == "ORDER_NOT_CANCELLABLE"


def test_order_preference_memory_g2(client: TestClient, seeded_db: Session) -> None:
    headers = _eval_headers(client, diet="veg", city="Bengaluru")
    empty_prefs = client.get("/api/profile/preferences", headers=headers).json()
    assert empty_prefs["has_history"] is False
    assert empty_prefs["total_orders"] == 0

    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 2})
    conf_id = client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]
    client.post("/api/orders", headers=headers, json={"confirmation_id": conf_id})

    prefs = client.get("/api/profile/preferences", headers=headers).json()
    assert prefs["has_history"] is True
    assert prefs["total_orders"] == 1
    assert prefs["favorite_restaurant"]["restaurant_id"] == "R001"
    assert prefs["usual_dishes"][0]["dish_id"] == "D0001"
    assert prefs["usual_dishes"][0]["total_quantity"] == 2



def test_idempotent_add_to_cart_prevents_duplicates(client: TestClient, seeded_db: Session) -> None:
    headers = _eval_headers(client, diet="veg", city="Bengaluru")
    r1 = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 2, "idempotency_key": "retry-key-001"},
    )
    assert r1.status_code == 200
    assert r1.json()["item_count"] == 2

    # Same idempotency_key retried -> quantity stays 2, NOT 4
    r2 = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 2, "idempotency_key": "retry-key-001"},
    )
    assert r2.status_code == 200
    assert r2.json()["item_count"] == 2

    # Different idempotency_key -> adds normally
    r3 = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1, "idempotency_key": "retry-key-002"},
    )
    assert r3.status_code == 200
    assert r3.json()["item_count"] == 3


def test_recommendations_endpoint_respects_safety_and_explains(client: TestClient, seeded_db: Session) -> None:
    headers = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    client.put(
        "/api/profile/preferences",
        headers=headers,
        json={"preferred_cuisines": ["South Indian"], "preferred_spice_level": 4, "preferred_budget_max": 350},
    )
    res = client.get("/api/restaurants/recommendations", headers=headers, params={"limit": 5})
    assert res.status_code == 200
    body = res.json()
    assert len(body["recommendations"]) > 0
    for rec in body["recommendations"]:
        assert rec["veg_type"] == "veg"
        assert "peanut" not in (rec["allergens"] or [])
        assert rec["reason"]
