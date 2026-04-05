"""
Pydantic-based configuration with environment validation.
App refuses to start if required environment variables are missing or invalid.
"""
from functools import lru_cache
from typing import Optional

from pydantic import Field, PostgresDsn, validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with strict validation."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
    
    # Application
    flask_env: str = Field(default="development", pattern="^(development|production|testing)$")
    debug: bool = Field(default=False)
    secret_key: str = Field(min_length=32)
    
    # Database - Validates postgres:// format
    database_url: PostgresDsn
    database_pool_size: int = Field(default=10, ge=1, le=100)
    database_max_overflow: int = Field(default=20, ge=0, le=100)
    
    # JWT
    jwt_secret: str = Field(min_length=32)
    jwt_access_token_expires: int = Field(default=3600, ge=300)  # 1 hour default
    jwt_refresh_token_expires: int = Field(default=604800, ge=3600)  # 7 days default
    jwt_token_location: list[str] = Field(default=["headers", "cookies"])
    jwt_cookie_secure: bool = Field(default=False)  # True in production with HTTPS
    jwt_cookie_samesite: str = Field(default="Lax")
    
    # Ollama AI
    ollama_host: str = Field(default="http://ollama:11434")
    ollama_model: str = Field(default="llama3.2")
    ollama_timeout: int = Field(default=30, ge=5, le=120)
    ollama_max_retries: int = Field(default=3, ge=1, le=10)
    
    # Rate Limiting
    rate_limit_enabled: bool = Field(default=True)
    rate_limit_storage_url: str = Field(default="memory://")
    rate_limit_default: str = Field(default="100 per minute")
    rate_limit_chat: str = Field(default="10 per minute")
    
    # CORS
    cors_origins: list[str] = Field(default=["http://localhost:5173", "http://localhost:3000"])
    cors_supports_credentials: bool = Field(default=True)
    
    # Logging
    log_level: str = Field(default="INFO", pattern="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    log_format: str = Field(default="json")  # json or console
    
    # Health Check
    health_check_timeout: int = Field(default=5, ge=1, le=30)
    
    @validator("database_url", pre=True)
    def validate_database_url(cls, v: Optional[str]) -> str:
        """Ensure database URL is properly formatted."""
        if not v:
            raise ValueError("DATABASE_URL is required")
        return str(v)
    
    @property
    def sqlalchemy_database_uri(self) -> str:
        """Convert PostgresDsn to SQLAlchemy-compatible URI."""
        return str(self.database_url)
    
    @property
    def is_development(self) -> bool:
        return self.flask_env == "development"
    
    @property
    def is_production(self) -> bool:
        return self.flask_env == "production"
    
    @property
    def is_testing(self) -> bool:
        return self.flask_env == "testing"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance.
    
    This function raises ValidationError if environment variables are invalid,
    causing the application to fail fast on startup.
    """
    return Settings()


# Singleton instance for import
settings = get_settings()
