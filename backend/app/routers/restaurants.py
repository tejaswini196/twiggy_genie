"""Restaurant search and detail routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.restaurant import RestaurantSearchResponse, RestaurantSummaryResponse
from app.security.dependencies import get_current_user, get_optional_user
from app.services import recommendation_service, restaurant_service

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("/recommendations")
def recommend_dishes(
    city: str | None = Query(default=None),
    limit: int = Query(default=6, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return personalized, safety-first dish recommendations with explanations (Feature A)."""
    return recommendation_service.get_recommendations(db, current_user, city=city, limit=limit)


@router.get("", response_model=RestaurantSearchResponse)
def list_restaurants(
    city: str | None = Query(default=None),
    pin_code: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    query: str | None = Query(default=None),
    diet: str | None = Query(default=None),
    veg_only: bool = Query(default=False),
    max_price: int | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_eta: int | None = Query(default=None, gt=0),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    open_only: bool = Query(default=True),
    exclude_allergens: str | None = Query(default=None, description="Comma-separated allergens"),
    limit: int = Query(default=20, ge=1, le=50),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> RestaurantSearchResponse:
    allergen_list = (
        [a.strip() for a in exclude_allergens.split(",") if a.strip()]
        if exclude_allergens
        else None
    )
    return restaurant_service.search_restaurants(
        db,
        user=user,
        city=city,
        pin_code=pin_code,
        cuisine=cuisine,
        query=query,
        diet=diet,
        veg_only=veg_only,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
        min_spice=min_spice,
        max_spice=max_spice,
        open_only=open_only,
        exclude_allergens=allergen_list,
        limit=limit,
    )


@router.get("/{restaurant_id}", response_model=RestaurantSummaryResponse)
def get_restaurant(
    restaurant_id: str,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> RestaurantSummaryResponse:
    return restaurant_service.get_restaurant_detail(db, restaurant_id, user=user)

