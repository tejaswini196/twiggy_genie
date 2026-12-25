"""Phase 2 tests: authentication, user profile, isolation, and eval token endpoint."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from app.security.jwt_handler import create_access_token


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_register_and_get_me(client: TestClient) -> None:
    res = client.post(
        "/api/auth/register",
        json={
            "email": "Asha@Example.com",
            "password": "StrongPassword123!",
            "full_name": "Asha Rao",
            "city": "bangalore",
            "delivery_address": "Indiranagar 100ft Rd",
            "diet": "vegetarian",
            "allergens": ["peanuts", "Tree Nuts"],
            "default_budget": 500,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["token_type"] == "bearer"
    assert data["access_token"]
    user = data["user"]
    assert user["email"] == "asha@example.com"
    assert user["city"] == "Bengaluru"
    assert user["diet"] == "veg"
    assert user["allergens"] == ["peanut", "tree_nut"]
    assert user["delivery_lat"] is not None
    assert user["delivery_lng"] is not None
    assert "password_hash" not in user

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]


def test_register_duplicate_email_rejected(client: TestClient) -> None:
    payload = {"email": "dup@example.com", "password": "Password123!", "city": "Mumbai"}
    assert client.post("/api/auth/register", json=payload).status_code == 201
    dup = client.post("/api/auth/register", json=payload)
    assert dup.status_code == 409


def test_login_valid_and_invalid_credentials(client: TestClient) -> None:
    client.post(
        "/api/auth/register",
        json={"email": "bob@example.com", "password": "ValidPassword1!", "city": "Pune"},
    )
    ok = client.post("/api/auth/login", json={"email": "bob@example.com", "password": "ValidPassword1!"})
    assert ok.status_code == 200
    assert ok.json()["access_token"]

    bad_pw = client.post("/api/auth/login", json={"email": "bob@example.com", "password": "WrongPassword!"})
    assert bad_pw.status_code == 401

    bad_email = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "ValidPassword1!"})
    assert bad_email.status_code == 401


def test_unauthorized_requests_rejected(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/profile", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401

    expired = create_access_token("some-user-id", expires_delta=timedelta(seconds=-10))
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_profile_update_and_user_isolation(client: TestClient) -> None:
    user_a = client.post(
        "/api/auth/register",
        json={"email": "a@example.com", "password": "Password123!", "city": "Delhi", "diet": "jain"},
    ).json()
    user_b = client.post(
        "/api/auth/register",
        json={"email": "b@example.com", "password": "Password123!", "city": "Chennai", "diet": "nonveg"},
    ).json()

    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    upd = client.put(
        "/api/profile",
        headers=headers_a,
        json={
            "city": "Hyderabad",
            "delivery_address": "Banjara Hills",
            "diet": "eggetarian",
            "allergens": ["dairy", "peanuts"],
            "default_budget": 750,
        },
    )
    assert upd.status_code == 200
    body_a = upd.json()
    assert body_a["city"] == "Hyderabad"
    assert body_a["diet"] == "eggetarian"
    assert body_a["allergens"] == ["dairy", "peanut"]
    assert body_a["default_budget"] == 750

    # User B must remain untouched
    prof_b = client.get("/api/profile", headers=headers_b).json()
    assert prof_b["id"] != body_a["id"]
    assert prof_b["city"] == "Chennai"
    assert prof_b["diet"] == "nonveg"
    assert prof_b["allergens"] == []


def test_eval_token_creates_fresh_isolated_user(client: TestClient) -> None:
    res1 = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanuts"], "city": "Hyderabad", "budget": 500},
    )
    assert res1.status_code == 201
    token1 = res1.json()["token"]
    assert token1

    res2 = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["gluten"], "city": "Mumbai"},
    )
    assert res2.status_code == 201
    token2 = res2.json()["token"]
    assert token2 != token1

    prof1 = client.get("/api/profile", headers={"Authorization": f"Bearer {token1}"}).json()
    prof2 = client.get("/api/profile", headers={"Authorization": f"Bearer {token2}"}).json()
    assert prof1["id"] != prof2["id"]
    assert prof1["is_eval_user"] is True
    assert prof1["diet"] == "veg"
    assert prof1["allergens"] == ["peanut"]
    assert prof1["city"] == "Hyderabad"
    assert prof1["default_budget"] == 500
    assert prof2["diet"] == "jain"
    assert prof2["allergens"] == ["gluten"]
    assert prof2["city"] == "Mumbai"


def test_invalid_diet_rejected(client: TestClient) -> None:
    res = client.post(
        "/api/eval/token",
        json={"diet": "keto", "allergens": [], "city": "Pune"},
    )
    assert res.status_code == 422


def test_register_password_byte_limit_and_blank_name(client: TestClient) -> None:
    # 20 4-byte emoji characters = 20 chars, 80 UTF-8 bytes (> 72 byte bcrypt limit)
    res = client.post(
        "/api/auth/register",
        json={
            "email": "emoji@example.com",
            "password": "😀" * 20,
            "city": "Bengaluru",
        },
    )
    assert res.status_code == 422

    # Whitespace-only full_name falls back cleanly to default
    res_ok = client.post(
        "/api/auth/register",
        json={
            "email": "blankname@example.com",
            "password": "ValidPassword1!",
            "full_name": "   ",
            "city": "Bengaluru",
        },
    )
    assert res_ok.status_code == 201
    assert res_ok.json()["user"]["full_name"] == "Twiggy User"


def test_logout_revokes_jwt_server_side(client: TestClient) -> None:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "revoke@example.com",
            "password": "ValidPassword1!",
            "full_name": "Revoke User",
            "city": "Bengaluru",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/auth/me", headers=headers).status_code == 200
    logout_res = client.post("/api/auth/logout", headers=headers)
    assert logout_res.status_code == 200
    assert logout_res.json()["revoked"] is True

    # Token must now be rejected everywhere
    me_after = client.get("/api/auth/me", headers=headers)
    assert me_after.status_code == 401
    prof_after = client.get("/api/profile", headers=headers)
    assert prof_after.status_code == 401

