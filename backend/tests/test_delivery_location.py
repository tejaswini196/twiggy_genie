"""End-to-end tests for Swiggy-style delivery location, PIN lookup, coverage, and checkout."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.restaurant import Restaurant


def _seed_sample_restaurants(db: Session) -> None:
    db.add_all(
        [
            Restaurant(
                id="R-BLR-01",
                name="Koramangala Spice",
                city="Bengaluru",
                cuisine="South Indian",
                description="Authentic dosa and idli",
                lat=12.9352,
                lng=77.6245,
                rating=4.5,
                open_hours="08:00-23:00",
                is_open=True,
                price_band=2,
            ),
            Restaurant(
                id="R-HYD-01",
                name="Gachibowli Biryani House",
                city="Hyderabad",
                cuisine="Biryani",
                description="Hyderabadi veg & paneer biryani",
                lat=17.4401,
                lng=78.3489,
                rating=4.6,
                open_hours="11:00-23:30",
                is_open=True,
                price_band=2,
            ),
        ]
    )
    db.flush()
    db.add_all(
        [
            Dish(
                id="D-BLR-01",
                restaurant_id="R-BLR-01",
                name="Masala Dosa",
                veg_type="veg",
                jain_friendly=False,
                spice_level=2,
                allergens=["dairy"],
                allergens_known=True,
                price=140,
                prep_minutes=15,
                rating=4.5,
            ),
            Dish(
                id="D-HYD-01",
                restaurant_id="R-HYD-01",
                name="Paneer Dum Biryani",
                veg_type="veg",
                jain_friendly=False,
                spice_level=3,
                allergens=["dairy"],
                allergens_known=True,
                price=260,
                prep_minutes=20,
                rating=4.7,
            ),
        ]
    )
    db.commit()


def _register_user(client: TestClient, email: str = "loc@example.com", city: str = "Bengaluru") -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": "Tejaswini Rao",
            "city": city,
            "delivery_address": f"Default Street, {city}",
            "diet": "veg",
            "allergens": [],
            "default_budget": 800,
        },
    )
    assert res.status_code == 201, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_pincode_validation_and_multi_locality_lookup(client: TestClient) -> None:
    invalid = client.get("/api/locations/pincode/12AB")
    assert invalid.status_code == 200
    assert invalid.json()["valid_format"] is False
    assert invalid.json()["found"] is False

    multi = client.get("/api/locations/pincode/500032")
    assert multi.status_code == 200
    body = multi.json()
    assert body["valid_format"] is True
    assert body["found"] is True
    assert body["city"] == "Hyderabad"
    assert body["state"] == "Telangana"
    assert len(body["localities"]) >= 3
    names = {loc["name"] for loc in body["localities"]}
    assert "Gachibowli" in names
    assert "Manikonda" in names


def test_gps_reverse_geocode_optional_and_order(client: TestClient, db_session: Session) -> None:
    _seed_sample_restaurants(db_session)
    headers = _register_user(client, email="gps@example.com", city="Bengaluru")

    rev = client.post("/api/locations/reverse", json={"lat": 12.9716, "lng": 77.5946})
    assert rev.status_code == 200
    rev_data = rev.json()
    assert rev_data["city"] == "Bengaluru"
    assert rev_data["pin_code"] == "560001"

    addr_res = client.post(
        "/api/profile/addresses",
        headers=headers,
        json={
            "recipient_name": "Tejaswini",
            "mobile_number": "9876543210",
            "pin_code": rev_data["pin_code"],
            "state": rev_data["state"],
            "city": rev_data["city"],
            "area_locality": rev_data["area_locality"],
            "house_flat_no": "12A",
            "building_street": "MG Road Towers",
            "address_type": "Home",
            "lat": rev_data["lat"],
            "lng": rev_data["lng"],
            "is_default": True,
        },
    )
    assert addr_res.status_code == 201, addr_res.text

    search = client.get("/api/restaurants?pin_code=560001", headers=headers)
    assert search.status_code == 200
    assert search.json()["total_results"] == 1
    assert search.json()["restaurants"][0]["id"] == "R-BLR-01"


def test_no_restaurants_for_uncovered_pincode(client: TestClient, db_session: Session) -> None:
    _seed_sample_restaurants(db_session)
    headers = _register_user(client, email="nalgonda@example.com")

    res = client.get("/api/restaurants?pin_code=508001", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["pin_code"] == "508001"
    assert data["total_results"] == 0
    assert data["restaurants"] == []
    assert "No restaurants currently deliver to PIN code 508001" in (data["message"] or "")


def test_saved_home_work_addresses_cross_city_order_and_retention(
    client: TestClient, db_session: Session
) -> None:
    _seed_sample_restaurants(db_session)
    headers = _register_user(client, email="crosscity@example.com", city="Bengaluru")

    # Save Home in Bengaluru (560001)
    home_res = client.post(
        "/api/profile/addresses",
        headers=headers,
        json={
            "recipient_name": "Tejaswini",
            "mobile_number": "9876543210",
            "pin_code": "560001",
            "state": "Karnataka",
            "city": "Bengaluru",
            "area_locality": "Mahatma Gandhi Road",
            "house_flat_no": "101",
            "building_street": "Brigade Residency",
            "address_type": "Home",
            "is_default": True,
        },
    )
    assert home_res.status_code == 201
    home_id = home_res.json()["id"]

    # Save Work/Parents in Hyderabad (500032)
    work_res = client.post(
        "/api/profile/addresses",
        headers=headers,
        json={
            "recipient_name": "Parents",
            "mobile_number": "9123456789",
            "pin_code": "500032",
            "state": "Telangana",
            "city": "Hyderabad",
            "area_locality": "Gachibowli",
            "house_flat_no": "Plot 44",
            "building_street": "Financial District Lane",
            "landmark": "Near Wipro Circle",
            "address_type": "Work",
            "is_default": False,
        },
    )
    assert work_res.status_code == 201
    work_id = work_res.json()["id"]

    # Order for someone in Hyderabad (PIN 500032) while user started in Bengaluru
    hyd_search = client.get("/api/restaurants?pin_code=500032", headers=headers)
    assert hyd_search.status_code == 200
    assert hyd_search.json()["total_results"] == 1
    assert hyd_search.json()["restaurants"][0]["id"] == "R-HYD-01"

    cart_add = client.post("/api/cart/items", headers=headers, json={"dish_id": "D-HYD-01", "quantity": 1})
    assert cart_add.status_code == 200

    # Changing to ineligible Bengaluru Home address at checkout must fail
    bad_preview = client.post("/api/orders/preview", headers=headers, json={"delivery_address_id": home_id})
    assert bad_preview.status_code == 400
    assert "does not deliver to PIN code 560001" in bad_preview.json()["detail"]

    # Preview with eligible Hyderabad address (500032) succeeds with configured delivery fee
    ok_preview = client.post("/api/orders/preview", headers=headers, json={"delivery_address_id": work_id})
    assert ok_preview.status_code == 200, ok_preview.text
    preview_data = ok_preview.json()
    assert preview_data["delivery_pin_code"] == "500032"
    assert preview_data["delivery_address_id"] == work_id
    assert preview_data["delivery_fee"] == 30

    placed = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": preview_data["confirmation_id"]},
    )
    assert placed.status_code == 201, placed.text
    order = placed.json()
    assert order["delivery_pin_code"] == "500032"
    assert "Gachibowli" in order["delivery_address"]

    # Switching user's active address back to Home must NOT alter the placed order's address
    sel = client.post(f"/api/profile/addresses/{home_id}/select", headers=headers)
    assert sel.status_code == 200
    fetched = client.get(f"/api/orders/{order['order_id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["delivery_pin_code"] == "500032"
    assert "Gachibowli" in fetched.json()["delivery_address"]


def test_external_india_post_lookup_and_timeout_fallback(
    client: TestClient, monkeypatch
) -> None:
    import httpx
    from app.services import location_service

    location_service._PIN_CACHE.clear()

    class _FakeResp:
        status_code = 200

        def json(self):
            return [
                {
                    "Status": "Success",
                    "PostOffice": [
                        {
                            "Name": "Hyderabad GPO",
                            "Block": "Hyderabad",
                            "Division": "Hyderabad City",
                            "District": "Hyderabad",
                            "State": "Telangana",
                        },
                        {
                            "Name": "Abids",
                            "Block": "Hyderabad",
                            "Division": "Hyderabad City",
                            "District": "Hyderabad",
                            "State": "Telangana",
                        },
                    ],
                }
            ]

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str):
            return _FakeResp()

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    ok_res = client.get("/api/locations/pincode/500001")
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["found"] is True
    assert body["source"] == "india_post"
    assert body["city"] == "Hyderabad"
    assert len(body["localities"]) == 2

    location_service._PIN_CACHE.clear()

    class _TimeoutClient(_FakeClient):
        def get(self, url: str):
            raise httpx.TimeoutException("timeout")

    monkeypatch.setattr(httpx, "Client", _TimeoutClient)
    timeout_res = client.get("/api/locations/pincode/500002")
    assert timeout_res.status_code == 200
    tbody = timeout_res.json()
    assert tbody["valid_format"] is True
    assert tbody["found"] is False
    assert "manually" in tbody["message"].lower()
