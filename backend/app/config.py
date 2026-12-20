"""Centralised application configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Prefer project-root .env (job-automation/.env), then cwd .env
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ENV_FILES = (
    str(_PROJECT_ROOT / ".env"),
    ".env",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "CareerOS Autopilot"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    secret_key: str = Field(default="change-me-in-production")
    jwt_secret_key: str = Field(default="change-me-jwt-in-production")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30

    # URLs
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"

    # MongoDB
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "careeros"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # OpenRouter
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_default_model: str = "openai/gpt-4o-mini"
    openrouter_matching_model: str = "openai/gpt-4o-mini"
    openrouter_writing_model: str = "openai/gpt-4o"
    openrouter_extraction_model: str = "openai/gpt-4o-mini"
    openrouter_daily_spend_limit_usd: float = 5.0
    openrouter_per_user_daily_limit_usd: float = 2.0

    # Cloudflare R2
    cloudflare_r2_account_id: str = ""
    cloudflare_r2_access_key_id: str = ""
    cloudflare_r2_secret_access_key: str = ""
    cloudflare_r2_bucket: str = "careeros-documents"
    cloudflare_r2_endpoint: str = ""
    cloudflare_r2_public_url: str = ""

    # Credential encryption
    credential_encryption_key: str = ""

    # Google OAuth (Gmail)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/integrations/email/callback"

    # Telegram notifications
    telegram_bot_token: str = ""
    telegram_bot_username: str = ""

    # Adzuna Job Search API
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "gb"
    adzuna_results_per_page: int = 50
    adzuna_max_pages: int = 3

    # Autopilot intervals (seconds)
    job_discovery_interval: int = 3600
    email_monitoring_interval: int = 1800
    daily_summary_hour: int = 8

    # Rate limiting
    rate_limit_requests: int = 100
    rate_limit_window_seconds: int = 60

    # File uploads
    max_upload_size_mb: int = 10
    allowed_cv_extensions: str = ".pdf,.docx"

    @property
    def r2_endpoint_url(self) -> str:
        if self.cloudflare_r2_endpoint:
            return self.cloudflare_r2_endpoint
        if self.cloudflare_r2_account_id:
            return f"https://{self.cloudflare_r2_account_id}.r2.cloudflarestorage.com"
        return ""

    @property
    def allowed_extensions(self) -> set[str]:
        return {ext.strip().lower() for ext in self.allowed_cv_extensions.split(",")}


@lru_cache
def get_settings() -> Settings:
    return Settings()
