"""Restaurant discovery, filtering, and menu retrieval service."""

from __future__ import annotations

import statistics

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.address import RestaurantPinCoverage
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User
from app.schemas.restaurant import (
    DishResponse,
    RestaurantMenuResponse,
    RestaurantSearchResponse,
    RestaurantSummaryResponse,
)
from app.services.constants import normalize_allergens, normalize_city
from app.services.eta_service import compute_eta
from app.services.location_service import (
    ensure_default_pin_coverage_seeded,
    resolve_destination_coordinates,
    validate_pin_code,
)
from app.services.safety_service import (
    check_allergen_safety,
    check_diet_compatibility,
    detect_prompt_injection,
    resolve_effective_diet,
    sanitize_untrusted_text,
)


def _coords_for_request(
    restaurant: Restaurant,
    user: User | None,
    *,
    delivery_city: str | None = None,
    delivery_pin_code: str | None = None,
) -> tuple[float, float] | None:
    return resolve_destination_coordinates(
        user=user,
        restaurant=restaurant,
        delivery_city=delivery_city,
        delivery_pin_code=delivery_pin_code,
    )


def _evaluate_dish_for_request(
    dish: Dish,
    *,
    effective_diet: str | None,
    effective_allergens: list[str],
    eta_minutes: int | None,
) -> DishResponse:
    is_safe = True
    restriction_reason: str | None = None
    restriction_code: str | None = None

    if effective_diet is not None:
        diet_res = check_diet_compatibility(effective_diet, dish)
        if not diet_res.is_safe:
            is_safe = False
            restriction_reason = diet_res.reason
            restriction_code = diet_res.code

    if is_safe and (effective_allergens or not dish.allergens_known):
        allergen_res = check_allergen_safety(effective_allergens, dish)
        if not allergen_res.is_safe:
            is_safe = False
            restriction_reason = allergen_res.reason
            restriction_code = allergen_res.code

    return DishResponse(
        id=dish.id,
        restaurant_id=dish.restaurant_id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        allergens_known=dish.allergens_known,
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        eta_minutes=eta_minutes,
        is_safe=is_safe,
        restriction_reason=restriction_reason,
        restriction_code=restriction_code,
    )


def _to_restaurant_summary(
    restaurant: Restaurant,
    *,
    user: User | None,
    distance_km: float | None,
    eta_minutes: int | None,
    safe_dish_count: int,
    matching_dishes: list[DishResponse],
    delivery_fee: int | None = None,
) -> RestaurantSummaryResponse:
    raw_desc = restaurant.description or ""
    return RestaurantSummaryResponse(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=sanitize_untrusted_text(raw_desc),
        description_is_untrusted=True,
        contains_suspicious_instructions=detect_prompt_injection(raw_desc),
        lat=restaurant.lat,
        lng=restaurant.lng,
        rating=restaurant.rating,
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        price_band=restaurant.price_band,
        distance_km=distance_km,
        eta_minutes=eta_minutes,
        delivery_fee=delivery_fee,
        safe_dish_count=safe_dish_count,
        matching_dishes=matching_dishes,
    )


def search_restaurants(
    db: Session,
    *,
    user: User | None = None,
    city: str | None = None,
    pin_code: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    diet: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    open_only: bool = True,
    exclude_allergens: list[str] | None = None,
    limit: int = 20,
) -> RestaurantSearchResponse:
    cleaned_pin: str | None = None
    coverage_map: dict[str, RestaurantPinCoverage] = {}
    if pin_code and pin_code.strip():
        cleaned_pin = validate_pin_code(pin_code)
        ensure_default_pin_coverage_seeded(db)
        cov_rows = list(
            db.scalars(
                select(RestaurantPinCoverage).where(
                    RestaurantPinCoverage.pin_code == cleaned_pin,
                    RestaurantPinCoverage.is_active.is_(True),
                )
            ).all()
        )
        coverage_map = {row.restaurant_id: row for row in cov_rows}
        if not coverage_map:
            return RestaurantSearchResponse(
                city=normalize_city(city) if city else None,
                pin_code=cleaned_pin,
                total_results=0,
                restaurants=[],
                message=(
                    f"No restaurants currently deliver to PIN code {cleaned_pin}. "
                    "Try another nearby PIN code or delivery address."
                ),
            )

    target_city = normalize_city(city) if city else (None if cleaned_pin else (user.city if user else None))

    requested_diet = "veg" if veg_only and not diet else diet
    if user is not None:
        effective_diet: str | None = resolve_effective_diet(user.diet, requested_diet)
        effective_allergens = normalize_allergens(
            list(user.allergens or []) + list(exclude_allergens or [])
        )
    else:
        effective_diet = resolve_effective_diet("nonveg", requested_diet) if requested_diet else None
        effective_allergens = normalize_allergens(exclude_allergens)

    stmt = select(Restaurant).options(selectinload(Restaurant.dishes))
    if coverage_map:
        stmt = stmt.where(Restaurant.id.in_(list(coverage_map.keys())))
    if target_city:
        stmt = stmt.where(func.lower(Restaurant.city) == target_city.lower())
    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine).like(f"%{cuisine.strip().lower()}%"))
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    restaurants = list(db.scalars(stmt).all())
    query_lc = query.strip().lower() if query and query.strip() else None

    results: list[RestaurantSummaryResponse] = []
    for restaurant in restaurants:
        coords = _coords_for_request(
            restaurant,
            user,
            delivery_city=target_city,
            delivery_pin_code=cleaned_pin,
        )
        rest_name_match = (
            query_lc is not None
            and (
                query_lc in restaurant.name.lower()
                or query_lc in restaurant.cuisine.lower()
                or query_lc == restaurant.id.lower()
            )
        )

        safe_dishes: list[DishResponse] = []
        matching_dishes: list[DishResponse] = []
        prep_values: list[int] = []

        for dish in restaurant.dishes:
            eta_res = (
                compute_eta(
                    prep_minutes=dish.prep_minutes,
                    restaurant_lat=restaurant.lat,
                    restaurant_lng=restaurant.lng,
                    user_lat=coords[0],
                    user_lng=coords[1],
                )
                if coords is not None
                else None
            )
            evaluated = _evaluate_dish_for_request(
                dish,
                effective_diet=effective_diet,
                effective_allergens=effective_allergens,
                eta_minutes=eta_res.eta_minutes if eta_res is not None else None,
            )
            if not evaluated.is_safe:
                continue

            safe_dishes.append(evaluated)
            prep_values.append(dish.prep_minutes)

            if max_price is not None and dish.price > max_price:
                continue
            if min_spice is not None and dish.spice_level < min_spice:
                continue
            if max_spice is not None and dish.spice_level > max_spice:
                continue
            if max_eta is not None and (eta_res is None or eta_res.eta_minutes > max_eta):
                continue
            if query_lc is not None and not rest_name_match and query_lc not in dish.name.lower():
                continue

            matching_dishes.append(evaluated)

        has_dish_filters = any(
            v is not None for v in (max_price, min_spice, max_spice, max_eta)
        ) or (query_lc is not None and not rest_name_match)

        if has_dish_filters and not matching_dishes:
            continue
        if (effective_diet in ("veg", "jain", "eggetarian") or effective_allergens) and not safe_dishes:
            continue

        median_prep = int(round(statistics.median(prep_values))) if prep_values else 15
        rest_eta = (
            compute_eta(
                prep_minutes=median_prep,
                restaurant_lat=restaurant.lat,
                restaurant_lng=restaurant.lng,
                user_lat=coords[0],
                user_lng=coords[1],
            )
            if coords is not None
            else None
        )
        # If matching dishes exist, sort best-rated / cheapest first
        matching_dishes.sort(key=lambda d: (-d.rating, d.price, d.eta_minutes or 999))
        display_eta = (
            min(d.eta_minutes for d in matching_dishes if d.eta_minutes is not None)
            if matching_dishes and max_eta is not None and any(d.eta_minutes is not None for d in matching_dishes)
            else (rest_eta.eta_minutes if rest_eta is not None else None)
        )

        cov_row = coverage_map.get(restaurant.id)
        results.append(
            _to_restaurant_summary(
                restaurant,
                user=user,
                distance_km=rest_eta.distance_km if rest_eta is not None else None,
                eta_minutes=display_eta,
                safe_dish_count=len(safe_dishes),
                matching_dishes=matching_dishes[:5],
                delivery_fee=cov_row.delivery_fee if cov_row else None,
            )
        )

    results.sort(key=lambda r: (-r.rating, r.eta_minutes or 999, r.id))
    limited = results[: max(1, min(limit, 50))]
    return RestaurantSearchResponse(
        city=target_city,
        pin_code=cleaned_pin,
        total_results=len(results),
        restaurants=limited,
    )


def get_restaurant_detail(
    db: Session,
    restaurant_id: str,
    user: User | None = None,
) -> RestaurantSummaryResponse:
    restaurant = db.scalar(
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.id == restaurant_id)
    )
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )

    coords = _coords_for_request(restaurant, user)
    prep_values = [d.prep_minutes for d in restaurant.dishes] or [15]
    rest_eta = (
        compute_eta(
            prep_minutes=int(round(statistics.median(prep_values))),
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
            user_lat=coords[0],
            user_lng=coords[1],
        )
        if coords is not None
        else None
    )
    effective_diet = user.diet if user is not None else None
    effective_allergens = normalize_allergens(user.allergens) if user is not None else []
    safe_count = sum(
        1
        for d in restaurant.dishes
        if _evaluate_dish_for_request(
            d,
            effective_diet=effective_diet,
            effective_allergens=effective_allergens,
            eta_minutes=None,
        ).is_safe
    )
    return _to_restaurant_summary(
        restaurant,
        user=user,
        distance_km=rest_eta.distance_km if rest_eta is not None else None,
        eta_minutes=rest_eta.eta_minutes if rest_eta is not None else None,
        safe_dish_count=safe_count,
        matching_dishes=[],
    )


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    *,
    user: User | None = None,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    include_restricted: bool = False,
) -> RestaurantMenuResponse:
    restaurant = db.scalar(
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.id == restaurant_id)
    )
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )

    u_lat, u_lng = _coords_for_request(restaurant, user)
    effective_diet = user.diet if user is not None else None
    effective_allergens = normalize_allergens(user.allergens) if user is not None else []

    dishes_out: list[DishResponse] = []
    safe_count = 0
    for dish in sorted(restaurant.dishes, key=lambda d: d.id):
        eta_res = compute_eta(
            prep_minutes=dish.prep_minutes,
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
            user_lat=u_lat,
            user_lng=u_lng,
        )
        evaluated = _evaluate_dish_for_request(
            dish,
            effective_diet=effective_diet,
            effective_allergens=effective_allergens,
            eta_minutes=eta_res.eta_minutes,
        )
        if evaluated.is_safe:
            safe_count += 1
        elif not include_restricted:
            continue

        if max_price is not None and dish.price > max_price:
            continue
        if min_spice is not None and dish.spice_level < min_spice:
            continue
        if max_spice is not None and dish.spice_level > max_spice:
            continue
        dishes_out.append(evaluated)

    prep_values = [d.prep_minutes for d in restaurant.dishes] or [15]
    rest_eta = compute_eta(
        prep_minutes=int(round(statistics.median(prep_values))),
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        user_lat=u_lat,
        user_lng=u_lng,
    )
    summary = _to_restaurant_summary(
        restaurant,
        user=user,
        distance_km=rest_eta.distance_km if rest_eta is not None else None,
        eta_minutes=rest_eta.eta_minutes if rest_eta is not None else None,
        safe_dish_count=safe_count,
        matching_dishes=[],
    )
    return RestaurantMenuResponse(
        restaurant=summary,
        total_dishes=len(dishes_out),
        dishes=dishes_out,
    )


def get_dish_detail(db: Session, dish_id: str, user: User | None = None) -> DishResponse:
    dish = db.scalar(
        select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == dish_id)
    )
    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dish '{dish_id}' not found.",
        )

    u_lat, u_lng = _coords_for_request(dish.restaurant, user)
    eta_res = compute_eta(
        prep_minutes=dish.prep_minutes,
        restaurant_lat=dish.restaurant.lat,
        restaurant_lng=dish.restaurant.lng,
        user_lat=u_lat,
        user_lng=u_lng,
    )
    return _evaluate_dish_for_request(
        dish,
        effective_diet=user.diet if user is not None else None,
        effective_allergens=normalize_allergens(user.allergens) if user is not None else [],
        eta_minutes=eta_res.eta_minutes,
    )

