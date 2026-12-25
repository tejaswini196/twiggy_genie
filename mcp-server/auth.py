"""Per-request bearer-token authentication middleware and context storage for Twiggy MCP Server."""

from __future__ import annotations

from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

_current_bearer_token: ContextVar[str | None] = ContextVar("twiggy_bearer_token", default=None)


def get_current_bearer_token() -> str:
    """Return the authenticated bearer token for the active MCP tool invocation."""
    token = _current_bearer_token.get()
    if not token:
        raise PermissionError(
            "Authentication required: provide an 'Authorization: Bearer <token>' header."
        )
    return token


def set_current_bearer_token(token: str | None) -> None:
    _current_bearer_token.set(token)


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Enforce Bearer token presence on /mcp requests and isolate it per request via ContextVar."""

    def __init__(self, app, *, protected_prefix: str = "/mcp") -> None:
        super().__init__(app)
        self.protected_prefix = protected_prefix

    async def dispatch(self, request: Request, call_next) -> Response:
        # Allow CORS preflight and health probe without auth
        if request.method == "OPTIONS" or request.url.path == "/health":
            return await call_next(request)

        if request.url.path.startswith(self.protected_prefix):
            auth_header = request.headers.get("authorization", "")
            parts = auth_header.split(None, 1)
            if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
                return JSONResponse(
                    status_code=401,
                    content={"error": "Missing or malformed Authorization Bearer token."},
                    headers={"WWW-Authenticate": "Bearer"},
                )

            token = parts[1].strip()
            ctx_token = _current_bearer_token.set(token)
            try:
                return await call_next(request)
            finally:
                _current_bearer_token.reset(ctx_token)

        return await call_next(request)

