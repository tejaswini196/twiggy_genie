"""Authenticated HTTP client from Twiggy MCP Server to Twiggy Commerce API."""

from __future__ import annotations

from typing import Any

import httpx

from auth import get_current_bearer_token
from config import get_mcp_settings


class CommerceAPIError(RuntimeError):
    """Raised when the Commerce API rejects a request with a structured error."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(f"[{code}] {message}")
        self.status_code = status_code
        self.code = code
        self.message = message


class CommerceAPIClient:
    """Forwards every MCP tool operation to the Commerce API using the caller's bearer token."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        settings = get_mcp_settings()
        self.base_url = (base_url or settings.commerce_api_url).rstrip("/")
        self.timeout = settings.mcp_http_timeout_seconds
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                transport=self._transport,
                trust_env=False,
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=50),
            )
        return self._client

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        token = get_current_bearer_token()
        headers = {"Authorization": f"Bearer {token}"}
        cleaned_params = {k: v for k, v in (params or {}).items() if v is not None}

        client = self._get_client()
        response = await client.request(
            method,
            path,
            params=cleaned_params or None,
            json=json_body,
            headers=headers,
        )

        if response.status_code >= 400:
            code = f"HTTP_{response.status_code}"
            message = response.text
            try:
                body = response.json()
                detail = body.get("detail")
                if isinstance(detail, dict):
                    code = str(detail.get("code", code))
                    message = str(detail.get("message", message))
                elif isinstance(detail, str):
                    message = detail
            except ValueError:
                pass
            raise CommerceAPIError(response.status_code, code, message)

        return response.json()
