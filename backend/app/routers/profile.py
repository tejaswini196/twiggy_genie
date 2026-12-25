"""User profile routes scoped strictly to the authenticated user."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.profile import ProfileUpdateRequest, UserProfileResponse
from app.security.dependencies import get_current_user
from app.services.constants import get_city_coordinates
from app.services.preference_service import (
    PreferenceUpdateRequest,
    delete_preferences,
    get_full_preferences,
    upsert_preferences,
)

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=UserProfileResponse)
def get_profile(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    return UserProfileResponse.model_validate(current_user)


@router.get("/preferences")
def get_order_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return persistent user food preferences + past order history."""
    return get_full_preferences(db, current_user)


@router.put("/preferences")
def update_user_preferences(
    payload: PreferenceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Create or update persistent user food preferences (separate from conversations)."""
    return upsert_preferences(db, current_user, payload)


@router.delete("/preferences")
def clear_user_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Delete stored explicit user food preferences."""
    return delete_preferences(db, current_user)


@router.put("", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    city_changed = payload.city is not None and payload.city != current_user.city

    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.city is not None:
        current_user.city = payload.city
    if payload.delivery_address is not None:
        current_user.delivery_address = payload.delivery_address.strip()
    if payload.diet is not None:
        current_user.diet = payload.diet
    if payload.allergens is not None:
        current_user.allergens = payload.allergens
    if payload.default_budget is not None:
        current_user.default_budget = payload.default_budget

    if payload.delivery_lat is not None:
        current_user.delivery_lat = payload.delivery_lat
    elif city_changed:
        lat, _ = get_city_coordinates(current_user.city)
        current_user.delivery_lat = lat

    if payload.delivery_lng is not None:
        current_user.delivery_lng = payload.delivery_lng
    elif city_changed:
        _, lng = get_city_coordinates(current_user.city)
        current_user.delivery_lng = lng

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return UserProfileResponse.model_validate(current_user)

