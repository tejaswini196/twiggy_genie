"""FastAPI routes exposing the Genie AI Web Agent (which calls ONLY the Twiggy MCP Server)."""

from __future__ import annotations

import json
import sys
import uuid
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.profile import UserProfileResponse
from app.security.dependencies import get_current_user
from app.services.location_service import list_user_addresses
from app.services.preference_service import get_full_preferences

REPO_ROOT = Path(__file__).resolve().parents[3]
AGENT_DIR = REPO_ROOT / "genie-agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from agent import GenieAgent  # noqa: E402

router = APIRouter(prefix="/api/agent", tags=["agent"])
_bearer_scheme = HTTPBearer(auto_error=False)
_agent_singleton: GenieAgent | None = None


def get_genie_agent() -> GenieAgent:
    global _agent_singleton
    if _agent_singleton is None:
        _agent_singleton = GenieAgent()
    return _agent_singleton


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=64)
    stream: bool = True
    preferred_language: str | None = Field(default=None, max_length=64)


@router.post("/chat")
async def chat_with_genie(
    payload: AgentChatRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    agent: GenieAgent = Depends(get_genie_agent),
) -> Any:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token.")

    session_id = payload.session_id or f"sess_{uuid.uuid4().hex[:12]}"
    profile_dict = UserProfileResponse.model_validate(current_user).model_dump(mode="json")
    profile_dict["saved_addresses"] = [
        {
            "id": a.id,
            "address_type": a.address_type,
            "pin_code": a.pin_code,
            "city": a.city,
            "area_locality": a.area_locality,
            "formatted_address": a.formatted_address,
            "is_default": a.is_default,
        }
        for a in list_user_addresses(db, current_user)
    ]
    order_memory = get_full_preferences(db, current_user)

    if not payload.stream:
        return await agent.run_turn(
            user_id=current_user.id,
            session_id=session_id,
            user_message=payload.message,
            bearer_token=credentials.credentials,
            user_profile=profile_dict,
            order_memory=order_memory,
            preferred_language=payload.preferred_language,
        )

    async def _sse_stream() -> AsyncGenerator[str, None]:
        async for event in agent.stream_turn(
            user_id=current_user.id,
            session_id=session_id,
            user_message=payload.message,
            bearer_token=credentials.credentials,
            user_profile=profile_dict,
            order_memory=order_memory,
            preferred_language=payload.preferred_language,
        ):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(_sse_stream(), media_type="text/event-stream")


@router.get("/sessions/{session_id}")
def get_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    agent: GenieAgent = Depends(get_genie_agent),
) -> dict[str, Any]:
    session = agent.conversation_store.get(current_user.id, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation session not found.")
    return session.to_public_dict()


@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    agent: GenieAgent = Depends(get_genie_agent),
) -> dict[str, Any]:
    deleted = agent.conversation_store.delete(current_user.id, session_id)
    return {"deleted": deleted, "session_id": session_id}

