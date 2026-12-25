"""Configuration for Twiggy MCP Server."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import sys

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[1]


class MCPSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    commerce_api_url: str = "http://127.0.0.1:8000"
    mcp_server_host: str = "0.0.0.0"
    mcp_server_port: int = 8001
    mcp_http_timeout_seconds: float = 15.0
    cors_origins: str = "http://localhost:5173"

    @field_validator("commerce_api_url", mode="before")
    @classmethod
    def _normalize_local_url(cls, value: str) -> str:
        if isinstance(value, str) and sys.platform == "win32":
            return (
                value.replace("http://localhost:", "http://127.0.0.1:")
                .replace("https://localhost:", "https://127.0.0.1:")
            )
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_mcp_settings() -> MCPSettings:
    return MCPSettings()

