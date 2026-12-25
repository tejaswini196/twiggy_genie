"""Authentication routes: register, login, and current user."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.cart import Cart
from app.models.revoked_token import RevokedToken
from app.models.user import User
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest
from app.schemas.profile import UserProfileResponse
from app.security.dependencies import get_current_user
from app.security.jwt_handler import create_access_token, decode_access_token
from app.security.password import hash_password, verify_password
from app.services.constants import get_city_coordinates

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email_normalized = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == email_normalized))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    lat = payload.delivery_lat
    lng = payload.delivery_lng
    if lat is None or lng is None:
        default_lat, default_lng = get_city_coordinates(payload.city)
        lat = default_lat if lat is None else lat
        lng = default_lng if lng is None else lng

    user = User(
        email=email_normalized,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        city=payload.city,
        delivery_address=payload.delivery_address.strip(),
        delivery_lat=lat,
        delivery_lng=lng,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.default_budget,
        is_eval_user=False,
    )
    db.add(user)
    db.flush()
    db.add(Cart(user_id=user.id))
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return AuthResponse(access_token=token, user=UserProfileResponse.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email_normalized = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email_normalized))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(user.id)
    return AuthResponse(access_token=token, user=UserProfileResponse.model_validate(user))


@router.get("/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    return UserProfileResponse.model_validate(current_user)


@router.post("/logout")
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    if credentials and credentials.credentials:
        payload = decode_access_token(credentials.credentials)
        jti = payload.get("jti")
        exp = payload.get("exp")
        if isinstance(jti, str) and jti and db.get(RevokedToken, jti) is None:
            expires_at = datetime.fromtimestamp(int(exp), tz=timezone.utc) if exp else datetime.now(timezone.utc)
            db.add(RevokedToken(jti=jti, user_id=current_user.id, expires_at=expires_at))
            db.commit()
    return {"revoked": True}

