"""Application configuration and environment variable management for EduMate."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger("edumate.config")


def _resolve_database_url() -> str:
    raw = (
        os.getenv("EDUMATE_DATABASE_URL", "").strip()
        or os.getenv("DATABASE_URL", "").strip()
        or f"sqlite:///{(BASE_DIR / 'edumate.db').as_posix()}"
    )
    # Render/Heroku/Railway legacy postgres:// scheme fix for SQLAlchemy 2.0
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    return raw


def _resolve_upload_dir() -> Path:
    custom = os.getenv("EDUMATE_UPLOAD_DIR", "").strip() or os.getenv("UPLOAD_DIR", "").strip()
    if custom:
        return Path(custom)
    return BASE_DIR / "uploads"


class Settings:
    """Centralized settings loaded from environment variables with safe defaults."""

    APP_NAME: str = "EduMate"
    APP_TAGLINE: str = "AI-Powered Smart Student Support System"
    APP_SLOGAN: str = "Your Campus. Your Support. One Smart Platform."

    ENV: str = os.getenv("EDUMATE_ENV", "development").strip().lower()
    _DEFAULT_DEV_SECRET = "edumate-dev-secret-key-replace-in-prod-9f3a8c"
    SECRET_KEY: str = os.getenv("EDUMATE_SECRET_KEY", _DEFAULT_DEV_SECRET).strip() or _DEFAULT_DEV_SECRET
    DATABASE_URL: str = _resolve_database_url()
    ADMIN_PROVISION_SECRET: str = os.getenv(
        "EDUMATE_ADMIN_PROVISION_SECRET", "edumate-admin-2026-secure"
    ).strip()

    UPLOAD_DIR: Path = _resolve_upload_dir()
    ALLOWED_EXTENSIONS: set[str] = {
        ".png",
        ".jpg",
        ".jpeg",
        ".pdf",
        ".txt",
        ".doc",
        ".docx",
    }
    MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024  # 5 MB

    # Optional external integrations
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    TRANSLATE_API_KEY: str = os.getenv("TRANSLATE_API_KEY", "").strip()

    # Optional SMTP for production password-reset emails
    SMTP_HOST: str = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587") or 587)
    SMTP_USER: str = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_FROM: str = os.getenv("SMTP_FROM", "").strip() or SMTP_USER

    SERVICENOW_INSTANCE: str = os.getenv("SERVICENOW_INSTANCE", "").strip()
    SERVICENOW_USER: str = os.getenv("SERVICENOW_USER", "").strip()
    SERVICENOW_PASSWORD: str = os.getenv("SERVICENOW_PASSWORD", "").strip()

    @property
    def is_production(self) -> bool:
        return self.ENV == "production"

    @property
    def google_oauth_configured(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID and self.GOOGLE_CLIENT_SECRET)

    @property
    def external_ai_configured(self) -> bool:
        return bool(self.GEMINI_API_KEY or self.OPENAI_API_KEY)

    @property
    def servicenow_configured(self) -> bool:
        return bool(
            self.SERVICENOW_INSTANCE
            and self.SERVICENOW_USER
            and self.SERVICENOW_PASSWORD
        )

    @property
    def smtp_configured(self) -> bool:
        return bool(self.SMTP_HOST and self.SMTP_USER and self.SMTP_PASSWORD)


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

if settings.is_production and settings.SECRET_KEY == settings._DEFAULT_DEV_SECRET:
    logger.warning("SECURITY WARNING: EDUMATE_SECRET_KEY is using the default development key in production!")
