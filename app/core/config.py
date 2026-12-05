"""Application settings, loaded from environment variables (and ``.env`` in development)."""

import ipaddress
import secrets
from enum import StrEnum
from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MIN_SECRET_LENGTH = 32
_VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """All runtime configuration. Secrets are never hardcoded; they come from the environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=False,
    )

    # --- application ---
    app_name: str = "NutriBot API"
    app_version: str = "0.1.0"
    app_env: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"

    # --- infrastructure ---
    database_url: str
    redis_url: str
    db_pool_size: int = Field(default=10, gt=0)
    db_max_overflow: int = Field(default=20, ge=0)

    # --- auth ---
    jwt_secret_key: SecretStr = SecretStr("")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=15, gt=0)
    jwt_refresh_token_expire_days: int = Field(default=30, gt=0)

    email_verification_expire_hours: int = Field(default=24, gt=0)
    password_reset_expire_minutes: int = Field(default=60, gt=0)
    # Argon2id cost (defaults follow the OWASP minimum: 19 MiB, t=2, p=1).
    argon2_memory_kib: int = Field(default=19456, ge=8)
    argon2_time_cost: int = Field(default=2, ge=1)
    argon2_parallelism: int = Field(default=1, ge=1)

    # --- rate limiting (Redis fixed window, per client IP) ---
    rate_limit_enabled: bool = True
    # Requests per client IP per minute across the whole API (a coarse flood guard; the
    # auth endpoints have their own, much tighter limits).
    api_rate_limit_per_minute: int = Field(default=120, gt=0)
    # Failed password logins per account before it is temporarily locked out.
    login_max_failures: int = Field(default=5, gt=0)
    login_failure_window_seconds: int = Field(default=900, gt=0)

    # --- email ---
    # "inline": send from the request process (simple dev setup).
    # "celery": enqueue for the worker (default; use in docker-compose/production).
    email_dispatch_mode: Literal["inline", "celery"] = "celery"
    # "console" prints messages (links included) to stdout: development/testing only.
    email_backend: Literal["console", "smtp"] = "console"
    email_from: str = "NutriBot <no-reply@nutribot.local>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_use_starttls: bool = True
    # Base URL of the web app; used to build the links inside emails.
    frontend_base_url: str = "http://localhost:3000"

    # --- Google OAuth 2.0 / OIDC ---
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    google_redirect_uri: str = ""
    # Google endpoints are settings (not constants) so tests and local fakes can point elsewhere.
    google_authorization_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    google_token_url: str = "https://oauth2.googleapis.com/token"  # noqa: S105
    google_jwks_url: str = "https://www.googleapis.com/oauth2/v3/certs"

    # --- HTTP ---
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Proxies whose X-Forwarded-For header is believed (IPs or CIDRs). Empty = none: the
    # socket peer is the client. Never trust forwarded headers from anyone else.
    trusted_proxies: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Accepted Host headers. Empty is allowed locally; required (and explicit) in production.
    allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    max_request_body_bytes: int = Field(default=1_048_576, gt=0)
    docs_enabled: bool = True

    @field_validator("trusted_proxies", "allowed_hosts", mode="before")
    @classmethod
    def _parse_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("trusted_proxies")
    @classmethod
    def _validate_trusted_proxies(cls, value: list[str]) -> list[str]:
        for entry in value:
            try:
                ipaddress.ip_network(entry, strict=False)
            except ValueError as exc:
                raise ValueError(f"TRUSTED_PROXIES entry {entry!r} is not an IP or CIDR") from exc
            if entry.endswith("/0"):
                raise ValueError("TRUSTED_PROXIES must not trust the whole internet (/0)")
        return value

    @field_validator("allowed_hosts")
    @classmethod
    def _reject_wildcard_host(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("ALLOWED_HOSTS must list explicit hosts; '*' is not allowed")
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard_origin(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("CORS_ORIGINS must list explicit origins; '*' is not allowed")
        return value

    @field_validator("log_level")
    @classmethod
    def _normalise_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in _VALID_LOG_LEVELS:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(_VALID_LOG_LEVELS)}")
        return level

    @model_validator(mode="after")
    def _enforce_secret_policy(self) -> Self:
        secret = self.jwt_secret_key.get_secret_value()
        if self.is_production and not self.allowed_hosts:
            raise ValueError("ALLOWED_HOSTS must be set when APP_ENV=production")
        if not self.is_local:
            if self.email_backend == "console":
                raise ValueError("EMAIL_BACKEND=console is only allowed in development/testing")
            if self.email_backend == "smtp" and not self.smtp_host:
                raise ValueError("SMTP_HOST is required when EMAIL_BACKEND=smtp")
        if self.is_local:
            if not secret:
                # Ephemeral per-process secret: safe default, never a shared hardcoded value.
                self.jwt_secret_key = SecretStr(secrets.token_urlsafe(48))
            return self
        if len(secret) < MIN_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET_KEY must be set to at least {MIN_SECRET_LENGTH} characters "
                f"when APP_ENV={self.app_env.value}"
            )
        return self

    @property
    def is_local(self) -> bool:
        return self.app_env in (Environment.DEVELOPMENT, Environment.TESTING)

    @property
    def is_development(self) -> bool:
        return self.app_env is Environment.DEVELOPMENT

    @property
    def is_production(self) -> bool:
        return self.app_env is Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    return Settings()
