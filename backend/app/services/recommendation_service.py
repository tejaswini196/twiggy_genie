"""Intelligent food recommendation service (Feature A) — safety strictly takes priority."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.preference import UserPreference
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.constants import normalize_allergens, normalize_city
from app.services.eta_service import compute_eta, resolve_user_coordinates
from app.services.safety_service import (
    check_dish_safety,
    detect_prompt_injection,
    sanitize_untrusted_text,
)

_MEAL_CUISINES: dict[str, set[str]] = {
    "Breakfast": {"South Indian", "Healthy"},
    "Lunch": {"North Indian", "Biryani", "South Indian", "Healthy"},
    "Evening Snacks": {"Street Food", "Desserts", "Chinese"},
    "Dinner": {"North Indian", "Biryani", "Chinese", "Seafood", "South Indian"},
    "Late Night": {"Biryani", "Chinese", "Street Food", "Desserts"},
}


def _meal_period(hour: int) -> str:
    if 5 <= hour < 11:
        return "Breakfast"
    if 11 <= hour < 16:
        return "Lunch"
    if 16 <= hour < 19:
        return "Evening Snacks"
    if 19 <= hour < 23:
        return "Dinner"
    return "Late Night"


def get_recommendations(
    db: Session,
    user: User,
    *,
    city: str | None = None,
    limit: int = 8,
    local_hour: int | None = None,
) -> dict[str, Any]:
    target_city = normalize_city(city) if city else user.city
    hour = local_hour if local_hour is not None else datetime.now().hour
    period = _meal_period(hour)
    meal_cuisines = _MEAL_CUISINES.get(period, set())

    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    preferred_cuisines = {c.lower() for c in (pref.preferred_cuisines if pref else [])}
    spice_pref = pref.preferred_spice_level if pref else None
    budget_max = (pref.preferred_budget_max if pref and pref.preferred_budget_max else None) or user.default_budget
    budget_min = pref.preferred_budget_min if pref else None

    restaurants = list(
        db.scalars(
            select(Restaurant)
            .options(selectinload(Restaurant.dishes))
            .where(
                func.lower(Restaurant.city) == target_city.lower(),
                Restaurant.is_open.is_(True),
            )
        ).all()
    )

    candidates: list[dict[str, Any]] = []
    for rest in restaurants:
        u_lat, u_lng = resolve_user_coordinates(
            user.delivery_lat,
            user.delivery_lng,
            user.city,
            rest.lat,
            rest.lng,
        )
        for dish in rest.dishes:
            # Safety restrictions ALWAYS take priority over recommendations
            safety = check_dish_safety(user, dish)
            if not safety.is_safe:
                continue

            eta = compute_eta(
                prep_minutes=dish.prep_minutes,
                restaurant_lat=rest.lat,
                restaurant_lng=rest.lng,
                user_lat=u_lat,
                user_lng=u_lng,
            )

            score = (dish.rating * 1.5) + (rest.rating * 1.0)
            reasons: list[str] = [f"Matches {user.diet.upper()} diet"]
            if user.allergens:
                reasons.append(f"free of {', '.join(normalize_allergens(user.allergens))}")

            if rest.cuisine.lower() in preferred_cuisines:
                score += 3.0
                reasons.append(f"matches your {rest.cuisine} preference")
            elif rest.cuisine in meal_cuisines:
                score += 1.2
                reasons.append(f"great for {period.lower()}")

            if budget_max is not None:
                if dish.price <= budget_max:
                    score += 1.8
                    reasons.append(f"under ₹{budget_max}")
                else:
                    score -= 2.0
            if budget_min is not None and dish.price >= budget_min:
                score += 0.4

            if spice_pref is not None:
                diff = abs(dish.spice_level - spice_pref)
                if diff == 0:
                    score += 1.6
                    reasons.append(f"exact spice match ({dish.spice_level}/5)")
                elif diff == 1:
                    score += 0.8

            if dish.prep_minutes <= 15:
                score += 1.0
                reasons.append(f"quick prep ({dish.prep_minutes}m)")

            candidates.append(
                {
                    "score": round(score, 2),
                    "restaurant_id": rest.id,
                    "restaurant_name": rest.name,
                    "cuisine": rest.cuisine,
                    "restaurant_rating": rest.rating,
                    "description_is_untrusted": True,
                    "contains_suspicious_instructions": detect_prompt_injection(rest.description),
                    "restaurant_description": sanitize_untrusted_text(rest.description),
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "price": dish.price,
                    "veg_type": dish.veg_type,
                    "jain_friendly": dish.jain_friendly,
                    "spice_level": dish.spice_level,
                    "allergens": dish.allergens,
                    "prep_minutes": dish.prep_minutes,
                    "eta_minutes": eta.eta_minutes,
                    "rating": dish.rating,
                    "reason": "; ".join(reasons[:4]),
                }
            )

    candidates.sort(key=lambda c: (-c["score"], c["eta_minutes"], c["price"], c["dish_id"]))
    # Pick at most 1 top dish per restaurant for diversity
    picked: list[dict[str, Any]] = []
    seen_rests: set[str] = set()
    for item in candidates:
        if item["restaurant_id"] in seen_rests:
            continue
        seen_rests.add(item["restaurant_id"])
        picked.append(item)
        if len(picked) >= max(1, min(limit, 20)):
            break

    return {
        "city": target_city,
        "meal_period": period,
        "recommendations": picked,
    }
