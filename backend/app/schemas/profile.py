"""User profile schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.constants import normalize_allergens, normalize_city, normalize_diet


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    city: str
    delivery_address: str
    delivery_lat: float | None = None
    delivery_lng: float | None = None
    diet: str
    allergens: list[str]
    default_budget: int | None = None
    is_eval_user: bool = False
    created_at: datetime
    updated_at: datetime


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, min_length=1, max_length=64)
    delivery_address: str | None = Field(default=None, max_length=500)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, gt=0, le=100000)

    @field_validator("city")
    @classmethod
    def _clean_city(cls, value: str | None) -> str | None:
        return normalize_city(value) if value is not None else None

    @field_validator("diet")
    @classmethod
    def _clean_diet(cls, value: str | None) -> str | None:
        return normalize_diet(value) if value is not None else None

    @field_validator("allergens")
    @classmethod
    def _clean_allergens(cls, value: list[str] | None) -> list[str] | None:
        return normalize_allergens(value) if value is not None else None

