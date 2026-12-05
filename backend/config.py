"""Application settings, validated once at startup.

Defaults are production-safe: APP_ENV defaults to "production", where a
missing or weak SECRET_KEY, a wildcard CORS origin or a job provider without
credentials stops the process before it serves traffic. Local development
opts in to relaxed behaviour with APP_ENV=development.
"""

from __future__ import annotations

import json
import logging
import secrets
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from backend.proxy import DEFAULT_TRUSTED_PROXIES, ClientEntry, validate_proxy_entries

logger = logging.getLogger(__name__)

Environment = Literal["development", "test", "production"]

# Values that have appeared in example files; never acceptable in production.
_KNOWN_PLACEHOLDER_SECRETS = {
    "change-this-in-production",
    "change-this-to-a-random-string-in-production",
    "secret",
}
_MIN_SECRET_LENGTH = 32
_DEV_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


def normalize_database_url(url: str) -> str:
    """Select the installed psycopg v3 driver for provider-style Postgres URLs.

    Neon and Render inject ``postgres://`` or ``postgresql://`` URLs, which
    SQLAlchemy would map to psycopg2 (not installed).
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_ENV: Environment = "production"

    # Database
    DATABASE_URL: str
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=50)
    DB_MAX_OVERFLOW: int = Field(default=5, ge=0, le=50)

    # Auth
    SECRET_KEY: SecretStr | None = None
    ACCESS_TOKEN_TTL_MINUTES: int = Field(default=60 * 24, ge=5, le=60 * 24 * 30)
    BCRYPT_ROUNDS: int = Field(default=12, ge=4, le=16)

    # HTTP
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(default_factory=list)
    MAX_UPLOAD_BYTES: int = Field(default=5 * 1024 * 1024, ge=1024)
    RATE_LIMIT_ENABLED: bool = True
    # Peers whose X-Forwarded-For is honoured (IPs or CIDRs), and which entry
    # names the client: "first" on Render, whose edge writes the client address
    # first; "nearest-untrusted" behind proxies that append. See backend/proxy.py.
    TRUSTED_PROXIES: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_TRUSTED_PROXIES)
    )
    FORWARDED_CLIENT_ENTRY: ClientEntry = "nearest-untrusted"
    # Log the raw forwarding headers of every request, to check what the
    # platform's proxy sends. Leave off in normal operation.
    LOG_FORWARDING_HEADERS: bool = False

    # Cache: Redis when REDIS_URL is set, otherwise an in-process TTL cache.
    REDIS_URL: str | None = None
    CACHE_TTL_SECONDS: int = Field(default=3600, ge=1)

    # LLM (Gemini). Without a key, guidance endpoints answer in degraded mode.
    GEMINI_API_KEY: SecretStr | None = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    LLM_TIMEOUT_SECONDS: float = Field(default=15.0, gt=0, le=120)
    LLM_MAX_ATTEMPTS: int = Field(default=2, ge=1, le=5)

    # Jobs: "adzuna" (real listings) or "demo" (built-in sample listings,
    # always labelled source="demo" in API responses).
    JOB_PROVIDER: Literal["adzuna", "demo"] = "adzuna"
    ADZUNA_APP_ID: str | None = None
    ADZUNA_APP_KEY: SecretStr | None = None
    ADZUNA_COUNTRY: str = Field(default="in", pattern=r"^[a-z]{2}$")
    JOB_SEARCH_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0, le=60)

    # Logging
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    LOG_JSON: bool = True

    @field_validator("CORS_ORIGINS", "TRUSTED_PROXIES", mode="before")
    @classmethod
    def _parse_list(cls, value: object) -> object:
        """Accept a JSON list or a comma-separated string."""
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                return json.loads(raw)
            return [part.strip() for part in raw.split(",") if part.strip()]
        return value

    @field_validator("CORS_ORIGINS")
    @classmethod
    def _strip_trailing_slash(cls, origins: list[str]) -> list[str]:
        return [origin.rstrip("/") for origin in origins]

    @field_validator("TRUSTED_PROXIES")
    @classmethod
    def _check_proxies(cls, entries: list[str]) -> list[str]:
        return validate_proxy_entries(entries)

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalize_db_url(cls, url: str) -> str:
        return normalize_database_url(url.strip())

    @field_validator("REDIS_URL", "ADZUNA_APP_ID", mode="before")
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("GEMINI_API_KEY", "ADZUNA_APP_KEY", "SECRET_KEY", mode="before")
    @classmethod
    def _empty_secret_to_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def _check_environment(self) -> Settings:
        if self.APP_ENV == "production":
            self._check_production()
        else:
            if self.SECRET_KEY is None:
                # Random per process: tokens stop working on restart, which is
                # acceptable locally and avoids a shared, guessable default.
                self.SECRET_KEY = SecretStr(secrets.token_urlsafe(48))
            if not self.CORS_ORIGINS:
                self.CORS_ORIGINS = list(_DEV_CORS_ORIGINS)
        return self

    def _check_production(self) -> None:
        problems: list[str] = []
        secret = self.SECRET_KEY.get_secret_value() if self.SECRET_KEY else ""
        if len(secret) < _MIN_SECRET_LENGTH or secret in _KNOWN_PLACEHOLDER_SECRETS:
            problems.append(
                f"SECRET_KEY must be set to a random value of at least {_MIN_SECRET_LENGTH} "
                "characters (e.g. `python -c 'import secrets; print(secrets.token_urlsafe(48))'`)."
            )
        if not self.CORS_ORIGINS or "*" in self.CORS_ORIGINS:
            problems.append(
                "CORS_ORIGINS must list the exact frontend origin(s), e.g. "
                "https://career-platform-delta.vercel.app; '*' is not allowed."
            )
        if self.JOB_PROVIDER == "adzuna" and not (self.ADZUNA_APP_ID and self.ADZUNA_APP_KEY):
            problems.append(
                "JOB_PROVIDER=adzuna requires ADZUNA_APP_ID and ADZUNA_APP_KEY. "
                "Set JOB_PROVIDER=demo to run with labelled sample listings instead."
            )
        if problems:
            raise ValueError("Invalid production configuration:\n- " + "\n- ".join(problems))

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def secret_key(self) -> str:
        # Always set after validation (generated outside production).
        assert self.SECRET_KEY is not None
        return self.SECRET_KEY.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    """Load settings from the environment (and .env) once per process."""
    return Settings()
