"""Location, PIN code lookup, and saved delivery address routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.security.dependencies import get_current_user
from app.models.user import User
from app.schemas.location import (
    PinLookupResponse,
    ReverseGeocodeRequest,
    ReverseGeocodeResponse,
    UserAddressCreateRequest,
    UserAddressResponse,
    UserAddressUpdateRequest,
)
from app.services.location_service import (
    create_user_address,
    delete_user_address,
    list_user_addresses,
    lookup_pincode,
    reverse_geocode_coords,
    select_user_address,
    to_address_response,
    update_user_address,
)

router = APIRouter(tags=["locations"])


@router.get("/api/locations/pincode/{pin_code}", response_model=PinLookupResponse)
def get_pincode_details(pin_code: str) -> PinLookupResponse:
    return lookup_pincode(pin_code)


@router.post("/api/locations/reverse", response_model=ReverseGeocodeResponse)
def reverse_geocode(payload: ReverseGeocodeRequest) -> ReverseGeocodeResponse:
    return reverse_geocode_coords(payload.lat, payload.lng)


@router.get("/api/profile/addresses", response_model=list[UserAddressResponse])
def get_addresses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[UserAddressResponse]:
    return [to_address_response(a) for a in list_user_addresses(db, current_user)]


@router.post(
    "/api/profile/addresses",
    response_model=UserAddressResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_address(
    payload: UserAddressCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserAddressResponse:
    addr = create_user_address(db, current_user, payload)
    return to_address_response(addr)


@router.put("/api/profile/addresses/{address_id}", response_model=UserAddressResponse)
def edit_address(
    address_id: str,
    payload: UserAddressUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserAddressResponse:
    addr = update_user_address(db, current_user, address_id, payload)
    return to_address_response(addr)


@router.post("/api/profile/addresses/{address_id}/select", response_model=UserAddressResponse)
def activate_address(
    address_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserAddressResponse:
    addr = select_user_address(db, current_user, address_id)
    return to_address_response(addr)


@router.delete("/api/profile/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_address(
    address_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    delete_user_address(db, current_user, address_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
