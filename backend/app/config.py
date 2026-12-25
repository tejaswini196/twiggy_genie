"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
_DEV_FALLBACK_SECRET = "twiggy-genie-dev-only-insecure-secret-change-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    app_name: str = "Twiggy Genie"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/twiggy_genie"
    dataset_dir: Path = REPO_ROOT / "datasets"

    jwt_secret_key: str = _DEV_FALLBACK_SECRET
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 1440

    confirmation_ttl_minutes: int = 10
    high_value_order_threshold_inr: int = 2000
    delivery_fee_inr: int = 40
    order_status_step_seconds: int = 30
    conversation_retention_days: int = 30

    cors_origins: str = "http://localhost:5173"

    @field_validator("database_url", mode="before")
    @classmethod
    def _resolve_sqlite_url(cls, value: str) -> str:
        if isinstance(value, str) and value.startswith("sqlite:///./"):
            rel_path = value[len("sqlite:///./") :]
            backend_dir = Path(__file__).resolve().parents[1]
            candidate = (backend_dir / rel_path).resolve()
            cwd_candidate = (Path.cwd() / rel_path).resolve()
            if candidate.exists() or not cwd_candidate.exists():
                return f"sqlite:///{candidate.as_posix()}"
        return value

    @field_validator("dataset_dir", mode="before")
    @classmethod
    def _resolve_dataset_dir(cls, value: str | Path) -> Path:
        path = Path(value)
        return path if path.is_absolute() else (REPO_ROOT / path).resolve()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def validate_security_settings(self) -> None:
        if self.app_env.lower() == "production":
            if (
                not self.jwt_secret_key
                or self.jwt_secret_key == _DEV_FALLBACK_SECRET
                or "CHANGE_ME" in self.jwt_secret_key
                or len(self.jwt_secret_key) < 32
            ):
                raise RuntimeError(
                    "JWT_SECRET_KEY must be set to a strong random secret (>=32 chars) in production."
                )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_security_settings()
    return settings

