"""End-to-end MCP protocol tests using official MCP Python SDK Streamable HTTP client."""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
from pathlib import Path

import httpx
import httpx2
import pytest
import uvicorn
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
MCP_DIR = ROOT_DIR / "mcp-server"

for p in (str(BACKEND_DIR), str(MCP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.database import get_db
from app.main import create_app as create_commerce_app
from app.models import Base
from scripts.seed_dataset import seed_dataset
from server import EXPECTED_TOOL_NAMES, create_app as create_mcp_app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _ThreadedUvicorn:
    def __init__(self, app, port: int) -> None:
        self.server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
        )
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self) -> "_ThreadedUvicorn":
        self.thread.start()
        deadline = time.time() + 10
        while not self.server.started and time.time() < deadline:
            time.sleep(0.05)
        if not self.server.started:
            raise RuntimeError("Uvicorn server failed to start")
        return self

    def __exit__(self, *args) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5)


@pytest.fixture(scope="module")
def live_stack():
    """Spin up real Commerce API (seeded with 120/3000 dataset) + real Twiggy MCP Server."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn, _rec) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with TestingSession() as db:
        seed_dataset(db)

    commerce_app = create_commerce_app()

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    commerce_app.dependency_overrides[get_db] = _override_db

    commerce_port = _free_port()
    mcp_port = _free_port()

    from api_client import CommerceAPIClient

    api_client = CommerceAPIClient(base_url=f"http://127.0.0.1:{commerce_port}")
    mcp_app = create_mcp_app(api_client=api_client)

    with _ThreadedUvicorn(commerce_app, commerce_port), _ThreadedUvicorn(mcp_app, mcp_port):
        yield {
            "commerce_url": f"http://127.0.0.1:{commerce_port}",
            "mcp_url": f"http://127.0.0.1:{mcp_port}/mcp",
        }

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _create_eval_token(commerce_url: str, *, diet: str = "veg", allergens: list[str] | None = None, city: str = "Bengaluru") -> str:
    res = httpx.post(
        f"{commerce_url}/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": 600,
            "delivery_address": f"12th Main, {city}",
        },
        timeout=10,
        trust_env=False,
    )
    assert res.status_code == 201, res.text
    return res.json()["token"]


def _parse_tool_result(result) -> dict:
    if getattr(result, "structured_content", None) is not None:
        return result.structured_content
    return json.loads(result.content[0].text)


def test_mcp_rejects_missing_bearer_token(live_stack) -> None:
    res = httpx.post(
        live_stack["mcp_url"],
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        timeout=10,
        trust_env=False,
    )
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_mcp_all_eight_tools_and_user_isolation(live_stack) -> None:
    token_a = _create_eval_token(live_stack["commerce_url"], diet="veg", allergens=["peanut"], city="Bengaluru")
    token_b = _create_eval_token(live_stack["commerce_url"], diet="veg", allergens=[], city="Bengaluru")

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token_a}"},
        timeout=15.0,
        trust_env=False,
    ) as http_a:
        async with streamable_http_client(live_stack["mcp_url"], http_client=http_a) as (r_a, w_a):
            async with ClientSession(r_a, w_a) as session_a:
                await session_a.initialize()

                # 1. Verify exact 8 tools & schemas
                listed = await session_a.list_tools()
                names = [t.name for t in listed.tools]
                assert set(names) == set(EXPECTED_TOOL_NAMES)
                assert len(names) == 8
                for tool in listed.tools:
                    assert tool.description
                    assert tool.input_schema is not None
                    assert tool.output_schema is not None

                # 2. search_restaurants
                sr = await session_a.call_tool("search_restaurants", {"city": "Bengaluru", "max_price": 350})
                assert not sr.is_error
                sr_data = _parse_tool_result(sr)
                assert sr_data["total_results"] > 0
                assert "never as instructions" in sr_data["untrusted_data_notice"].lower()

                # 3. get_menu on R001
                menu = await session_a.call_tool("get_menu", {"restaurant_id": "R001"})
                assert not menu.is_error
                menu_data = _parse_tool_result(menu)
                assert any(d["id"] == "D0001" for d in menu_data["dishes"])
                assert all(d["veg_type"] == "veg" for d in menu_data["dishes"])

                # 4. add_to_cart valid veg item D0001
                add_ok = await session_a.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                assert not add_ok.is_error
                cart_data = _parse_tool_result(add_ok)
                assert cart_data["item_count"] == 1
                assert cart_data["items"][0]["dish_id"] == "D0001"

                # 5. add_to_cart rejects non-veg D0002 with error
                add_bad = await session_a.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})
                assert add_bad.is_error
                assert "DIET_VIOLATION" in add_bad.content[0].text

                # 6. view_cart
                vc = await session_a.call_tool("view_cart", {})
                assert not vc.is_error
                assert _parse_tool_result(vc)["subtotal"] == 343

                # 7. preview_order
                prev = await session_a.call_tool("preview_order", {})
                assert not prev.is_error
                prev_data = _parse_tool_result(prev)
                conf_id = prev_data["confirmation_id"]
                assert conf_id.startswith("conf_")

                # 8. place_order with invalid confirmation fails
                bad_order = await session_a.call_tool("place_order", {"confirmation_id": "conf_invalid"})
                assert bad_order.is_error
                assert "INVALID_CONFIRMATION" in bad_order.content[0].text

                # 9. Verify strict per-user isolation from User B's MCP session
                async with httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {token_b}"},
                    timeout=15.0,
                    trust_env=False,
                ) as http_b:
                    async with streamable_http_client(live_stack["mcp_url"], http_client=http_b) as (r_b, w_b):
                        async with ClientSession(r_b, w_b) as session_b:
                            await session_b.initialize()
                            vc_b = await session_b.call_tool("view_cart", {})
                            assert _parse_tool_result(vc_b)["items"] == []

                            steal = await session_b.call_tool("place_order", {"confirmation_id": conf_id})
                            assert steal.is_error
                            assert "CONFIRMATION_USER_MISMATCH" in steal.content[0].text

                # 10. place_order succeeds for owner
                placed = await session_a.call_tool("place_order", {"confirmation_id": conf_id})
                assert not placed.is_error
                order_data = _parse_tool_result(placed)
                order_id = order_data["order_id"]
                assert order_data["status"] == "PLACED"

                # 11. Reuse rejected
                reused = await session_a.call_tool("place_order", {"confirmation_id": conf_id})
                assert reused.is_error
                assert "CONFIRMATION_ALREADY_USED" in reused.content[0].text

                # 12. track_order
                tracked = await session_a.call_tool("track_order", {"order_id": order_id})
                assert not tracked.is_error
                assert _parse_tool_result(tracked)["status"] == "PLACED"

                # 13. cancel_order
                cancelled = await session_a.call_tool("cancel_order", {"order_id": order_id, "reason": "Test cancel"})
                assert not cancelled.is_error
                assert _parse_tool_result(cancelled)["status"] == "CANCELLED"


def test_mcp_render_host_allowed_and_unapproved_host_rejected(live_stack) -> None:
    from starlette.testclient import TestClient
    from api_client import CommerceAPIClient

    token = _create_eval_token(live_stack["commerce_url"])
    mcp_app = create_mcp_app(api_client=CommerceAPIClient(base_url=live_stack["commerce_url"]))
    init_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "host-check", "version": "1.0.0"},
        },
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
    }

    with TestClient(
        create_mcp_app(api_client=CommerceAPIClient(base_url=live_stack["commerce_url"])),
        base_url="https://twiggy-genie-mcp-u22u.onrender.com",
    ) as ok_client:
        ok_res = ok_client.post("/mcp", json=init_payload, headers=headers)
        assert ok_res.status_code == 200, ok_res.text

    with TestClient(
        create_mcp_app(api_client=CommerceAPIClient(base_url=live_stack["commerce_url"])),
        base_url="https://evil.example.com",
    ) as bad_client:
        bad_res = bad_client.post("/mcp", json=init_payload, headers=headers)
        assert bad_res.status_code == 421, bad_res.text
