"""Pydantic schemas for cart operations."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AddCartItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)
    notes: str | None = Field(default=None, max_length=255)
    replace_cart: bool = False
    idempotency_key: str | None = Field(default=None, max_length=80)
    delivery_pin_code: str | None = Field(default=None, min_length=6, max_length=6)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=0, le=50)
    notes: str | None = Field(default=None, max_length=255)


class CartItemResponse(BaseModel):
    dish_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] | None = None
    unit_price: int
    quantity: int
    line_total: int
    prep_minutes: int
    notes: str | None = None


class CartRestaurantInfo(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    is_open: bool
    open_hours: str


class CartBudgetStatus(BaseModel):
    user_budget: int | None = None
    high_value_threshold: int = 2000
    exceeds_user_budget: bool = False
    requires_high_value_confirm: bool = False


class CartResponse(BaseModel):
    cart_id: str
    version: int
    restaurant: CartRestaurantInfo | None = None
    items: list[CartItemResponse] = Field(default_factory=list)
    item_count: int = 0
    subtotal: int = 0
    delivery_fee: int = 0
    total_amount: int = 0
    distance_km: float | None = None
    eta_minutes: int | None = None
    delivery_address: str = ""
    delivery_pin_code: str | None = None
    delivery_eligible: bool = True
    budget_status: CartBudgetStatus = Field(default_factory=CartBudgetStatus)
    warnings: list[str] = Field(default_factory=list)

