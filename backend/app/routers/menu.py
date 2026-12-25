"""Menu and dish detail routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.restaurant import DishResponse, RestaurantMenuResponse
from app.security.dependencies import get_optional_user
from app.services import restaurant_service

router = APIRouter(tags=["menu"])


@router.get("/api/restaurants/{restaurant_id}/menu", response_model=RestaurantMenuResponse)
def get_menu(
    restaurant_id: str,
    max_price: int | None = Query(default=None, gt=0),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    include_restricted: bool = Query(default=False),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> RestaurantMenuResponse:
    return restaurant_service.get_restaurant_menu(
        db,
        restaurant_id,
        user=user,
        max_price=max_price,
        min_spice=min_spice,
        max_spice=max_spice,
        include_restricted=include_restricted,
    )


@router.get("/api/dishes/{dish_id}", response_model=DishResponse)
def get_dish(
    dish_id: str,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> DishResponse:
    return restaurant_service.get_dish_detail(db, dish_id, user=user)

