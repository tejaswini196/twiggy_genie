"""Delivery location, PIN code lookup, saved addresses, and configurable restaurant PIN coverage."""

from __future__ import annotations

import math
import re
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.address import RestaurantPinCoverage, UserAddress
from app.models.restaurant import Restaurant
from app.models.user import User
from app.schemas.location import (
    PinLocalityItem,
    PinLookupResponse,
    ReverseGeocodeResponse,
    UserAddressCreateRequest,
    UserAddressResponse,
    UserAddressUpdateRequest,
)
from app.services.constants import CITY_CENTROIDS, get_city_coordinates, normalize_city

PIN_CODE_RE = re.compile(r"^\d{6}$")

# Accurate locality coordinates for supported service & test PIN codes
PIN_COORDINATES: dict[str, tuple[float, float]] = {
    "560001": (12.9716, 77.5946),  # Bengaluru - MG Road
    "560034": (12.9352, 77.6245),  # Bengaluru - Koramangala
    "560038": (12.9784, 77.6408),  # Bengaluru - Indiranagar
    "500032": (17.4401, 78.3489),  # Hyderabad - Gachibowli
    "500034": (17.4156, 78.4347),  # Hyderabad - Banjara Hills
    "500081": (17.4483, 78.3915),  # Hyderabad - Madhapur
    "508001": (17.0575, 79.2684),  # Nalgonda
    "400001": (18.9322, 72.8328),  # Mumbai - Fort
    "400050": (19.0596, 72.8295),  # Mumbai - Bandra West
    "110001": (28.6315, 77.2167),  # Delhi - Connaught Place
    "110016": (28.5494, 77.2001),  # Delhi - Hauz Khas
    "411001": (18.5196, 73.8780),  # Pune - Camp
    "411004": (18.5167, 73.8415),  # Pune - Deccan Gymkhana
    "600001": (13.0915, 80.2856),  # Chennai - George Town
    "600020": (13.0012, 80.2565),  # Chennai - Adyar
}

# Deterministic PIN metadata for core test & service PINs (used first and as offline fallback).
# Unknown valid 6-digit PINs still query India Post's live public API when network is available.
LOCAL_PIN_DIRECTORY: dict[str, dict[str, Any]] = {
    "560001": {
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "state": "Karnataka",
        "localities": ["Mahatma Gandhi Road", "Raj Bhavan", "Shivajinagar", "Cubbon Park"],
    },
    "560034": {
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "state": "Karnataka",
        "localities": ["Koramangala I Block", "Koramangala III Block", "Koramangala VI Block", "Agara"],
    },
    "560038": {
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "state": "Karnataka",
        "localities": ["Indiranagar", "HAL II Stage", "Domlur"],
    },
    "500032": {
        "city": "Hyderabad",
        "district": "Rangareddy",
        "state": "Telangana",
        "localities": ["Gachibowli", "Manikonda", "Nanakramguda", "Kondapur"],
    },
    "500034": {
        "city": "Hyderabad",
        "district": "Hyderabad",
        "state": "Telangana",
        "localities": ["Banjara Hills", "Jubilee Hills", "Road No 12 Banjara Hills"],
    },
    "500081": {
        "city": "Hyderabad",
        "district": "Rangareddy",
        "state": "Telangana",
        "localities": ["Madhapur", "HITEC City", "Cyberabad"],
    },
    "508001": {
        "city": "Nalgonda",
        "district": "Nalgonda",
        "state": "Telangana",
        "localities": ["Nalgonda H.O", "Clock Tower Nalgonda", "Marriguda", "Prakasham Bazar"],
    },
    "400001": {
        "city": "Mumbai",
        "district": "Mumbai",
        "state": "Maharashtra",
        "localities": ["Fort", "Mumbai GPO", "Ballard Estate", "Horniman Circle"],
    },
    "400050": {
        "city": "Mumbai",
        "district": "Mumbai Suburban",
        "state": "Maharashtra",
        "localities": ["Bandra West", "Pali Hill", "Carter Road"],
    },
    "110001": {
        "city": "Delhi",
        "district": "New Delhi",
        "state": "Delhi",
        "localities": ["Connaught Place", "Parliament Street", "Janpath", "Bengali Market"],
    },
    "110016": {
        "city": "Delhi",
        "district": "South Delhi",
        "state": "Delhi",
        "localities": ["Hauz Khas", "Green Park", "IIT Delhi"],
    },
    "411001": {
        "city": "Pune",
        "district": "Pune",
        "state": "Maharashtra",
        "localities": ["Pune Cantonment", "Camp", "Bund Garden"],
    },
    "411004": {
        "city": "Pune",
        "district": "Pune",
        "state": "Maharashtra",
        "localities": ["Deccan Gymkhana", "Shivajinagar", "FC Road"],
    },
    "600001": {
        "city": "Chennai",
        "district": "Chennai",
        "state": "Tamil Nadu",
        "localities": ["George Town", "Parrys", "Sowcarpet"],
    },
    "600020": {
        "city": "Chennai",
        "district": "Chennai",
        "state": "Tamil Nadu",
        "localities": ["Adyar", "Gandhi Nagar Adyar", "Indira Nagar"],
    },
}

# Configurable default PIN codes per supported city (used to seed restaurant_pin_coverage).
CITY_SERVICE_PINS: dict[str, list[tuple[str, int, int, int]]] = {
    # city: [(pin_code, start_idx, end_idx_exclusive, base_delivery_fee)]
    "Bengaluru": [("560001", 0, 12, 30), ("560034", 4, 16, 35), ("560038", 9, 20, 40)],
    "Hyderabad": [("500032", 0, 14, 30), ("500034", 5, 18, 35), ("500081", 10, 20, 40)],
    "Mumbai": [("400001", 0, 12, 35), ("400050", 8, 20, 40)],
    "Delhi": [("110001", 0, 12, 30), ("110016", 8, 20, 35)],
    "Pune": [("411001", 0, 12, 25), ("411004", 8, 20, 30)],
    "Chennai": [("600001", 0, 12, 30), ("600020", 8, 20, 35)],
}

CITY_DEFAULT_PIN_AND_STATE: dict[str, tuple[str, str, str]] = {
    "Bengaluru": ("560001", "Karnataka", "Mahatma Gandhi Road"),
    "Hyderabad": ("500032", "Telangana", "Gachibowli"),
    "Mumbai": ("400001", "Maharashtra", "Fort"),
    "Delhi": ("110001", "Delhi", "Connaught Place"),
    "Pune": ("411001", "Maharashtra", "Pune Cantonment"),
    "Chennai": ("600001", "Tamil Nadu", "George Town"),
}

_PIN_CACHE: dict[str, PinLookupResponse] = {}


def validate_pin_code(pin_code: str) -> str:
    cleaned = pin_code.strip()
    if not PIN_CODE_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid PIN code. Please enter a 6-digit Indian PIN code.",
        )
    return cleaned


def _build_local_lookup(pin_code: str) -> PinLookupResponse | None:
    entry = LOCAL_PIN_DIRECTORY.get(pin_code)
    if not entry:
        return None
    city = entry["city"]
    district = entry["district"]
    state = entry["state"]
    localities = [
        PinLocalityItem(
            name=loc,
            block=city,
            division=district,
            district=district,
            state=state,
            city=city,
        )
        for loc in entry["localities"]
    ]
    return PinLookupResponse(
        pin_code=pin_code,
        valid_format=True,
        found=True,
        city=city,
        district=district,
        state=state,
        localities=localities,
        source="local_directory",
    )


def lookup_pincode(pin_code: str) -> PinLookupResponse:
    cleaned = pin_code.strip()
    if not PIN_CODE_RE.match(cleaned):
        return PinLookupResponse(
            pin_code=cleaned,
            valid_format=False,
            found=False,
            message="Please enter a valid 6-digit Indian PIN code.",
            source="validation",
        )

    if cleaned in _PIN_CACHE:
        return _PIN_CACHE[cleaned]

    local_hit = _build_local_lookup(cleaned)
    if local_hit is not None:
        _PIN_CACHE[cleaned] = local_hit
        return local_hit

    try:
        with httpx.Client(timeout=4.0) as client:
            resp = client.get(f"https://api.postalpincode.in/pincode/{cleaned}")
        if resp.status_code == 200:
            payload = resp.json()
            if isinstance(payload, list) and payload:
                first = payload[0]
                post_offices = first.get("PostOffice") or []
                if first.get("Status") == "Success" and post_offices:
                    localities: list[PinLocalityItem] = []
                    for po in post_offices:
                        district = str(po.get("District") or "").strip()
                        state = str(po.get("State") or "").strip()
                        block = str(po.get("Block") or "").strip()
                        city_raw = block if block and block.lower() != "na" else district
                        city_norm = normalize_city(city_raw) if city_raw else district
                        localities.append(
                            PinLocalityItem(
                                name=str(po.get("Name") or district).strip(),
                                block=block,
                                division=str(po.get("Division") or "").strip(),
                                district=district,
                                state=state,
                                city=city_norm,
                            )
                        )
                    primary = localities[0]
                    result = PinLookupResponse(
                        pin_code=cleaned,
                        valid_format=True,
                        found=True,
                        city=primary.city,
                        district=primary.district,
                        state=primary.state,
                        localities=localities,
                        source="india_post",
                    )
                    _PIN_CACHE[cleaned] = result
                    return result
    except Exception:
        pass

    return PinLookupResponse(
        pin_code=cleaned,
        valid_format=True,
        found=False,
        message=(
            f"PIN code {cleaned} could not be resolved automatically. "
            "You can still enter your city, state, and locality manually."
        ),
        source="india_post",
    )


def reverse_geocode_coords(lat: float, lng: float) -> ReverseGeocodeResponse:
    """Resolve optional browser GPS coordinates to the nearest supported city/locality."""
    best_city = "Bengaluru"
    best_dist = float("inf")
    for city_name, (clat, clng) in CITY_CENTROIDS.items():
        dist = math.hypot(lat - clat, lng - clng)
        if dist < best_dist:
            best_dist = dist
            best_city = city_name

    pin_code, state, area = CITY_DEFAULT_PIN_AND_STATE.get(
        best_city, ("560001", "Karnataka", best_city)
    )
    return ReverseGeocodeResponse(
        lat=lat,
        lng=lng,
        city=best_city,
        state=state,
        pin_code=pin_code,
        area_locality=area,
        formatted_address=f"{area}, {best_city}, {state} - {pin_code}",
    )


def ensure_default_pin_coverage_seeded(db: Session) -> None:
    """Idempotently populate restaurant_pin_coverage for existing dataset restaurants."""
    existing_count = db.scalar(select(func.count(RestaurantPinCoverage.id))) or 0
    if existing_count > 0:
        return

    restaurants = db.scalars(
        select(Restaurant).order_by(Restaurant.city.asc(), Restaurant.id.asc())
    ).all()
    if not restaurants:
        return

    by_city: dict[str, list[Restaurant]] = {}
    for r in restaurants:
        by_city.setdefault(r.city, []).append(r)

    records: list[RestaurantPinCoverage] = []
    for city_name, city_restaurants in by_city.items():
        pin_specs = CITY_SERVICE_PINS.get(city_name, [])
        for pin_code, start_idx, end_idx, fee in pin_specs:
            for r in city_restaurants[start_idx:end_idx]:
                records.append(
                    RestaurantPinCoverage(
                        restaurant_id=r.id,
                        pin_code=pin_code,
                        delivery_fee=fee,
                        min_order_amount=0,
                        estimated_travel_minutes=12,
                        is_active=True,
                    )
                )

    if records:
        db.add_all(records)
        db.commit()


def get_pin_coordinates(pin_code: str | None) -> tuple[float, float] | None:
    """Resolve locality/city coordinates for a 6-digit PIN code without using home-city fallback."""
    if not pin_code:
        return None
    cleaned = pin_code.strip()
    if cleaned in PIN_COORDINATES:
        return PIN_COORDINATES[cleaned]
    if PIN_CODE_RE.match(cleaned):
        lookup = lookup_pincode(cleaned)
        if lookup.found and lookup.city:
            lat, lng = get_city_coordinates(lookup.city)
            if lat is not None and lng is not None:
                return (lat, lng)
    return None


def resolve_destination_coordinates(
    *,
    user: User | None,
    restaurant: Restaurant | None,
    delivery_lat: float | None = None,
    delivery_lng: float | None = None,
    delivery_pin_code: str | None = None,
    delivery_city: str | None = None,
    delivery_address_id: str | None = None,
    db: Session | None = None,
) -> tuple[float, float] | None:
    """Resolve destination coordinates; returns None for explicitly unresolved PIN/city."""
    if delivery_address_id and user is not None and db is not None:
        addr = db.scalar(
            select(UserAddress).where(
                UserAddress.id == delivery_address_id,
                UserAddress.user_id == user.id,
            )
        )
        if addr is not None:
            if addr.lat is not None and addr.lng is not None:
                return (addr.lat, addr.lng)
            pin_coords = get_pin_coordinates(addr.pin_code)
            if pin_coords is not None:
                return pin_coords
            c_lat, c_lng = get_city_coordinates(addr.city)
            if c_lat is not None and c_lng is not None:
                return (c_lat, c_lng)
            return None

    if delivery_lat is not None and delivery_lng is not None:
        return (delivery_lat, delivery_lng)

    if delivery_pin_code and delivery_pin_code.strip():
        return get_pin_coordinates(delivery_pin_code)

    if delivery_city and delivery_city.strip():
        c_lat, c_lng = get_city_coordinates(delivery_city)
        if c_lat is not None and c_lng is not None:
            if (
                user is not None
                and user.delivery_lat is not None
                and user.delivery_lng is not None
                and normalize_city(delivery_city) == normalize_city(user.city)
            ):
                return (user.delivery_lat, user.delivery_lng)
            return (c_lat, c_lng)
        return None

    if user is not None:
        same_city = (
            restaurant is None
            or normalize_city(user.city) == normalize_city(restaurant.city)
        )
        if same_city and user.delivery_lat is not None and user.delivery_lng is not None:
            return (user.delivery_lat, user.delivery_lng)
        if same_city:
            c_lat, c_lng = get_city_coordinates(user.city)
            if c_lat is not None and c_lng is not None:
                return (c_lat, c_lng)

    if restaurant is not None:
        c_lat, c_lng = get_city_coordinates(restaurant.city)
        if c_lat is not None and c_lng is not None:
            return (c_lat, c_lng)
        return (restaurant.lat, restaurant.lng)

    return (12.9716, 77.5946)


def format_address_string(
    *,
    house_flat_no: str,
    building_street: str,
    area_locality: str,
    city: str,
    state: str,
    pin_code: str,
    landmark: str | None = None,
) -> str:
    parts = [house_flat_no.strip(), building_street.strip()]
    if landmark and landmark.strip():
        parts.append(f"Near {landmark.strip()}")
    parts.extend([area_locality.strip(), f"{city.strip()}, {state.strip()} - {pin_code.strip()}"])
    return ", ".join(p for p in parts if p)


def _sync_user_active_address(db: Session, user: User, addr: UserAddress) -> None:
    user.delivery_address = addr.formatted_address
    user.city = addr.city
    if addr.lat is not None and addr.lng is not None:
        user.delivery_lat = addr.lat
        user.delivery_lng = addr.lng
    else:
        lat, lng = get_city_coordinates(addr.city)
        user.delivery_lat = lat
        user.delivery_lng = lng


def to_address_response(addr: UserAddress) -> UserAddressResponse:
    return UserAddressResponse(
        id=addr.id,
        recipient_name=addr.recipient_name,
        mobile_number=addr.mobile_number,
        pin_code=addr.pin_code,
        state=addr.state,
        city=addr.city,
        area_locality=addr.area_locality,
        house_flat_no=addr.house_flat_no,
        building_street=addr.building_street,
        landmark=addr.landmark,
        address_type=addr.address_type,
        formatted_address=addr.formatted_address,
        lat=addr.lat,
        lng=addr.lng,
        is_default=addr.is_default,
        created_at=addr.created_at,
        updated_at=addr.updated_at,
    )


def list_user_addresses(db: Session, user: User) -> list[UserAddress]:
    return list(
        db.scalars(
            select(UserAddress)
            .where(UserAddress.user_id == user.id)
            .order_by(UserAddress.is_default.desc(), UserAddress.updated_at.desc())
        ).all()
    )


def get_active_user_address(db: Session, user: User, address_id: str | None = None) -> UserAddress | None:
    if address_id:
        addr = db.scalar(
            select(UserAddress).where(UserAddress.id == address_id, UserAddress.user_id == user.id)
        )
        if addr is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected delivery address not found.",
            )
        return addr

    return db.scalar(
        select(UserAddress)
        .where(UserAddress.user_id == user.id)
        .order_by(UserAddress.is_default.desc(), UserAddress.updated_at.desc())
    )


def create_user_address(db: Session, user: User, payload: UserAddressCreateRequest) -> UserAddress:
    existing = list_user_addresses(db, user)
    make_default = payload.is_default or len(existing) == 0

    if make_default:
        for item in existing:
            item.is_default = False

    city_clean = normalize_city(payload.city)
    lat = payload.lat
    lng = payload.lng
    if lat is None or lng is None:
        pin_coords = get_pin_coordinates(payload.pin_code)
        if pin_coords is not None:
            lat, lng = pin_coords
        else:
            lat, lng = get_city_coordinates(city_clean)

    formatted = format_address_string(
        house_flat_no=payload.house_flat_no,
        building_street=payload.building_street,
        area_locality=payload.area_locality,
        city=city_clean,
        state=payload.state,
        pin_code=payload.pin_code,
        landmark=payload.landmark,
    )

    addr = UserAddress(
        user_id=user.id,
        recipient_name=payload.recipient_name.strip(),
        mobile_number=payload.mobile_number.strip(),
        pin_code=payload.pin_code.strip(),
        state=payload.state.strip(),
        city=city_clean,
        area_locality=payload.area_locality.strip(),
        house_flat_no=payload.house_flat_no.strip(),
        building_street=payload.building_street.strip(),
        landmark=payload.landmark.strip() if payload.landmark else None,
        address_type=payload.address_type,
        formatted_address=formatted,
        lat=lat,
        lng=lng,
        is_default=make_default,
    )
    db.add(addr)
    if make_default:
        _sync_user_active_address(db, user, addr)
    db.commit()
    db.refresh(addr)
    return addr


def update_user_address(
    db: Session, user: User, address_id: str, payload: UserAddressUpdateRequest
) -> UserAddress:
    addr = db.scalar(
        select(UserAddress).where(UserAddress.id == address_id, UserAddress.user_id == user.id)
    )
    if addr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found.")

    if payload.recipient_name is not None:
        addr.recipient_name = payload.recipient_name.strip()
    if payload.mobile_number is not None:
        addr.mobile_number = payload.mobile_number.strip()
    if payload.pin_code is not None:
        addr.pin_code = payload.pin_code.strip()
    if payload.state is not None:
        addr.state = payload.state.strip()
    if payload.city is not None:
        addr.city = normalize_city(payload.city)
    if payload.area_locality is not None:
        addr.area_locality = payload.area_locality.strip()
    if payload.house_flat_no is not None:
        addr.house_flat_no = payload.house_flat_no.strip()
    if payload.building_street is not None:
        addr.building_street = payload.building_street.strip()
    if payload.landmark is not None:
        addr.landmark = payload.landmark.strip() or None
    if payload.address_type is not None:
        addr.address_type = payload.address_type
    if payload.lat is not None:
        addr.lat = payload.lat
    if payload.lng is not None:
        addr.lng = payload.lng

    addr.formatted_address = format_address_string(
        house_flat_no=addr.house_flat_no,
        building_street=addr.building_street,
        area_locality=addr.area_locality,
        city=addr.city,
        state=addr.state,
        pin_code=addr.pin_code,
        landmark=addr.landmark,
    )

    if payload.is_default is True:
        for other in list_user_addresses(db, user):
            other.is_default = other.id == addr.id
        _sync_user_active_address(db, user, addr)
    elif addr.is_default:
        _sync_user_active_address(db, user, addr)

    db.commit()
    db.refresh(addr)
    return addr


def select_user_address(db: Session, user: User, address_id: str) -> UserAddress:
    addr = db.scalar(
        select(UserAddress).where(UserAddress.id == address_id, UserAddress.user_id == user.id)
    )
    if addr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found.")

    for item in list_user_addresses(db, user):
        item.is_default = item.id == addr.id
    _sync_user_active_address(db, user, addr)
    db.commit()
    db.refresh(addr)
    return addr


def delete_user_address(db: Session, user: User, address_id: str) -> None:
    addr = db.scalar(
        select(UserAddress).where(UserAddress.id == address_id, UserAddress.user_id == user.id)
    )
    if addr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found.")

    was_default = addr.is_default
    db.delete(addr)
    db.flush()

    if was_default:
        next_addr = db.scalar(
            select(UserAddress)
            .where(UserAddress.user_id == user.id)
            .order_by(UserAddress.updated_at.desc())
        )
        if next_addr is not None:
            next_addr.is_default = True
            _sync_user_active_address(db, user, next_addr)
    db.commit()


def check_restaurant_pin_eligibility(
    db: Session, restaurant_id: str, pin_code: str | None
) -> RestaurantPinCoverage | None:
    """Return active coverage row if pin_code is provided; raises 400 if not deliverable."""
    if not pin_code:
        return None
    cleaned = validate_pin_code(pin_code)
    ensure_default_pin_coverage_seeded(db)
    cov = db.scalar(
        select(RestaurantPinCoverage).where(
            RestaurantPinCoverage.restaurant_id == restaurant_id,
            RestaurantPinCoverage.pin_code == cleaned,
            RestaurantPinCoverage.is_active.is_(True),
        )
    )
    if cov is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"This restaurant does not deliver to PIN code {cleaned}. Please choose another restaurant or delivery address.",
        )
    return cov
