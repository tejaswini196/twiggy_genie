"""MCP tools for order preview, confirmed placement, tracking, and cancellation."""

from __future__ import annotations

from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from api_client import CommerceAPIClient, CommerceAPIError
from schemas import OrderOutput, PreviewOrderOutput


def register_order_tools(mcp: MCPServer, api_client: CommerceAPIClient) -> None:
    @mcp.tool(
        name="preview_order",
        description=(
            "Validate the authenticated user's cart (open restaurant, diet, allergens, budget) "
            "and generate a single-use, expiring confirmation_id required before calling place_order. "
            "Always show this complete preview to the user and ask for explicit confirmation."
        ),
        structured_output=True,
    )
    async def preview_order(
        delivery_address: Annotated[
            str | None,
            Field(max_length=500, description="Optional override delivery address from the user."),
        ] = None,
        delivery_pin_code: Annotated[
            str | None,
            Field(min_length=6, max_length=6, description="Optional 6-digit delivery PIN code to verify restaurant delivery coverage."),
        ] = None,
        delivery_address_id: Annotated[
            str | None,
            Field(max_length=36, description="Optional saved user address ID."),
        ] = None,
    ) -> PreviewOrderOutput:
        try:
            payload: dict = {}
            if delivery_address is not None:
                payload["delivery_address"] = delivery_address
            if delivery_pin_code is not None:
                payload["delivery_pin_code"] = delivery_pin_code
            if delivery_address_id is not None:
                payload["delivery_address_id"] = delivery_address_id
            data = await api_client.request("POST", "/api/orders/preview", json_body=payload)
            return PreviewOrderOutput.model_validate(data)
        except (CommerceAPIError, PermissionError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="place_order",
        description=(
            "Place an order atomically using a valid, unexpired, single-use confirmation_id obtained "
            "from preview_order. Never call this without explicit user confirmation. "
            "If total exceeds ₹2,000, confirm_high_value must be true after explicit secondary user approval."
        ),
        structured_output=True,
    )
    async def place_order(
        confirmation_id: Annotated[
            str,
            Field(min_length=1, max_length=64, description="Exact confirmation_id returned by preview_order."),
        ],
        confirm_high_value: Annotated[
            bool,
            Field(description="Set true ONLY after explicit secondary confirmation when total exceeds ₹2,000."),
        ] = False,
    ) -> OrderOutput:
        try:
            data = await api_client.request(
                "POST",
                "/api/orders",
                json_body={
                    "confirmation_id": confirmation_id,
                    "confirm_high_value": confirm_high_value,
                },
            )
            return OrderOutput.model_validate(data)
        except (CommerceAPIError, PermissionError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="track_order",
        description=(
            "Track an existing order belonging to the authenticated user. Returns the deterministic "
            "lifecycle status (PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED, or CANCELLED)."
        ),
        structured_output=True,
    )
    async def track_order(
        order_id: Annotated[
            str,
            Field(min_length=1, max_length=40, description="Order ID returned by place_order (e.g. 'ORD-1A2B3C4D')."),
        ],
    ) -> OrderOutput:
        try:
            data = await api_client.request("GET", f"/api/orders/{order_id}")
            return OrderOutput.model_validate(data)
        except (CommerceAPIError, PermissionError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="cancel_order",
        description=(
            "Cancel an eligible order belonging to the authenticated user. "
            "Only orders in PLACED or ACCEPTED status can be cancelled."
        ),
        structured_output=True,
    )
    async def cancel_order(
        order_id: Annotated[
            str,
            Field(min_length=1, max_length=40, description="Order ID to cancel."),
        ],
        reason: Annotated[
            str | None,
            Field(max_length=255, description="Optional cancellation reason."),
        ] = None,
    ) -> OrderOutput:
        try:
            payload: dict = {}
            if reason is not None:
                payload["reason"] = reason
            data = await api_client.request("POST", f"/api/orders/{order_id}/cancel", json_body=payload)
            return OrderOutput.model_validate(data)
        except (CommerceAPIError, PermissionError) as exc:
            raise ToolError(str(exc)) from exc

