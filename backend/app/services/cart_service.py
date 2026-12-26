"""User-scoped cart service with safety checks and deterministic hash calculation."""

from __future__ import annotations

import hashlib
import json

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.models.cart import Cart, CartIdempotencyRecord, CartItem
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User
from app.schemas.cart import (
    CartBudgetStatus,
    CartItemResponse,
    CartResponse,
    CartRestaurantInfo,
)
from app.services.eta_service import compute_eta, resolve_user_coordinates
from app.services.safety_service import (
    check_budget,
    check_dish_safety,
    check_restaurant_open,
)


def _error_detail(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def get_or_create_cart(db: Session, user: User) -> Cart:
    cart = db.scalar(
        select(Cart)
        .options(
            selectinload(Cart.restaurant),
            selectinload(Cart.items).selectinload(CartItem.dish),
        )
        .where(Cart.user_id == user.id)
    )
    if cart is None:
        cart = Cart(user_id=user.id, version=1)
        db.add(cart)
        db.commit()
        cart = db.scalar(
            select(Cart)
            .options(
                selectinload(Cart.restaurant),
                selectinload(Cart.items).selectinload(CartItem.dish),
            )
            .where(Cart.user_id == user.id)
        )
    assert cart is not None
    return cart


def compute_cart_hash(
    cart: Cart,
    *,
    delivery_address: str,
    delivery_fee: int,
    total_amount: int,
) -> str:
    canonical_items = sorted(
        (
            {
                "dish_id": item.dish_id,
                "quantity": item.quantity,
                "unit_price": item.dish.price,
                "notes": (item.notes or "").strip(),
            }
            for item in cart.items
        ),
        key=lambda x: x["dish_id"],
    )
    payload = {
        "restaurant_id": cart.restaurant_id,
        "delivery_address": delivery_address.strip(),
        "delivery_fee": delivery_fee,
        "total_amount": total_amount,
        "items": canonical_items,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_cart_response(
    cart: Cart,
    user: User,
    *,
    delivery_address: str | None = None,
    delivery_lat: float | None = None,
    delivery_lng: float | None = None,
    delivery_pin_code: str | None = None,
    delivery_address_id: str | None = None,
    db: Session | None = None,
) -> CartResponse:
    settings = get_settings()
    address = (delivery_address if delivery_address is not None else user.delivery_address or "").strip()
    clean_pin = delivery_pin_code.strip() if delivery_pin_code and delivery_pin_code.strip() else None

    if not cart.items or cart.restaurant is None:
        return CartResponse(
            cart_id=cart.id,
            version=cart.version,
            restaurant=None,
            items=[],
            item_count=0,
            subtotal=0,
            delivery_fee=0,
            total_amount=0,
            delivery_address=address,
            delivery_pin_code=clean_pin,
            delivery_eligible=True,
            budget_status=CartBudgetStatus(
                user_budget=user.default_budget,
                high_value_threshold=settings.high_value_order_threshold_inr,
            ),
            warnings=[],
        )

    restaurant = cart.restaurant
    items_out: list[CartItemResponse] = []
    warnings: list[str] = []
    subtotal = 0
    item_count = 0
    max_prep = 0

    for item in cart.items:
        dish = item.dish
        line_total = dish.price * item.quantity
        subtotal += line_total
        item_count += item.quantity
        max_prep = max(max_prep, dish.prep_minutes)

        safety = check_dish_safety(user, dish)
        warnings.extend(safety.warnings)
        if not safety.is_safe and safety.reason:
            warnings.append(safety.reason)

        items_out.append(
            CartItemResponse(
                dish_id=dish.id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=dish.allergens,
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=line_total,
                prep_minutes=dish.prep_minutes,
                notes=item.notes,
            )
        )

    if not restaurant.is_open:
        warnings.append(f"'{restaurant.name}' is currently closed and cannot accept orders.")

    delivery_fee = settings.delivery_fee_inr
    delivery_eligible = True
    if clean_pin and db is not None:
        from app.services.location_service import check_restaurant_pin_eligibility

        try:
            cov = check_restaurant_pin_eligibility(db, restaurant.id, clean_pin)
            if cov is not None:
                delivery_fee = cov.delivery_fee
        except HTTPException:
            delivery_eligible = False
            warnings.append(
                f"'{restaurant.name}' does not deliver to PIN code {clean_pin}. "
                "Please choose a restaurant delivering to this PIN or switch your delivery address."
            )

    total_amount = subtotal + delivery_fee

    from app.services.location_service import resolve_destination_coordinates

    coords = resolve_destination_coordinates(
        user=user,
        restaurant=restaurant,
        delivery_lat=delivery_lat,
        delivery_lng=delivery_lng,
        delivery_pin_code=clean_pin,
        delivery_address_id=delivery_address_id,
        db=db,
    )
    eta = (
        compute_eta(
            prep_minutes=max_prep,
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
            user_lat=coords[0],
            user_lng=coords[1],
        )
        if coords is not None
        else None
    )

    budget = check_budget(
        total_amount,
        user.default_budget,
        high_value_threshold=settings.high_value_order_threshold_inr,
    )
    warnings.extend(budget.warnings)

    return CartResponse(
        cart_id=cart.id,
        version=cart.version,
        restaurant=CartRestaurantInfo(
            id=restaurant.id,
            name=restaurant.name,
            city=restaurant.city,
            cuisine=restaurant.cuisine,
            is_open=restaurant.is_open,
            open_hours=restaurant.open_hours,
        ),
        items=items_out,
        item_count=item_count,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        distance_km=eta.distance_km if eta is not None else None,
        eta_minutes=eta.eta_minutes if eta is not None else None,
        delivery_address=address,
        delivery_pin_code=clean_pin,
        delivery_eligible=delivery_eligible,
        budget_status=CartBudgetStatus(
            user_budget=budget.user_budget,
            high_value_threshold=budget.high_value_threshold,
            exceeds_user_budget=budget.exceeds_user_budget,
            requires_high_value_confirm=budget.requires_high_value_confirm,
        ),
        warnings=list(dict.fromkeys(warnings)),
    )


def add_item_to_cart(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int,
    notes: str | None = None,
    replace_cart: bool = False,
    idempotency_key: str | None = None,
    delivery_pin_code: str | None = None,
) -> CartResponse:
    clean_idem = idempotency_key.strip()[:80] if idempotency_key and idempotency_key.strip() else None
    if clean_idem:
        existing_cart = get_or_create_cart(db, user)
        seen = db.scalar(
            select(CartIdempotencyRecord).where(
                CartIdempotencyRecord.cart_id == existing_cart.id,
                CartIdempotencyRecord.idempotency_key == clean_idem,
            )
        )
        if seen is not None:
            return build_cart_response(existing_cart, user)

    dish = db.scalar(select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == dish_id))
    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_error_detail("DISH_NOT_FOUND", f"Dish '{dish_id}' does not exist."),
        )

    open_check = check_restaurant_open(dish.restaurant)
    if not open_check.is_safe:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_error_detail(open_check.code or "RESTAURANT_CLOSED", open_check.reason or "Restaurant is closed."),
        )

    if delivery_pin_code and delivery_pin_code.strip():
        from app.services.location_service import check_restaurant_pin_eligibility

        check_restaurant_pin_eligibility(db, dish.restaurant_id, delivery_pin_code)

    safety = check_dish_safety(user, dish)
    if not safety.is_safe:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_error_detail(safety.code or "SAFETY_VIOLATION", safety.reason or "Dish violates safety policy."),
        )

    cart = get_or_create_cart(db, user)
    if cart.restaurant_id is not None and cart.restaurant_id != dish.restaurant_id:
        if not replace_cart:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=_error_detail(
                    "DIFFERENT_RESTAURANT",
                    (
                        f"Your cart already contains items from '{cart.restaurant.name if cart.restaurant else cart.restaurant_id}'. "
                        "Clear the cart or pass replace_cart=true to switch restaurants."
                    ),
                ),
            )
        cart.items.clear()
        db.flush()
        cart.restaurant_id = dish.restaurant_id

    if cart.restaurant_id is None:
        cart.restaurant_id = dish.restaurant_id

    existing = next((i for i in cart.items if i.dish_id == dish.id), None)
    if existing is not None:
        new_qty = existing.quantity + quantity
        if new_qty > 50:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=_error_detail("QUANTITY_LIMIT", "Maximum quantity per dish is 50."),
            )
        existing.quantity = new_qty
        if notes is not None:
            existing.notes = notes.strip() or None
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=quantity,
                notes=notes.strip() if notes else None,
            )
        )

    if clean_idem:
        db.add(CartIdempotencyRecord(cart_id=cart.id, idempotency_key=clean_idem))

    cart.version += 1
    db.commit()
    db.expire_all()
    refreshed = get_or_create_cart(db, user)
    return build_cart_response(refreshed, user)


def update_cart_item(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int,
    notes: str | None = None,
) -> CartResponse:
    cart = get_or_create_cart(db, user)
    existing = next((i for i in cart.items if i.dish_id == dish_id), None)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_error_detail("ITEM_NOT_IN_CART", f"Dish '{dish_id}' is not in your cart."),
        )

    if quantity == 0:
        db.delete(existing)
        remaining = [i for i in cart.items if i.dish_id != dish_id]
        if not remaining:
            cart.restaurant_id = None
    else:
        dish = existing.dish
        restaurant = db.get(Restaurant, dish.restaurant_id)
        if restaurant is not None:
            open_check = check_restaurant_open(restaurant)
            if not open_check.is_safe:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=_error_detail(open_check.code or "RESTAURANT_CLOSED", open_check.reason or "Restaurant is closed."),
                )
        safety = check_dish_safety(user, dish)
        if not safety.is_safe:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=_error_detail(safety.code or "SAFETY_VIOLATION", safety.reason or "Dish violates safety policy."),
            )
        existing.quantity = quantity
        if notes is not None:
            existing.notes = notes.strip() or None

    cart.version += 1
    db.commit()
    db.expire_all()
    refreshed = get_or_create_cart(db, user)
    return build_cart_response(refreshed, user)


def remove_cart_item(db: Session, user: User, dish_id: str) -> CartResponse:
    return update_cart_item(db, user, dish_id=dish_id, quantity=0)


def clear_cart(db: Session, user: User) -> CartResponse:
    cart = get_or_create_cart(db, user)
    cart.items.clear()
    cart.restaurant_id = None
    cart.version += 1
    db.commit()
    db.expire_all()
    refreshed = get_or_create_cart(db, user)
    return build_cart_response(refreshed, user)
