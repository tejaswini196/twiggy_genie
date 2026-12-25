"""User-isolated cart routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.cart import AddCartItemRequest, CartResponse, UpdateCartItemRequest
from app.security.dependencies import get_current_user
from app.services import cart_service

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
def view_cart(
    pin_code: str | None = Query(default=None, min_length=6, max_length=6),
    delivery_address: str | None = Query(default=None, max_length=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    cart = cart_service.get_or_create_cart(db, current_user)
    return cart_service.build_cart_response(
        cart,
        current_user,
        delivery_address=delivery_address,
        delivery_pin_code=pin_code,
        db=db,
    )


@router.post("/items", response_model=CartResponse)
def add_item(
    payload: AddCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return cart_service.add_item_to_cart(
        db,
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        notes=payload.notes,
        replace_cart=payload.replace_cart,
        idempotency_key=payload.idempotency_key,
        delivery_pin_code=payload.delivery_pin_code,
    )


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return cart_service.update_cart_item(
        db,
        current_user,
        dish_id=dish_id,
        quantity=payload.quantity,
        notes=payload.notes,
    )


@router.delete("/items/{dish_id}", response_model=CartResponse)
def remove_item(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return cart_service.remove_cart_item(db, current_user, dish_id)


@router.delete("", response_model=CartResponse)
def clear_user_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return cart_service.clear_cart(db, current_user)

