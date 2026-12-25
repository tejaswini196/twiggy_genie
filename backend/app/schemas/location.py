"""Pydantic schemas for PIN code lookup, reverse geocoding, and saved delivery addresses."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

PIN_CODE_RE = re.compile(r"^\d{6}$")
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")


class PinLocalityItem(BaseModel):
    name: str
    block: str = ""
    division: str = ""
    district: str
    state: str
    city: str


class PinLookupResponse(BaseModel):
    pin_code: str
    valid_format: bool
    found: bool
    city: str | None = None
    district: str | None = None
    state: str | None = None
    localities: list[PinLocalityItem] = Field(default_factory=list)
    message: str | None = None
    source: str = "india_post"


class ReverseGeocodeRequest(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)


class ReverseGeocodeResponse(BaseModel):
    lat: float
    lng: float
    city: str
    state: str
    pin_code: str | None = None
    area_locality: str
    formatted_address: str


class UserAddressCreateRequest(BaseModel):
    recipient_name: str = Field(..., min_length=2, max_length=120)
    mobile_number: str = Field(..., min_length=10, max_length=15)
    pin_code: str = Field(..., min_length=6, max_length=6)
    state: str = Field(..., min_length=2, max_length=80)
    city: str = Field(..., min_length=2, max_length=80)
    area_locality: str = Field(..., min_length=2, max_length=160)
    house_flat_no: str = Field(..., min_length=1, max_length=120)
    building_street: str = Field(..., min_length=2, max_length=200)
    landmark: str | None = Field(default=None, max_length=200)
    address_type: Literal["Home", "Work", "Other"] = "Home"
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    is_default: bool = True

    @field_validator("pin_code")
    @classmethod
    def validate_pin(cls, value: str) -> str:
        cleaned = value.strip()
        if not PIN_CODE_RE.match(cleaned):
            raise ValueError("PIN code must be a valid 6-digit Indian PIN code.")
        return cleaned

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, value: str) -> str:
        digits = re.sub(r"\D", "", value)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if not MOBILE_RE.match(digits):
            raise ValueError("Mobile number must be a valid 10-digit Indian mobile number.")
        return digits


class UserAddressUpdateRequest(BaseModel):
    recipient_name: str | None = Field(default=None, min_length=2, max_length=120)
    mobile_number: str | None = Field(default=None, min_length=10, max_length=15)
    pin_code: str | None = Field(default=None, min_length=6, max_length=6)
    state: str | None = Field(default=None, min_length=2, max_length=80)
    city: str | None = Field(default=None, min_length=2, max_length=80)
    area_locality: str | None = Field(default=None, min_length=2, max_length=160)
    house_flat_no: str | None = Field(default=None, min_length=1, max_length=120)
    building_street: str | None = Field(default=None, min_length=2, max_length=200)
    landmark: str | None = Field(default=None, max_length=200)
    address_type: Literal["Home", "Work", "Other"] | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    is_default: bool | None = None

    @field_validator("pin_code")
    @classmethod
    def validate_pin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not PIN_CODE_RE.match(cleaned):
            raise ValueError("PIN code must be a valid 6-digit Indian PIN code.")
        return cleaned

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, value: str | None) -> str | None:
        if value is None:
            return None
        digits = re.sub(r"\D", "", value)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if not MOBILE_RE.match(digits):
            raise ValueError("Mobile number must be a valid 10-digit Indian mobile number.")
        return digits


class UserAddressResponse(BaseModel):
    id: str
    recipient_name: str
    mobile_number: str
    pin_code: str
    state: str
    city: str
    area_locality: str
    house_flat_no: str
    building_street: str
    landmark: str | None = None
    address_type: str
    formatted_address: str
    lat: float | None = None
    lng: float | None = None
    is_default: bool
    created_at: datetime
    updated_at: datetime
