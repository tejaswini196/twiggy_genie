"""Pydantic schemas for restaurants, dishes, and menus."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DishResponse(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] | None = None
    allergens_known: bool = True
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int | None = None
    is_safe: bool = True
    restriction_reason: str | None = None
    restriction_code: str | None = None


class RestaurantSummaryResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    description_is_untrusted: bool = True
    contains_suspicious_instructions: bool = False
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float | None = None
    eta_minutes: int | None = None
    delivery_fee: int | None = None
    safe_dish_count: int = 0
    matching_dishes: list[DishResponse] = Field(default_factory=list)


class RestaurantSearchResponse(BaseModel):
    city: str | None = None
    pin_code: str | None = None
    total_results: int
    restaurants: list[RestaurantSummaryResponse]
    message: str | None = None


class RestaurantMenuResponse(BaseModel):
    restaurant: RestaurantSummaryResponse
    total_dishes: int
    dishes: list[DishResponse]

