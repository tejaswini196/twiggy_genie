"""Twiggy Genie Commerce API entrypoint."""

from __future__ import annotations

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.routers import agent, auth, cart, evaluation, menu, orders, profile, restaurants


def create_app() -> FastAPI:
    settings = get_settings()

    application = FastAPI(
        title="Twiggy Genie Commerce API",
        version="0.5.0",
        description="Backend Commerce API for Twiggy Genie (India AI Open Round 2).",
    )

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
    application.include_router(evaluation.router)
    application.include_router(restaurants.router)
    application.include_router(menu.router)
    application.include_router(cart.router)
    application.include_router(orders.router)
    application.include_router(agent.router)

    return application


app = create_app()

