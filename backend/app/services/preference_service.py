"""Persistent user food preference service (separate from temporary conversation messages)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.preference import UserPreference
from app.models.user import User
from app.services.order_service import get_user_order_preferences


class PreferenceUpdateRequest(BaseModel):
    preferred_cuisines: list[str] | None = Field(default=None, max_length=20)
    preferred_spice_level: int | None = Field(default=None, ge=0, le=5)
    preferred_budget_min: int | None = Field(default=None, ge=0, le=100000)
    preferred_budget_max: int | None = Field(default=None, ge=1, le=100000)
    favorite_dishes: list[str] | None = Field(default=None, max_length=20)
    custom_notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _validate_budget_range(self) -> "PreferenceUpdateRequest":
        if (
            self.preferred_budget_min is not None
            and self.preferred_budget_max is not None
            and self.preferred_budget_min > self.preferred_budget_max
        ):
            raise ValueError("preferred_budget_min must be less than or equal to preferred_budget_max.")
        return self


def get_full_preferences(db: Session, user: User) -> dict[str, Any]:
    """Combine explicit persistent user preferences with past order history."""
    order_mem = get_user_order_preferences(db, user)
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))

    explicit = {
        "preferred_cuisines": list(pref.preferred_cuisines) if pref else [],
        "preferred_spice_level": pref.preferred_spice_level if pref else None,
        "preferred_budget_min": pref.preferred_budget_min if pref else None,
        "preferred_budget_max": pref.preferred_budget_max if pref else None,
        "favorite_dishes": list(pref.favorite_dishes) if pref else [],
        "custom_notes": pref.custom_notes if pref else None,
    }
    return {
        **order_mem,
        "explicit_preferences": explicit,
    }


def upsert_preferences(
    db: Session,
    user: User,
    payload: PreferenceUpdateRequest,
) -> dict[str, Any]:
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if pref is None:
        pref = UserPreference(
            user_id=user.id,
            preferred_cuisines=[],
            favorite_dishes=[],
        )
        db.add(pref)

    if payload.preferred_cuisines is not None:
        pref.preferred_cuisines = [c.strip() for c in payload.preferred_cuisines if c and c.strip()]
    if payload.preferred_spice_level is not None:
        pref.preferred_spice_level = payload.preferred_spice_level
    if payload.preferred_budget_min is not None:
        pref.preferred_budget_min = payload.preferred_budget_min
    if payload.preferred_budget_max is not None:
        pref.preferred_budget_max = payload.preferred_budget_max
    if payload.favorite_dishes is not None:
        pref.favorite_dishes = [d.strip() for d in payload.favorite_dishes if d and d.strip()]
    if payload.custom_notes is not None:
        pref.custom_notes = payload.custom_notes.strip() or None

    db.commit()
    return get_full_preferences(db, user)


def delete_preferences(db: Session, user: User) -> dict[str, Any]:
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if pref is not None:
        db.delete(pref)
        db.commit()
    return {"deleted": pref is not None, **get_full_preferences(db, user)}
