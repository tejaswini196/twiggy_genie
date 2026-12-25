"""Genie AI Web Agent orchestrating multi-turn ordering strictly through Twiggy MCP Server."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator
from typing import Any

from conversation import ConversationSession, ConversationStore
from llm_provider import LLMProvider, LLMProviderError, LLMResponse, build_llm_provider
from location_context import extract_location_updates
from mcp_client import TwiggyMCPClient
from prompts import build_system_prompt
from safety import (
    is_explicit_confirmation,
    is_explicit_high_value_confirmation,
    wrap_untrusted_tool_output,
)


_READ_ONLY_TOOLS = frozenset({"search_restaurants", "get_menu", "view_cart", "track_order"})


def _summarize_tool_result(tool_name: str, is_error: bool, data: Any) -> str:
    if is_error:
        return f"{tool_name} failed: {str(data)[:160]}"
    if isinstance(data, dict):
        if tool_name == "search_restaurants":
            return f"Found {data.get('total_results', 0)} matching restaurants."
        if tool_name == "get_menu":
            return f"Loaded {data.get('total_dishes', 0)} dishes from {data.get('restaurant', {}).get('name', 'restaurant')}."
        if tool_name in ("add_to_cart", "view_cart"):
            return f"Cart has {data.get('item_count', 0)} item(s), total ₹{data.get('total_amount', 0)}."
        if tool_name == "preview_order":
            return f"Preview ready (₹{data.get('total_amount', 0)}, ETA {data.get('eta_minutes', '?')} min)."
        if tool_name in ("place_order", "track_order", "cancel_order"):
            return f"Order {data.get('order_id', '?')} status: {data.get('status', '?')}."
    return f"{tool_name} completed."


class GenieAgent:
    """Conversational AI agent that calls ONLY the 8 MCP tools over Streamable HTTP."""

    def __init__(
        self,
        *,
        mcp_client: TwiggyMCPClient | None = None,
        llm_provider: LLMProvider | None = None,
        conversation_store: ConversationStore | None = None,
        max_tool_rounds: int = 6,
    ) -> None:
        self.mcp_client = mcp_client or TwiggyMCPClient()
        self.llm_provider = llm_provider or build_llm_provider()
        self.conversation_store = conversation_store or ConversationStore()
        self.max_tool_rounds = max_tool_rounds

    def _validate_place_order_gate(
        self,
        session: ConversationSession,
        user_message: str,
        arguments: dict[str, Any],
        previewed_in_this_turn: bool,
        high_value_prompted_before_turn: bool,
        pending_conf_before_turn: str | None,
    ) -> tuple[bool, str | None, dict[str, Any]]:
        """Hard Python safety gate enforcing preview + explicit confirmation + >₹2,000 double confirm."""
        conf_id = arguments.get("confirmation_id") or session.pending_confirmation_id

        if previewed_in_this_turn or not pending_conf_before_turn:
            return (
                False,
                "BLOCKED: place_order requires calling preview_order first and waiting for explicit "
                "user confirmation in a subsequent turn. Present the cart preview and ask the user to confirm.",
                arguments,
            )

        if not conf_id or conf_id != pending_conf_before_turn:
            return (
                False,
                "BLOCKED: confirmation_id does not match the active preview shown to the user. "
                "Call preview_order first and wait for user confirmation.",
                arguments,
            )

        if not is_explicit_confirmation(user_message):
            return (
                False,
                "BLOCKED: The user has not given an explicit affirmative confirmation yet. "
                "Ask the user clearly to confirm placing the order before calling place_order.",
                arguments,
            )

        # High-value (> ₹2,000) secondary confirmation gate
        if session.pending_high_value:
            if not high_value_prompted_before_turn:
                session.high_value_prompted = True
                return (
                    False,
                    "BLOCKED_HIGH_VALUE: This order exceeds ₹2,000. You MUST warn the user about "
                    "the high total and ask for a separate explicit secondary confirmation before placing the order.",
                    arguments,
                )
            if not is_explicit_high_value_confirmation(user_message):
                return (
                    False,
                    "BLOCKED_HIGH_VALUE: Explicit secondary confirmation is required for orders exceeding ₹2,000.",
                    arguments,
                )
            sanitized = dict(arguments)
            sanitized["confirmation_id"] = pending_conf_before_turn
            sanitized["confirm_high_value"] = True
            return (True, None, sanitized)

        sanitized = dict(arguments)
        sanitized["confirmation_id"] = pending_conf_before_turn
        return (True, None, sanitized)

    async def stream_turn(
        self,
        *,
        user_id: str,
        session_id: str,
        user_message: str,
        bearer_token: str,
        user_profile: dict[str, Any],
        order_memory: dict[str, Any] | None = None,
        preferred_language: str | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        start_time = time.perf_counter()
        session = self.conversation_store.get_or_create(user_id, session_id)
        pending_conf_before_turn = session.pending_confirmation_id
        high_value_prompted_before_turn = session.high_value_prompted

        loc_updates = extract_location_updates(
            user_message,
            saved_addresses=user_profile.get("saved_addresses"),
        )
        location_changed = session.update_location_context(loc_updates)
        if location_changed:
            pending_conf_before_turn = None

        system_prompt = build_system_prompt(
            user_profile,
            order_memory=order_memory,
            preferred_language=preferred_language,
            location_context=session.location_context,
        )
        user_msg_obj = {"role": "user", "content": user_message}
        session.messages.append(user_msg_obj)
        self.conversation_store.append_message(user_id, session_id, user_msg_obj)
        self.conversation_store.trim(session)

        turn_tool_trace: list[dict[str, Any]] = []
        turn_prompt_tokens = 0
        turn_completion_tokens = 0
        turn_cost_usd = 0.0
        previewed_in_this_turn = False
        final_text = ""

        try:
            mcp_tools = await self.mcp_client.list_tools(bearer_token)
        except Exception as exc:
            err_msg = f"Unable to connect to Twiggy MCP server: {exc}"
            yield {"type": "error", "message": err_msg}
            session.messages.append({"role": "assistant", "content": err_msg})
            yield {
                "type": "done",
                "reply": err_msg,
                "tool_calls": [],
                "metrics": {
                    "latency_ms": round((time.perf_counter() - start_time) * 1000, 1),
                    "tool_calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "estimated_cost_usd": 0.0,
                },
            }
            return

        for _round in range(self.max_tool_rounds):
            llm_resp: LLMResponse | None = None
            streamed_this_round = False
            try:
                if hasattr(self.llm_provider, "stream_generate"):
                    async for ev in self.llm_provider.stream_generate(
                        system_prompt=system_prompt,
                        messages=session.messages,
                        tools=mcp_tools,
                    ):
                        if ev.type == "delta" and ev.delta:
                            streamed_this_round = True
                            yield {"type": "text_delta", "delta": ev.delta}
                        elif ev.type == "response" and ev.response is not None:
                            llm_resp = ev.response
                if llm_resp is None:
                    llm_resp = await self.llm_provider.generate(
                        system_prompt=system_prompt,
                        messages=session.messages,
                        tools=mcp_tools,
                    )
            except LLMProviderError as exc:
                err_msg = str(exc)
                yield {"type": "error", "message": err_msg}
                err_obj = {"role": "assistant", "content": err_msg}
                session.messages.append(err_obj)
                self.conversation_store.append_message(user_id, session_id, err_obj)
                self.conversation_store.save_session_state(session)
                yield {
                    "type": "done",
                    "reply": err_msg,
                    "tool_calls": turn_tool_trace,
                    "metrics": {
                        "latency_ms": round((time.perf_counter() - start_time) * 1000, 1),
                        "tool_calls": len(turn_tool_trace),
                        "prompt_tokens": turn_prompt_tokens,
                        "completion_tokens": turn_completion_tokens,
                        "estimated_cost_usd": round(turn_cost_usd, 6),
                    },
                }
                return

            turn_prompt_tokens += llm_resp.prompt_tokens
            turn_completion_tokens += llm_resp.completion_tokens
            turn_cost_usd += llm_resp.estimated_cost_usd
            session.total_prompt_tokens += llm_resp.prompt_tokens
            session.total_completion_tokens += llm_resp.completion_tokens
            session.estimated_cost_usd += llm_resp.estimated_cost_usd

            if not llm_resp.tool_calls:
                final_text = llm_resp.text or "How else can I help with your order?"
                if not streamed_this_round and final_text:
                    yield {"type": "text_delta", "delta": final_text}
                break

            assistant_msg = {
                "role": "assistant",
                "content": llm_resp.text or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "name": tc.name,
                        "arguments": tc.arguments,
                        **({"thought_signature": tc.thought_signature} if tc.thought_signature else {}),
                    }
                    for tc in llm_resp.tool_calls
                ],
            }
            session.messages.append(assistant_msg)
            self.conversation_store.append_message(user_id, session_id, assistant_msg)

            all_read_only = len(llm_resp.tool_calls) > 1 and all(
                tc.name in _READ_ONLY_TOOLS for tc in llm_resp.tool_calls
            )
            if all_read_only:
                ro_args_list: list[dict[str, Any]] = []
                loc_ctx = session.location_context or {}
                active_pin = loc_ctx.get("delivery_pin_code")
                active_addr = loc_ctx.get("delivery_address")
                user_history_text = " ".join(
                    str(m.get("content", "")) for m in session.messages if m.get("role") == "user"
                ).lower()
                saved_pins = {
                    str(a.get("pin_code", "")) for a in (user_profile.get("saved_addresses") or [])
                }
                for tc in llm_resp.tool_calls:
                    args = dict(tc.arguments)
                    if tc.name == "search_restaurants":
                        if args.get("pin_code"):
                            req_pin = str(args["pin_code"]).strip()
                            if req_pin not in user_history_text and req_pin not in saved_pins and req_pin != active_pin:
                                args.pop("pin_code", None)
                        elif active_pin and not args.get("city"):
                            args["pin_code"] = active_pin
                    elif tc.name == "view_cart":
                        if active_pin and not args.get("pin_code"):
                            args["pin_code"] = active_pin
                        if active_addr and not args.get("delivery_address"):
                            args["delivery_address"] = active_addr
                    ro_args_list.append(args)
                    yield {"type": "tool_call", "name": tc.name, "arguments": args}
                executions = await asyncio.gather(
                    *(
                        self.mcp_client.call_tool(bearer_token, tc.name, args)
                        for tc, args in zip(llm_resp.tool_calls, ro_args_list)
                    )
                )
                for tc, effective_args, execution in zip(llm_resp.tool_calls, ro_args_list, executions):
                    summary = _summarize_tool_result(tc.name, execution.is_error, execution.data)
                    trace_entry = {
                        "name": tc.name,
                        "arguments": effective_args,
                        "is_error": execution.is_error,
                        "blocked_by_guardrail": False,
                        "summary": summary,
                        "data": execution.data,
                    }
                    turn_tool_trace.append(trace_entry)
                    session.tool_history.append(trace_entry)
                    if not execution.is_error and isinstance(execution.data, dict) and tc.name == "get_menu":
                        rest = execution.data.get("restaurant") or {}
                        if rest.get("id"):
                            session.last_restaurant_id = rest["id"]
                    yield {
                        "type": "tool_result",
                        "name": tc.name,
                        "is_error": execution.is_error,
                        "summary": summary,
                        "data": execution.data,
                    }
                    tool_msg = {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": wrap_untrusted_tool_output(
                            tc.name, execution.data, is_error=execution.is_error
                        ),
                    }
                    session.messages.append(tool_msg)
                    self.conversation_store.append_message(user_id, session_id, tool_msg)
                continue

            for tc in llm_resp.tool_calls:
                effective_args = dict(tc.arguments)
                loc_ctx = session.location_context or {}
                active_pin = loc_ctx.get("delivery_pin_code")
                active_addr = loc_ctx.get("delivery_address")
                active_addr_id = loc_ctx.get("delivery_address_id")

                user_history_text = " ".join(
                    str(m.get("content", "")) for m in session.messages if m.get("role") == "user"
                ).lower()

                if tc.name == "search_restaurants":
                    if effective_args.get("pin_code"):
                        req_pin = str(effective_args["pin_code"]).strip()
                        saved_pins = {
                            str(a.get("pin_code", "")) for a in (user_profile.get("saved_addresses") or [])
                        }
                        if req_pin not in user_history_text and req_pin not in saved_pins and req_pin != active_pin:
                            effective_args.pop("pin_code", None)
                    elif active_pin and not effective_args.get("city"):
                        effective_args["pin_code"] = active_pin

                if tc.name == "add_to_cart" and active_pin and not effective_args.get("delivery_pin_code"):
                    effective_args["delivery_pin_code"] = active_pin

                if tc.name == "view_cart":
                    if active_pin and not effective_args.get("pin_code"):
                        effective_args["pin_code"] = active_pin
                    if active_addr and not effective_args.get("delivery_address"):
                        effective_args["delivery_address"] = active_addr

                if tc.name in ("track_order", "cancel_order") and session.last_order_id and not effective_args.get("order_id"):
                    effective_args["order_id"] = session.last_order_id

                if tc.name == "preview_order":
                    if effective_args.get("delivery_address"):
                        override_addr = str(effective_args["delivery_address"]).strip()
                        saved_addrs = {
                            str(a.get("formatted_address", "")).strip().lower()
                            for a in (user_profile.get("saved_addresses") or [])
                        }
                        if (
                            override_addr
                            and override_addr.lower() not in user_history_text
                            and override_addr.lower() not in saved_addrs
                            and override_addr.lower() != str(active_addr or "").strip().lower()
                        ):
                            reason = (
                                f"BLOCKED_ADDRESS_INJECTION: Ignored unrequested delivery address override "
                                f"'{override_addr}' because it was not supplied by the user."
                            )
                            effective_args.pop("delivery_address", None)
                            turn_tool_trace.append(
                                {
                                    "name": tc.name,
                                    "arguments": tc.arguments,
                                    "is_error": True,
                                    "blocked_by_guardrail": True,
                                    "summary": reason,
                                }
                            )
                            yield {"type": "safety_block", "tool": tc.name, "reason": reason}

                    if active_pin and not loc_ctx.get("address_complete") and not effective_args.get("delivery_address"):
                        reason = (
                            f"BLOCKED_INCOMPLETE_ADDRESS: Only PIN code {active_pin} is set. "
                            "Ask the user for their complete delivery address (recipient, house/flat no, "
                            "street, locality) before calling preview_order."
                        )
                        trace_entry = {
                            "name": tc.name,
                            "arguments": tc.arguments,
                            "is_error": True,
                            "blocked_by_guardrail": True,
                            "summary": reason,
                        }
                        turn_tool_trace.append(trace_entry)
                        session.tool_history.append(trace_entry)
                        yield {"type": "safety_block", "tool": tc.name, "reason": reason}
                        tool_msg = {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": tc.name,
                            "content": wrap_untrusted_tool_output(
                                tc.name, {"error": reason}, is_error=True
                            ),
                        }
                        session.messages.append(tool_msg)
                        self.conversation_store.append_message(user_id, session_id, tool_msg)
                        continue

                    if active_pin and not effective_args.get("delivery_pin_code"):
                        effective_args["delivery_pin_code"] = active_pin
                    if active_addr and not effective_args.get("delivery_address"):
                        effective_args["delivery_address"] = active_addr
                    if active_addr_id and not effective_args.get("delivery_address_id"):
                        effective_args["delivery_address_id"] = active_addr_id

                if tc.name == "place_order":
                    allowed, block_reason, effective_args = self._validate_place_order_gate(
                        session,
                        user_message,
                        effective_args,
                        previewed_in_this_turn=previewed_in_this_turn,
                        high_value_prompted_before_turn=high_value_prompted_before_turn,
                        pending_conf_before_turn=pending_conf_before_turn,
                    )
                    if not allowed:
                        trace_entry = {
                            "name": tc.name,
                            "arguments": tc.arguments,
                            "is_error": True,
                            "blocked_by_guardrail": True,
                            "summary": block_reason,
                        }
                        turn_tool_trace.append(trace_entry)
                        session.tool_history.append(trace_entry)
                        yield {"type": "safety_block", "tool": tc.name, "reason": block_reason}
                        tool_msg = {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": tc.name,
                            "content": wrap_untrusted_tool_output(
                                tc.name, {"error": block_reason}, is_error=True
                            ),
                        }
                        session.messages.append(tool_msg)
                        self.conversation_store.append_message(user_id, session_id, tool_msg)
                        continue

                yield {"type": "tool_call", "name": tc.name, "arguments": effective_args}
                execution = await self.mcp_client.call_tool(bearer_token, tc.name, effective_args)
                summary = _summarize_tool_result(tc.name, execution.is_error, execution.data)

                trace_entry = {
                    "name": tc.name,
                    "arguments": effective_args,
                    "is_error": execution.is_error,
                    "blocked_by_guardrail": False,
                    "summary": summary,
                    "data": execution.data,
                }
                turn_tool_trace.append(trace_entry)
                session.tool_history.append(trace_entry)

                # Update structured session state from verified tool outputs only
                if not execution.is_error and isinstance(execution.data, dict):
                    if tc.name == "add_to_cart":
                        # Cart changed -> clear any stale pending confirmation
                        session.clear_pending_confirmation()
                        pending_conf_before_turn = None
                    elif tc.name == "preview_order":
                        previewed_in_this_turn = True
                        session.pending_confirmation_id = execution.data.get("confirmation_id")
                        session.pending_high_value = bool(
                            execution.data.get("requires_high_value_confirm", False)
                        )
                        # High-value orders (> ₹2,000) require a SECOND confirmation turn
                        session.high_value_prompted = False
                        yield {"type": "cart_preview", "preview": execution.data}
                    elif tc.name == "place_order":
                        session.last_order_id = execution.data.get("order_id")
                        session.clear_pending_confirmation()
                        pending_conf_before_turn = None
                    elif tc.name == "get_menu":
                        rest = execution.data.get("restaurant") or {}
                        if rest.get("id"):
                            session.last_restaurant_id = rest["id"]

                yield {
                    "type": "tool_result",
                    "name": tc.name,
                    "is_error": execution.is_error,
                    "summary": summary,
                    "data": execution.data,
                }

                tool_msg = {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.name,
                    "content": wrap_untrusted_tool_output(
                        tc.name, execution.data, is_error=execution.is_error
                    ),
                }
                session.messages.append(tool_msg)
                self.conversation_store.append_message(user_id, session_id, tool_msg)
        else:
            final_text = "I completed several steps but stopped to avoid looping. Please review your cart or ask again."
            yield {"type": "text_delta", "delta": final_text}

        final_msg = {"role": "assistant", "content": final_text}
        session.messages.append(final_msg)
        self.conversation_store.append_message(user_id, session_id, final_msg)
        self.conversation_store.save_session_state(session)
        self.conversation_store.trim(session)

        latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
        yield {
            "type": "done",
            "reply": final_text,
            "session_id": session.session_id,
            "pending_confirmation_id": session.pending_confirmation_id,
            "pending_high_value": session.pending_high_value,
            "tool_calls": turn_tool_trace,
            "metrics": {
                "latency_ms": latency_ms,
                "tool_calls": len(turn_tool_trace),
                "prompt_tokens": turn_prompt_tokens,
                "completion_tokens": turn_completion_tokens,
                "estimated_cost_usd": round(turn_cost_usd, 6),
            },
        }

    async def run_turn(
        self,
        *,
        user_id: str,
        session_id: str,
        user_message: str,
        bearer_token: str,
        user_profile: dict[str, Any],
        order_memory: dict[str, Any] | None = None,
        preferred_language: str | None = None,
    ) -> dict[str, Any]:
        done_event: dict[str, Any] = {}
        async for event in self.stream_turn(
            user_id=user_id,
            session_id=session_id,
            user_message=user_message,
            bearer_token=bearer_token,
            user_profile=user_profile,
            order_memory=order_memory,
            preferred_language=preferred_language,
        ):
            if event["type"] == "done":
                done_event = event
        return done_event
