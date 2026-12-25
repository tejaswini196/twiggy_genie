"""Order preview, placement, history, tracking, SSE stream, and cancellation routes."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.order import (
    CancelOrderRequest,
    OrderPreviewRequest,
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
)
from app.security.dependencies import get_current_user
from app.services import order_service

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_order(
    payload: OrderPreviewRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewResponse:
    req = payload or OrderPreviewRequest()
    return order_service.preview_order(
        db,
        current_user,
        delivery_address=req.delivery_address,
        delivery_pin_code=req.delivery_pin_code,
        delivery_address_id=req.delivery_address_id,
        delivery_lat=req.delivery_lat,
        delivery_lng=req.delivery_lng,
    )


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    return order_service.place_order(
        db,
        current_user,
        confirmation_id=payload.confirmation_id,
        confirm_high_value=payload.confirm_high_value,
    )


@router.get("", response_model=list[OrderResponse])
def list_user_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrderResponse]:
    return order_service.list_orders(db, current_user)


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    return order_service.get_order_for_user(db, current_user, order_id)


@router.get("/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Server-Sent Events endpoint emitting live deterministic order status updates (G3)."""
    initial = order_service.get_order_for_user(db, current_user, order_id)

    async def _event_gen() -> AsyncGenerator[str, None]:
        last_status = None
        current = initial
        for _ in range(120):
            if current.status != last_status:
                last_status = current.status
                yield f"data: {json.dumps(current.model_dump(mode='json'))}\n\n"
            if current.status in ("DELIVERED", "CANCELLED"):
                break
            await asyncio.sleep(2)
            db.expire_all()
            current = order_service.get_order_for_user(db, current_user, order_id)

    return StreamingResponse(_event_gen(), media_type="text/event-stream")


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: str,
    payload: CancelOrderRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    req = payload or CancelOrderRequest()
    return order_service.cancel_order(db, current_user, order_id, reason=req.reason)

