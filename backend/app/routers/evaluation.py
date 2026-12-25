"""Mandatory evaluation-token endpoint: POST /api/eval/token."""

from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.cart import Cart
from app.models.user import User
from app.schemas.auth import EvalTokenRequest, EvalTokenResponse
from app.security.jwt_handler import create_access_token
from app.security.password import hash_password
from app.services.constants import get_city_coordinates

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token", response_model=EvalTokenResponse, status_code=status.HTTP_201_CREATED)
def create_eval_token(
    payload: EvalTokenRequest,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    """Create a fresh isolated user with the supplied profile and return a bearer token."""
    unique_id = uuid.uuid4().hex[:12]
    lat = payload.delivery_lat
    lng = payload.delivery_lng
    if lat is None or lng is None:
        default_lat, default_lng = get_city_coordinates(payload.city)
        lat = default_lat if lat is None else lat
        lng = default_lng if lng is None else lng

    user = User(
        email=f"eval-{unique_id}@twiggy.local",
        password_hash=hash_password(secrets.token_urlsafe(24)),
        full_name=(payload.full_name or f"Eval User {unique_id}").strip(),
        city=payload.city,
        delivery_address=(payload.delivery_address or "").strip(),
        delivery_lat=lat,
        delivery_lng=lng,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    db.flush()
    db.add(Cart(user_id=user.id))
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, extra_claims={"is_eval": True})
    return EvalTokenResponse(token=token)

