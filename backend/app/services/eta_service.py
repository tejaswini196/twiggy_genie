"""Deterministic ETA calculation using Haversine distance and dish prep time."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.services.constants import get_city_coordinates

EARTH_RADIUS_KM = 6371.0
MINUTES_PER_KM = 2.4  # ~25 km/h urban delivery speed
MIN_TRAVEL_MINUTES = 5


@dataclass(frozen=True)
class ETAResult:
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    eta_minutes: int


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def resolve_user_coordinates(
    user_lat: float | None,
    user_lng: float | None,
    user_city: str,
    fallback_lat: float,
    fallback_lng: float,
) -> tuple[float, float]:
    if user_lat is not None and user_lng is not None:
        return (user_lat, user_lng)
    city_lat, city_lng = get_city_coordinates(user_city)
    if city_lat is not None and city_lng is not None:
        return (city_lat, city_lng)
    return (fallback_lat, fallback_lng)


def compute_eta(
    *,
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float,
    user_lng: float,
) -> ETAResult:
    distance = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    travel = max(MIN_TRAVEL_MINUTES, math.ceil(distance * MINUTES_PER_KM))
    return ETAResult(
        distance_km=round(distance, 2),
        prep_minutes=prep_minutes,
        travel_minutes=travel,
        eta_minutes=prep_minutes + travel,
    )

