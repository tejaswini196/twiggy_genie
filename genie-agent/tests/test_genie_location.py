"""End-to-end tests for Genie AI delivery location context, PIN NLU, cart revalidation, and all 8 MCP tools."""

from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
MCP_DIR = ROOT_DIR / "mcp-server"
AGENT_DIR = ROOT_DIR / "genie-agent"

for p in (str(BACKEND_DIR), str(MCP_DIR), str(AGENT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from agent import GenieAgent  # noqa: E402
from app.database import get_db  # noqa: E402
from app.main import create_app as create_commerce_app  # noqa: E402
from app.models import Base  # noqa: E402
from conversation import ConversationStore  # noqa: E402
from llm_provider import LLMResponse, ToolCallRequest  # noqa: E402
from location_context import extract_location_updates  # noqa: E402
from mcp_client import TwiggyMCPClient  # noqa: E402
from prompts import build_system_prompt  # noqa: E402
from scripts.seed_dataset import seed_dataset  # noqa: E402
from server import create_app as create_mcp_app  # noqa: E402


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
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", self.server.config.port), timeout=0.2):
                    return self
            except OSError:
                time.sleep(0.05)
        raise RuntimeError("Server did not start in time")

    def __exit__(self, *_args) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5)


class _ScriptedLLM:
    def __init__(self, responses: list[LLMResponse]) -> None:
        self._responses = list(responses)
        self.seen_system_prompts: list[str] = []

    async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
        self.seen_system_prompts.append(system_prompt)
        if not self._responses:
            return LLMResponse(text="Done.")
        return self._responses.pop(0)


@pytest.fixture()
def live_location_stack():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with TestingSession() as db:
        seed_dataset(db)

    commerce_app = create_commerce_app()

    def _override_db():
        with TestingSession() as s:
            yield s

    commerce_app.dependency_overrides[get_db] = _override_db
    c_port = _free_port()
    m_port = _free_port()

    with _ThreadedUvicorn(commerce_app, c_port):
        from api_client import CommerceAPIClient

        mcp_app = create_mcp_app(api_client=CommerceAPIClient(base_url=f"http://127.0.0.1:{c_port}"))
        with _ThreadedUvicorn(mcp_app, m_port):
            yield {
                "commerce_url": f"http://127.0.0.1:{c_port}",
                "mcp_url": f"http://127.0.0.1:{m_port}/mcp",
                "session_factory": TestingSession,
            }

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_nlu_location_extraction_and_prompt_rules() -> None:
    u1 = extract_location_updates("Order food for my parents in Nalgonda, PIN code 508001")
    assert u1["delivery_pin_code"] == "508001"
    assert u1["delivery_city"] == "Nalgonda"
    assert u1["recipient_label"] == "Parents"
    assert u1.get("address_complete") is not True

    u2 = extract_location_updates(
        "Deliver this order to my office instead of home",
        saved_addresses=[
            {
                "id": "addr-work",
                "address_type": "Work",
                "pin_code": "500032",
                "city": "Hyderabad",
                "formatted_address": "Plot 44, Gachibowli, Hyderabad - 500032",
            }
        ],
    )
    assert u2["matched_saved_address"]["delivery_pin_code"] == "500032"
    assert u2["matched_saved_address"]["delivery_address_id"] == "addr-work"

    u3 = extract_location_updates("Check PIN code 12AB")
    assert u3["invalid_pin_attempt"] == "12AB"

    prompt = build_system_prompt(
        {"city": "Bengaluru", "diet": "veg", "allergens": [], "delivery_address": ""},
        location_context={"delivery_pin_code": "500032", "address_complete": False},
    )
    assert "pin_code=500032" in prompt
    assert "address_complete=False" in prompt


@pytest.mark.asyncio
async def test_genie_cross_city_pin_incomplete_address_revalidation_and_all_8_mcp_tools(
    live_location_stack,
) -> None:
    c_url = live_location_stack["commerce_url"]
    m_url = live_location_stack["mcp_url"]
    session_factory = live_location_stack["session_factory"]

    with httpx.Client(base_url=c_url, timeout=10.0, trust_env=False) as client:
        reg = client.post(
            "/api/eval/token",
            json={
                "diet": "veg",
                "allergens": [],
                "city": "Bengaluru",
                "budget": 1000,
                "delivery_address": "Flat 10, MG Road, Bengaluru - 560001",
            },
        )
        assert reg.status_code in (200, 201), reg.text
        body = reg.json()
        token = body["token"]
        me = client.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200, me.text
        user = me.json()

    # 1) Uncovered PIN (508001 Nalgonda) returns 0 restaurants honestly
    mcp = TwiggyMCPClient(m_url)
    store = ConversationStore(session_factory=session_factory)
    llm1 = _ScriptedLLM(
        [
            LLMResponse(
                text="",
                tool_calls=[
                    ToolCallRequest(
                        id="c1",
                        name="search_restaurants",
                        arguments={"cuisine": None},
                    )
                ]
            ),
            LLMResponse(text="No restaurants currently deliver to PIN code 508001 in Nalgonda."),
        ]
    )
    agent1 = GenieAgent(mcp_client=mcp, llm_provider=llm1, conversation_store=store)
    res1 = await agent1.run_turn(
        user_id=user["id"],
        session_id="sess_nalgonda",
        user_message="Order food for my parents in Nalgonda, PIN code 508001",
        bearer_token=token,
        user_profile=user,
    )
    assert res1["tool_calls"][0]["arguments"]["pin_code"] == "508001"
    assert res1["tool_calls"][0]["data"]["total_results"] == 0

    # 2) Multi-turn Hyderabad PIN 500032:
    #    - Turn A: search + get_menu + add_to_cart (backend validates 500032 coverage)
    #    - Turn B: preview_order blocked because only PIN was given (incomplete address)
    #    - Turn C: user provides full address -> preview_order succeeds
    #    - Turn D: user switches PIN to 560001 -> view_cart revalidates and flags delivery_eligible=False
    #    - Turn E: user switches back to 500032 + confirms -> preview -> place_order -> track_order -> cancel_order
    # First discover an open Hyderabad restaurant & safe dish via MCP
    hyd_search = await mcp.call_tool(token, "search_restaurants", {"pin_code": "500032"})
    assert not hyd_search.is_error
    assert hyd_search.data["total_results"] > 0
    rest_id = hyd_search.data["restaurants"][0]["id"]
    menu_res = await mcp.call_tool(token, "get_menu", {"restaurant_id": rest_id})
    assert not menu_res.is_error
    safe_dish = next(d for d in menu_res.data["dishes"] if d["is_safe"])

    llm2 = _ScriptedLLM(
        [
            # Turn A: search + get_menu + add_to_cart (injects delivery_pin_code=500032)
            LLMResponse(
                text="",
                tool_calls=[
                    ToolCallRequest(id="t1", name="search_restaurants", arguments={}),
                    ToolCallRequest(id="t2", name="get_menu", arguments={"restaurant_id": rest_id}),
                ]
            ),
            LLMResponse(
                text="",
                tool_calls=[
                    ToolCallRequest(
                        id="t3",
                        name="add_to_cart",
                        arguments={"dish_id": safe_dish["id"], "quantity": 1},
                    )
                ]
            ),
            LLMResponse(text="Added to cart for PIN 500032. Please share your complete delivery address."),
            # Turn B: LLM tries preview_order before user gives full street address -> BLOCKED_INCOMPLETE_ADDRESS
            LLMResponse(
                text="",
                tool_calls=[ToolCallRequest(id="t4", name="preview_order", arguments={})]
            ),
            LLMResponse(text="Please share your flat/house number and street name for PIN 500032."),
            # Turn C: User gives full address -> preview_order succeeds
            LLMResponse(
                text="",
                tool_calls=[ToolCallRequest(id="t5", name="preview_order", arguments={})]
            ),
            LLMResponse(text="Preview ready! Shall I place the order?"),
            # Turn D: User changes PIN to 560001 -> view_cart revalidates and detects ineligible restaurant
            LLMResponse(
                text="",
                tool_calls=[ToolCallRequest(id="t6", name="view_cart", arguments={})]
            ),
            LLMResponse(text="This Hyderabad restaurant does not deliver to 560001."),
            # Turn E: User switches back to 500032 with full address -> preview -> place -> track -> cancel
            LLMResponse(
                text="",
                tool_calls=[ToolCallRequest(id="t7", name="preview_order", arguments={})]
            ),
            LLMResponse(text="Updated preview for 500032 ready. Confirm?"),
            LLMResponse(
                text="",
                tool_calls=[ToolCallRequest(id="t8", name="place_order", arguments={})]
            ),
            LLMResponse(
                text="",
                tool_calls=[ToolCallRequest(id="t9", name="track_order", arguments={})]
            ),
            LLMResponse(
                text="",
                tool_calls=[
                    ToolCallRequest(id="t10", name="cancel_order", arguments={"reason": "test done"})
                ]
            ),
            LLMResponse(text="Order placed, tracked, and cancelled."),
        ]
    )
    agent2 = GenieAgent(mcp_client=mcp, llm_provider=llm2, conversation_store=store)

    r_a = await agent2.run_turn(
        user_id=user["id"],
        session_id="sess_hyd",
        user_message="Show restaurants delivering to 500032 and add one dish",
        bearer_token=token,
        user_profile=user,
    )
    assert any(tc["name"] == "add_to_cart" and tc["arguments"]["delivery_pin_code"] == "500032" for tc in r_a["tool_calls"])

    r_b = await agent2.run_turn(
        user_id=user["id"],
        session_id="sess_hyd",
        user_message="Preview my order",
        bearer_token=token,
        user_profile=user,
    )
    assert r_b["tool_calls"][0]["blocked_by_guardrail"] is True
    assert "BLOCKED_INCOMPLETE_ADDRESS" in r_b["tool_calls"][0]["summary"]

    r_c = await agent2.run_turn(
        user_id=user["id"],
        session_id="sess_hyd",
        user_message="Deliver to Flat 402, DLF Cyber City Road, Gachibowli, Hyderabad",
        bearer_token=token,
        user_profile=user,
    )
    assert r_c["tool_calls"][0]["name"] == "preview_order"
    assert r_c["tool_calls"][0]["data"]["delivery_pin_code"] == "500032"

    r_d = await agent2.run_turn(
        user_id=user["id"],
        session_id="sess_hyd",
        user_message="Actually change my delivery PIN code to 560001",
        bearer_token=token,
        user_profile=user,
    )
    assert r_d["tool_calls"][0]["name"] == "view_cart"
    assert r_d["tool_calls"][0]["data"]["delivery_pin_code"] == "560001"
    assert r_d["tool_calls"][0]["data"]["delivery_eligible"] is False

    r_e1 = await agent2.run_turn(
        user_id=user["id"],
        session_id="sess_hyd",
        user_message="Switch back to Flat 402, DLF Cyber City Road, Gachibowli, 500032",
        bearer_token=token,
        user_profile=user,
    )
    assert r_e1["tool_calls"][0]["data"]["delivery_pin_code"] == "500032"

    r_e2 = await agent2.run_turn(
        user_id=user["id"],
        session_id="sess_hyd",
        user_message="Yes, confirm and place the order",
        bearer_token=token,
        user_profile=user,
    )
    names = [tc["name"] for tc in r_e2["tool_calls"]]
    assert names == ["place_order", "track_order", "cancel_order"]
    assert r_e2["tool_calls"][0]["data"]["delivery_pin_code"] == "500032"
    assert r_e2["tool_calls"][2]["data"]["status"] == "CANCELLED"
