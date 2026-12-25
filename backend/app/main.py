"""Twiggy Genie Commerce API entrypoint."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.routers import agent, auth, cart, evaluation, locations, menu, orders, profile, restaurants


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    logger = logging.getLogger("twiggy.api")

    application = FastAPI(
        title="Twiggy Genie Commerce API",
        version="0.5.0",
        description="Backend Commerce API for Twiggy Genie (India AI Open Round 2).",
    )

    @application.middleware("http")
    async def _request_logging_middleware(request: Request, call_next):
        req_id = uuid.uuid4().hex[:8]
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.info(
            "req_id=%s method=%s path=%s status=%s duration_ms=%s",
            req_id,
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health", tags=["health"])
    def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "service": "twiggy-commerce-api"}

    application.include_router(auth.router)
    application.include_router(profile.router)
    application.include_router(locations.router)
    application.include_router(evaluation.router)
    application.include_router(restaurants.router)
    application.include_router(menu.router)
    application.include_router(cart.router)
    application.include_router(orders.router)
    application.include_router(agent.router)

    return application


app = create_app()

