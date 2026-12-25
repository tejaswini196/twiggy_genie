"""Pydantic schemas for order preview, placement, tracking, and cancellation."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.cart import CartBudgetStatus, CartItemResponse, CartRestaurantInfo


class OrderPreviewRequest(BaseModel):
    delivery_address: str | None = Field(default=None, max_length=500)
    delivery_pin_code: str | None = Field(default=None, min_length=6, max_length=6)
    delivery_address_id: str | None = Field(default=None, max_length=36)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant: CartRestaurantInfo
    items: list[CartItemResponse]
    delivery_address: str
    delivery_pin_code: str | None = None
    delivery_address_id: str | None = None
    subtotal: int
    delivery_fee: int
    total_amount: int
    distance_km: float
    eta_minutes: int
    requires_high_value_confirm: bool
    budget_status: CartBudgetStatus
    warnings: list[str] = Field(default_factory=list)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=64)
    confirm_high_value: bool = False


class CancelOrderRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class OrderItemSnapshotResponse(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int
    veg_type: str
    allergens: list[str] | None = None
    notes: str | None = None


class OrderStatusStep(BaseModel):
    status: str
    reached: bool
    timestamp: datetime | None = None


class OrderResponse(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    status: str
    status_history: list[OrderStatusStep] = Field(default_factory=list)
    can_cancel: bool
    delivery_address: str
    delivery_pin_code: str | None = None
    delivery_address_id: str | None = None
    subtotal: int
    delivery_fee: int
    total_amount: int
    eta_minutes: int
    items: list[OrderItemSnapshotResponse]
    placed_at: datetime
    updated_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancel_reason: str | None = None

