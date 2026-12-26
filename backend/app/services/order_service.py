"""Order preview, secure confirmation, atomic placement, lifecycle simulation, and cancellation."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.models.cart import Cart, CartItem
from app.models.order import Order, OrderConfirmation, OrderItem
from app.models.restaurant import Restaurant
from app.models.user import User
from app.schemas.cart import CartBudgetStatus, CartRestaurantInfo
from app.schemas.order import (
    OrderItemSnapshotResponse,
    OrderPreviewResponse,
    OrderResponse,
    OrderStatusStep,
)
from app.services.cart_service import build_cart_response, compute_cart_hash, get_or_create_cart
from app.services.eta_service import resolve_user_coordinates
from app.services.location_service import (
    check_restaurant_pin_eligibility,
    get_active_user_address,
    resolve_destination_coordinates,
)
from app.services.safety_service import check_dish_safety, check_restaurant_open

LIFECYCLE_STEPS: tuple[str, ...] = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)
CANCELLABLE_STATUSES: frozenset[str] = frozenset({"PLACED", "ACCEPTED"})


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _error_detail(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def compute_lifecycle(
    order: Order,
    *,
    now: datetime | None = None,
    step_seconds: int | None = None,
) -> tuple[str, list[OrderStatusStep]]:
    """Deterministic lifecycle progression based on elapsed seconds since placed_at."""
    current_time = _ensure_utc(now or datetime.now(timezone.utc))
    placed = _ensure_utc(order.placed_at)
    interval = step_seconds if step_seconds is not None else get_settings().order_status_step_seconds

    if order.status == "CANCELLED":
        history = [
            OrderStatusStep(status="PLACED", reached=True, timestamp=placed),
            OrderStatusStep(
                status="CANCELLED",
                reached=True,
                timestamp=_ensure_utc(order.cancelled_at) if order.cancelled_at else current_time,
            ),
        ]
        return "CANCELLED", history

    elapsed = max(0.0, (current_time - placed).total_seconds())
    step_idx = min(len(LIFECYCLE_STEPS) - 1, int(elapsed // max(1, interval)))
    current_status = LIFECYCLE_STEPS[step_idx]
    history = [
        OrderStatusStep(
            status=step,
            reached=(idx <= step_idx),
            timestamp=(placed + timedelta(seconds=idx * max(1, interval))) if idx <= step_idx else None,
        )
        for idx, step in enumerate(LIFECYCLE_STEPS)
    ]
    return current_status, history


def _to_order_response(order: Order, *, now: datetime | None = None) -> OrderResponse:
    current_status, history = compute_lifecycle(order, now=now)
    return OrderResponse(
        order_id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else order.restaurant_id,
        status=current_status,
        status_history=history,
        can_cancel=current_status in CANCELLABLE_STATUSES,
        delivery_address=order.delivery_address,
        delivery_pin_code=order.delivery_pin_code,
        delivery_address_id=order.delivery_address_id,
        subtotal=order.subtotal,
        delivery_fee=order.delivery_fee,
        total_amount=order.total_amount,
        eta_minutes=order.eta_minutes,
        items=[
            OrderItemSnapshotResponse(
                dish_id=item.dish_id,
                name=item.dish_name_snapshot,
                unit_price=item.unit_price_snapshot,
                quantity=item.quantity,
                line_total=item.unit_price_snapshot * item.quantity,
                veg_type=item.veg_type_snapshot,
                allergens=item.allergens_snapshot,
                notes=item.notes,
            )
            for item in order.items
        ],
        placed_at=_ensure_utc(order.placed_at),
        updated_at=_ensure_utc(order.updated_at) if order.updated_at else _ensure_utc(order.placed_at),
        cancelled_at=_ensure_utc(order.cancelled_at) if order.cancelled_at else None,
        cancel_reason=order.cancel_reason,
    )


def preview_order(
    db: Session,
    user: User,
    *,
    delivery_address: str | None = None,
    delivery_pin_code: str | None = None,
    delivery_address_id: str | None = None,
    delivery_lat: float | None = None,
    delivery_lng: float | None = None,
) -> OrderPreviewResponse:
    settings = get_settings()
    cart = get_or_create_cart(db, user)
    if not cart.items or cart.restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_error_detail("EMPTY_CART", "Your cart is empty. Add items before previewing an order."),
        )

    restaurant = cart.restaurant
    open_check = check_restaurant_open(restaurant)
    if not open_check.is_safe:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_error_detail(open_check.code or "RESTAURANT_CLOSED", open_check.reason or "Restaurant is closed."),
        )

    for item in cart.items:
        safety = check_dish_safety(user, item.dish)
        if not safety.is_safe:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=_error_detail(safety.code or "SAFETY_VIOLATION", safety.reason or "Cart contains unsafe dish."),
            )

    resolved_address_id = delivery_address_id
    resolved_pin = delivery_pin_code.strip() if delivery_pin_code and delivery_pin_code.strip() else None
    resolved_address_text = delivery_address
    resolved_lat = delivery_lat
    resolved_lng = delivery_lng

    if resolved_address_id:
        saved_addr = get_active_user_address(db, user, resolved_address_id)
        if saved_addr is not None:
            resolved_address_text = saved_addr.formatted_address
            resolved_pin = saved_addr.pin_code
            if resolved_lat is None:
                resolved_lat = saved_addr.lat
            if resolved_lng is None:
                resolved_lng = saved_addr.lng
    elif not resolved_address_text and not resolved_pin:
        default_addr = get_active_user_address(db, user)
        if default_addr is not None:
            resolved_address_id = default_addr.id
            resolved_address_text = default_addr.formatted_address
            resolved_pin = default_addr.pin_code
            if resolved_lat is None:
                resolved_lat = default_addr.lat
            if resolved_lng is None:
                resolved_lng = default_addr.lng

    cov = check_restaurant_pin_eligibility(db, restaurant.id, resolved_pin)

    cart_view = build_cart_response(
        cart,
        user,
        delivery_address=resolved_address_text,
        delivery_lat=resolved_lat,
        delivery_lng=resolved_lng,
        delivery_pin_code=resolved_pin,
        delivery_address_id=resolved_address_id,
        db=db,
    )
    if not cart_view.delivery_address.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_error_detail(
                "MISSING_DELIVERY_ADDRESS",
                "Delivery address is required before previewing or placing an order. Please provide your delivery address.",
            ),
        )
    if cart_view.eta_minutes is None or cart_view.distance_km is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_error_detail(
                "UNRESOLVED_DELIVERY_DESTINATION",
                "Unable to resolve coordinates for the selected delivery PIN code or city. Please select a valid locality or saved address.",
            ),
        )

    effective_delivery_fee = cov.delivery_fee if cov is not None else cart_view.delivery_fee
    effective_total = cart_view.subtotal + effective_delivery_fee
    requires_high_value = effective_total > settings.high_value_order_threshold_inr

    cart_hash = compute_cart_hash(
        cart,
        delivery_address=cart_view.delivery_address,
        delivery_fee=effective_delivery_fee,
        total_amount=effective_total,
    )

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.confirmation_ttl_minutes)
    confirmation_id = f"conf_{secrets.token_urlsafe(24)}"

    confirmation = OrderConfirmation(
        id=confirmation_id,
        user_id=user.id,
        cart_id=cart.id,
        restaurant_id=restaurant.id,
        cart_hash=cart_hash,
        cart_version=cart.version,
        delivery_address=cart_view.delivery_address,
        delivery_pin_code=resolved_pin,
        delivery_address_id=resolved_address_id,
        subtotal=cart_view.subtotal,
        delivery_fee=effective_delivery_fee,
        total_amount=effective_total,
        eta_minutes=cart_view.eta_minutes or 0,
        requires_high_value_confirm=requires_high_value,
        high_value_confirmed=False,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(confirmation)
    db.commit()

    return OrderPreviewResponse(
        confirmation_id=confirmation_id,
        expires_at=expires_at,
        restaurant=cart_view.restaurant or CartRestaurantInfo(
            id=restaurant.id,
            name=restaurant.name,
            city=restaurant.city,
            cuisine=restaurant.cuisine,
            is_open=restaurant.is_open,
            open_hours=restaurant.open_hours,
        ),
        items=cart_view.items,
        delivery_address=cart_view.delivery_address,
        delivery_pin_code=resolved_pin,
        delivery_address_id=resolved_address_id,
        subtotal=cart_view.subtotal,
        delivery_fee=effective_delivery_fee,
        total_amount=effective_total,
        distance_km=cart_view.distance_km or 0.0,
        eta_minutes=cart_view.eta_minutes or 0,
        requires_high_value_confirm=confirmation.requires_high_value_confirm,
        budget_status=CartBudgetStatus.model_validate(cart_view.budget_status.model_dump()),
        warnings=cart_view.warnings,
    )


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> OrderResponse:
    now = datetime.now(timezone.utc)

    # Lock confirmation row on PostgreSQL; atomic conditional UPDATE below handles all backends
    conf_stmt = select(OrderConfirmation).where(OrderConfirmation.id == confirmation_id)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        conf_stmt = conf_stmt.with_for_update()

    confirmation = db.scalar(conf_stmt)
    if confirmation is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_error_detail("INVALID_CONFIRMATION", "Invalid confirmation ID. Call preview_order first."),
        )

    if confirmation.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=_error_detail("CONFIRMATION_USER_MISMATCH", "This confirmation ID belongs to another user."),
        )

    if confirmation.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_error_detail("CONFIRMATION_ALREADY_USED", "This confirmation ID has already been used."),
        )

    if _ensure_utc(confirmation.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_error_detail("CONFIRMATION_EXPIRED", "This confirmation ID has expired. Call preview_order again."),
        )

    cart = get_or_create_cart(db, user)
    if not cart.items or cart.restaurant_id != confirmation.restaurant_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_error_detail("CART_MODIFIED", "Your cart changed after preview. Call preview_order again."),
        )

    restaurant = db.get(Restaurant, confirmation.restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_error_detail("RESTAURANT_NOT_FOUND", "Restaurant no longer exists."),
        )

    open_check = check_restaurant_open(restaurant)
    if not open_check.is_safe:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_error_detail(open_check.code or "RESTAURANT_CLOSED", open_check.reason or "Restaurant is closed."),
        )

    for item in cart.items:
        safety = check_dish_safety(user, item.dish)
        if not safety.is_safe:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=_error_detail(safety.code or "SAFETY_VIOLATION", safety.reason or "Cart contains unsafe dish."),
            )

    if not confirmation.delivery_address or not confirmation.delivery_address.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_error_detail(
                "MISSING_DELIVERY_ADDRESS",
                "Delivery address is required before placing an order.",
            ),
        )

    cov = check_restaurant_pin_eligibility(db, restaurant.id, confirmation.delivery_pin_code)
    current_view = build_cart_response(
        cart,
        user,
        delivery_address=confirmation.delivery_address,
        delivery_pin_code=confirmation.delivery_pin_code,
        delivery_address_id=confirmation.delivery_address_id,
        db=db,
    )
    effective_fee = cov.delivery_fee if cov is not None else current_view.delivery_fee
    effective_total = current_view.subtotal + effective_fee
    current_hash = compute_cart_hash(
        cart,
        delivery_address=confirmation.delivery_address,
        delivery_fee=effective_fee,
        total_amount=effective_total,
    )
    if cart.version != confirmation.cart_version or current_hash != confirmation.cart_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_error_detail(
                "CART_MODIFIED",
                "Your cart was modified after previewing. Please call preview_order again for a fresh confirmation.",
            ),
        )

    if confirmation.requires_high_value_confirm and not confirm_high_value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_error_detail(
                "HIGH_VALUE_CONFIRMATION_REQUIRED",
                (
                    f"Order total ₹{confirmation.total_amount} exceeds ₹2,000. "
                    "Please confirm again explicitly with confirm_high_value=true."
                ),
            ),
        )

    # Atomic single-use claim: protects against concurrent duplicate order placement
    claim = db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == confirmation_id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
        )
        .values(used_at=now, high_value_confirmed=confirm_high_value)
    )
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_error_detail("CONFIRMATION_ALREADY_USED", "This confirmation ID has already been used."),
        )

    coords = resolve_destination_coordinates(
        user=user,
        restaurant=restaurant,
        delivery_pin_code=confirmation.delivery_pin_code,
        delivery_address_id=confirmation.delivery_address_id,
        db=db,
    )
    if coords is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_error_detail(
                "UNRESOLVED_DELIVERY_DESTINATION",
                "Unable to resolve coordinates for the selected delivery destination.",
            ),
        )
    u_lat, u_lng = coords

    order_id = f"ORD-{secrets.token_hex(4).upper()}"
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation_id,
        status="PLACED",
        delivery_address=confirmation.delivery_address,
        delivery_pin_code=confirmation.delivery_pin_code,
        delivery_address_id=confirmation.delivery_address_id,
        delivery_lat=u_lat,
        delivery_lng=u_lng,
        subtotal=confirmation.subtotal,
        delivery_fee=confirmation.delivery_fee,
        total_amount=confirmation.total_amount,
        eta_minutes=confirmation.eta_minutes,
        placed_at=now,
    )
    db.add(order)
    db.flush()

    for item in cart.items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item.dish_id,
                dish_name_snapshot=item.dish.name,
                unit_price_snapshot=item.dish.price,
                quantity=item.quantity,
                veg_type_snapshot=item.dish.veg_type,
                allergens_snapshot=item.dish.allergens,
                notes=item.notes,
            )
        )

    # Clear cart atomically (both ORM collection and DB rows)
    cart.items.clear()
    cart.restaurant_id = None
    cart.version += 1

    db.commit()
    db.expire_all()
    return get_order_for_user(db, user, order.id)


def list_orders(db: Session, user: User) -> list[OrderResponse]:
    orders = list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.restaurant), selectinload(Order.items))
            .where(Order.user_id == user.id)
            .order_by(Order.placed_at.desc())
        ).all()
    )
    changed = False
    now = datetime.now(timezone.utc)
    responses: list[OrderResponse] = []
    for order in orders:
        new_status, _ = compute_lifecycle(order, now=now)
        if order.status != new_status:
            order.status = new_status
            changed = True
        responses.append(_to_order_response(order, now=now))
    if changed:
        db.commit()
    return responses


def get_order_for_user(db: Session, user: User, order_id: str) -> OrderResponse:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
        .where(Order.id == order_id)
    )
    if order is None or order.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_error_detail("ORDER_NOT_FOUND", f"Order '{order_id}' not found."),
        )

    now = datetime.now(timezone.utc)
    new_status, _ = compute_lifecycle(order, now=now)
    if order.status != new_status:
        order.status = new_status
        db.commit()

    return _to_order_response(order, now=now)


def cancel_order(
    db: Session,
    user: User,
    order_id: str,
    *,
    reason: str | None = None,
) -> OrderResponse:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
        .where(Order.id == order_id)
    )
    if order is None or order.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_error_detail("ORDER_NOT_FOUND", f"Order '{order_id}' not found."),
        )

    now = datetime.now(timezone.utc)
    current_status, _ = compute_lifecycle(order, now=now)
    if current_status == "CANCELLED":
        return _to_order_response(order, now=now)
    if current_status not in CANCELLABLE_STATUSES:
        order.status = current_status
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_error_detail(
                "ORDER_NOT_CANCELLABLE",
                f"Order '{order_id}' is already '{current_status}' and can no longer be cancelled.",
            ),
        )

    order.status = "CANCELLED"
    order.cancelled_at = now
    order.cancel_reason = (reason or "Cancelled by user").strip()[:255]
    db.commit()
    return _to_order_response(order, now=now)


def get_user_order_preferences(db: Session, user: User) -> dict:
    """Summarize a user's past completed/active orders for G2 preference memory."""
    orders = list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.restaurant), selectinload(Order.items))
            .where(Order.user_id == user.id, Order.status != "CANCELLED")
            .order_by(Order.placed_at.desc())
            .limit(20)
        ).all()
    )
    if not orders:
        return {"has_history": False, "total_orders": 0, "favorite_restaurant": None, "usual_dishes": []}

    rest_counts: dict[str, dict] = {}
    dish_counts: dict[str, dict] = {}
    for order in orders:
        rid = order.restaurant_id
        rname = order.restaurant.name if order.restaurant else rid
        if rid not in rest_counts:
            rest_counts[rid] = {"restaurant_id": rid, "restaurant_name": rname, "count": 0}
        rest_counts[rid]["count"] += 1

        for item in order.items:
            did = item.dish_id
            if did not in dish_counts:
                dish_counts[did] = {
                    "dish_id": did,
                    "name": item.dish_name_snapshot,
                    "restaurant_id": rid,
                    "restaurant_name": rname,
                    "total_quantity": 0,
                    "unit_price": item.unit_price_snapshot,
                }
            dish_counts[did]["total_quantity"] += item.quantity

    fav_rest = max(rest_counts.values(), key=lambda x: x["count"])
    usual_dishes = sorted(dish_counts.values(), key=lambda x: -x["total_quantity"])[:5]
    return {
        "has_history": True,
        "total_orders": len(orders),
        "favorite_restaurant": fav_rest,
        "usual_dishes": usual_dishes,
    }
