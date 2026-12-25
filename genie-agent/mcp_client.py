"""MCP Streamable HTTP client used exclusively by Genie Agent to access Twiggy tools."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
import time
from dataclasses import dataclass
from typing import Any

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

# Only read-only operations are safe to retry automatically on transient failures
_SAFE_RETRY_TOOLS: frozenset[str] = frozenset(
    {"search_restaurants", "get_menu", "view_cart", "track_order"}
)


@dataclass
class MCPToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class MCPToolExecution:
    name: str
    arguments: dict[str, Any]
    is_error: bool
    data: Any
    raw_text: str


def _normalize_local_url(url: str) -> str:
    """Avoid Windows IPv6 ::1 localhost fallback stalls when servers bind IPv4."""
    if sys.platform == "win32":
        return (
            url.replace("http://localhost:", "http://127.0.0.1:")
            .replace("https://localhost:", "https://127.0.0.1:")
        )
    return url


class TwiggyMCPClient:
    """Connects to the remote Twiggy MCP Server (/mcp) using the caller's bearer token."""

    def __init__(
        self,
        server_url: str | None = None,
        *,
        timeout_seconds: float = 20.0,
        max_read_retries: int = 2,
        tools_cache_ttl_seconds: float = 300.0,
    ) -> None:
        raw_url = (server_url or os.environ.get("MCP_SERVER_URL", "http://127.0.0.1:8001/mcp")).strip()
        self.server_url = _normalize_local_url(raw_url)
        self.timeout_seconds = timeout_seconds
        self.max_read_retries = max_read_retries
        self.tools_cache_ttl_seconds = tools_cache_ttl_seconds
        self._tools_cache: list[MCPToolSpec] | None = None
        self._tools_cache_expires_at: float = 0.0
        self._client_pool: dict[tuple[int, str], httpx2.AsyncClient] = {}

    def _get_http_client(self, bearer_token: str) -> httpx2.AsyncClient:
        loop_id = id(asyncio.get_running_loop())
        token_hash = hashlib.sha256(bearer_token.encode("utf-8")).hexdigest()
        key = (loop_id, token_hash)
        client = self._client_pool.get(key)
        if client is None or client.is_closed:
            if len(self._client_pool) >= 32:
                # Evict oldest entry to keep pool bounded
                oldest_key = next(iter(self._client_pool))
                self._client_pool.pop(oldest_key, None)
            client = httpx2.AsyncClient(
                headers={"Authorization": f"Bearer {bearer_token}"},
                timeout=self.timeout_seconds,
                trust_env=False,
                limits=httpx2.Limits(max_keepalive_connections=10, max_connections=20),
            )
            self._client_pool[key] = client
        return client

    def invalidate_tools_cache(self) -> None:
        self._tools_cache = None
        self._tools_cache_expires_at = 0.0

    async def list_tools(self, bearer_token: str) -> list[MCPToolSpec]:
        if (
            bearer_token
            and bearer_token.strip()
            and self._tools_cache is not None
            and time.monotonic() < self._tools_cache_expires_at
        ):
            return list(self._tools_cache)

        last_exc: Exception | None = None
        for attempt in range(self.max_read_retries + 1):
            try:
                http_client = self._get_http_client(bearer_token)
                async with streamable_http_client(self.server_url, http_client=http_client) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        listed = await session.list_tools()
                        specs = [
                            MCPToolSpec(
                                name=tool.name,
                                description=tool.description or "",
                                input_schema=tool.input_schema or {"type": "object", "properties": {}},
                            )
                            for tool in listed.tools
                        ]
                        if self.tools_cache_ttl_seconds > 0:
                            self._tools_cache = specs
                            self._tools_cache_expires_at = time.monotonic() + self.tools_cache_ttl_seconds
                        return list(specs)
            except Exception as exc:
                last_exc = exc
                if attempt < self.max_read_retries:
                    await asyncio.sleep(0.15 * (attempt + 1))
        assert last_exc is not None
        raise last_exc

    async def call_tool(
        self,
        bearer_token: str,
        name: str,
        arguments: dict[str, Any],
    ) -> MCPToolExecution:
        attempts = (self.max_read_retries + 1) if name in _SAFE_RETRY_TOOLS else 1
        last_exc: Exception | None = None

        for attempt in range(attempts):
            try:
                http_client = self._get_http_client(bearer_token)
                async with streamable_http_client(self.server_url, http_client=http_client) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        result = await session.call_tool(name, arguments or {})
                        is_error = bool(getattr(result, "is_error", False))
                        raw_text = ""
                        if result.content:
                            first = result.content[0]
                            raw_text = getattr(first, "text", str(first))

                        structured = getattr(result, "structured_content", None)
                        if structured is not None:
                            data: Any = structured
                        else:
                            try:
                                data = json.loads(raw_text) if raw_text else {}
                            except ValueError:
                                data = {"message": raw_text}

                        return MCPToolExecution(
                            name=name,
                            arguments=arguments or {},
                            is_error=is_error,
                            data=data,
                            raw_text=raw_text or json.dumps(data, ensure_ascii=False),
                        )
            except Exception as exc:
                last_exc = exc
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.15 * (attempt + 1))

        assert last_exc is not None
        raise last_exc
