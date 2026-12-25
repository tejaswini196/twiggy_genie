"""MCP tools for user-scoped cart operations."""

from __future__ import annotations

from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from api_client import CommerceAPIClient, CommerceAPIError
from schemas import CartOutput


def register_cart_tools(mcp: MCPServer, api_client: CommerceAPIClient) -> None:
    @mcp.tool(
        name="add_to_cart",
        description=(
            "Add a dish (e.g. 'D0001') to the authenticated user's cart. "
            "Backend safety checks enforce open restaurant status, dietary restrictions, "
            "allergen exclusions, and fail-closed blocking for missing allergen info."
        ),
        structured_output=True,
    )
    async def add_to_cart(
        dish_id: Annotated[
            str,
            Field(min_length=1, max_length=16, description="Exact dish ID such as 'D0001'."),
        ],
        quantity: Annotated[
            int,
            Field(ge=1, le=50, description="Quantity to add (1 to 50)."),
        ] = 1,
        notes: Annotated[
            str | None,
            Field(max_length=255, description="Optional preparation notes (e.g. 'less spicy')."),
        ] = None,
        replace_cart: Annotated[
            bool,
            Field(description="Set true only if user approves replacing items from a different restaurant."),
        ] = False,
    ) -> CartOutput:
        try:
            data = await api_client.request(
                "POST",
                "/api/cart/items",
                json_body={
                    "dish_id": dish_id,
                    "quantity": quantity,
                    "notes": notes,
                    "replace_cart": replace_cart,
                },
            )
            return CartOutput.model_validate(data)
        except (CommerceAPIError, PermissionError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="view_cart",
        description=(
            "View the authenticated user's current cart including items, quantities, subtotal, "
            "delivery fee, total amount, deterministic ETA, budget warnings, and cart version."
        ),
        structured_output=True,
    )
    async def view_cart() -> CartOutput:
        try:
            data = await api_client.request("GET", "/api/cart")
            return CartOutput.model_validate(data)
        except (CommerceAPIError, PermissionError) as exc:
            raise ToolError(str(exc)) from exc

