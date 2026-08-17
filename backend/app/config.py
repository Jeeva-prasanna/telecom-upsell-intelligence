"""Application settings. Every secret comes from the environment (spec 32)."""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    APP_NAME: str = "Telecom Upsell Intelligence Platform"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api"

    # --- security ---
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # --- database ---
    DATABASE_URL: str = ""
    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = ""
    MYSQL_PASSWORD: str = ""
    MYSQL_DATABASE: str = "telecom_upsell"
    REDIS_URL: str = "redis://localhost:6379/0"
    PHONE_LOOKUP_SECRET: str = ""
    SQLITE_PATH: str = "./telecom_upsell.db"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    MAX_UPLOAD_MB: int = 25
    ALLOWED_UPLOAD_EXTENSIONS: str = ".csv,.xlsx"

    SEED_DEFAULT_USERS: bool = True
    DEFAULT_ADMIN_USERNAME: str = "admin"
    DEFAULT_ADMIN_PASSWORD: str = "Admin@123"

    EMAIL_PROVIDER: str = "none"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SENDGRID_API_KEY: str = ""
    RESEND_API_KEY: str = ""
    REPORT_SENDER_EMAIL: str = "reports@example.com"
    REPORT_SCHEDULE_CRON: str = "0 9 * * 1"

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug(cls, value: object) -> bool:
        """Ignore non-boolean workstation DEBUG variables such as DEBUG=WARN."""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"1", "true", "yes", "on"}:
                return True
            if normalized in {"0", "false", "no", "off", ""}:
                return False
        return False

    # ------------------------------------------------------------------ helpers
    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_extensions(self) -> set[str]:
        return {e.strip().lower() for e in self.ALLOWED_UPLOAD_EXTENSIONS.split(",") if e.strip()}

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def model_dir(self) -> Path:
        return PROJECT_ROOT / "ml" / "models"

    @staticmethod
    def _is_placeholder(value: str) -> bool:
        """Treat untouched .env.example values as 'not configured'."""
        return (not value.strip()) or "CHANGE_ME" in value.upper()

    def resolved_database_url(self) -> str:
        """
        MySQL is required for the production runtime. An explicit URL must use
        the PyMySQL dialect so JSON columns map to MySQL's native JSON type.
        """
        if not self._is_placeholder(self.DATABASE_URL):
            url = self.DATABASE_URL.strip()
            if not url.startswith("mysql+pymysql://"):
                raise RuntimeError("DATABASE_URL must use mysql+pymysql.")
            return url
        if not self._is_placeholder(self.MYSQL_USER) and \
                not self._is_placeholder(self.MYSQL_PASSWORD):
            return (f"mysql+pymysql://{quote_plus(self.MYSQL_USER)}:{quote_plus(self.MYSQL_PASSWORD)}"
                    f"@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}"
                    f"?charset=utf8mb4")
        raise RuntimeError("MySQL is required. Configure DATABASE_URL or MYSQL_USER and MYSQL_PASSWORD.")

    def jwt_secret(self) -> str:
        """Fail loudly in production; auto-generate an ephemeral key in dev."""
        if self.JWT_SECRET_KEY and "CHANGE_ME" not in self.JWT_SECRET_KEY:
            return self.JWT_SECRET_KEY
        if self.ENVIRONMENT.lower() in {"production", "prod"}:
            raise RuntimeError(
                "JWT_SECRET_KEY must be set to a strong random value in production."
            )
        if not hasattr(self, "_dev_secret"):
            object.__setattr__(self, "_dev_secret", secrets.token_urlsafe(48))
        return getattr(self, "_dev_secret")

    def phone_lookup_secret(self) -> str:
        """Return a stable key; phone identity must never rotate with JWTs."""
        if self.PHONE_LOOKUP_SECRET and "CHANGE_ME" not in self.PHONE_LOOKUP_SECRET:
            return self.PHONE_LOOKUP_SECRET
        if self.ENVIRONMENT.lower() in {"production", "prod"}:
            raise RuntimeError(
                "PHONE_LOOKUP_SECRET must be set and remain stable in production."
            )
        return "telecom-upsell-development-phone-identity-v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
