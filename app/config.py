"""Application configuration and environment/Streamlit secrets management for EduMate."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger("edumate.config")


def _get_secret(key: str, default: str = "") -> str:
    """Read configuration from environment variables first, then Streamlit st.secrets if available."""
    env_val = os.getenv(key)
    if env_val is not None and env_val.strip() != "":
        return env_val.strip()
    try:
        import streamlit as st
        if key in st.secrets:
            val = st.secrets[key]
            return str(val).strip()
    except Exception:
        pass
    return default


def _resolve_database_url() -> str:
    raw = (
        _get_secret("EDUMATE_DATABASE_URL")
        or _get_secret("DATABASE_URL")
        or f"sqlite:///{(BASE_DIR / 'edumate.db').as_posix()}"
    )
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    return raw


def _resolve_upload_dir() -> Path:
    custom = _get_secret("EDUMATE_UPLOAD_DIR") or _get_secret("UPLOAD_DIR")
    if custom:
        return Path(custom)
    return BASE_DIR / "uploads"


class Settings:
    """Centralized settings loaded from environment variables and Streamlit secrets."""

    APP_NAME: str = "EduMate"
    APP_TAGLINE: str = "AI-Powered Smart Student Support System"
    APP_SLOGAN: str = "Your Campus. Your Support. One Smart Platform."

    _DEFAULT_DEV_SECRET = "edumate-dev-secret-key-replace-in-prod-9f3a8c"

    @property
    def ENV(self) -> str:
        return _get_secret("EDUMATE_ENV", "development").lower()

    @property
    def SECRET_KEY(self) -> str:
        return _get_secret("EDUMATE_SECRET_KEY", self._DEFAULT_DEV_SECRET) or self._DEFAULT_DEV_SECRET

    @property
    def DATABASE_URL(self) -> str:
        return _resolve_database_url()

    @property
    def ADMIN_PROVISION_SECRET(self) -> str:
        return _get_secret("EDUMATE_ADMIN_PROVISION_SECRET", "edumate-admin-2026-secure")

    @property
    def UPLOAD_DIR(self) -> Path:
        p = _resolve_upload_dir()
        p.mkdir(parents=True, exist_ok=True)
        return p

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

    @property
    def GEMINI_API_KEY(self) -> str:
        return _get_secret("GEMINI_API_KEY")

    @property
    def OPENAI_API_KEY(self) -> str:
        return _get_secret("OPENAI_API_KEY")

    @property
    def GOOGLE_CLIENT_ID(self) -> str:
        return _get_secret("GOOGLE_CLIENT_ID")

    @property
    def GOOGLE_CLIENT_SECRET(self) -> str:
        return _get_secret("GOOGLE_CLIENT_SECRET")

    @property
    def TRANSLATE_API_KEY(self) -> str:
        return _get_secret("TRANSLATE_API_KEY")

    @property
    def SMTP_HOST(self) -> str:
        return _get_secret("SMTP_HOST")

    @property
    def SMTP_PORT(self) -> int:
        try:
            return int(_get_secret("SMTP_PORT", "587") or 587)
        except ValueError:
            return 587

    @property
    def SMTP_USER(self) -> str:
        return _get_secret("SMTP_USER")

    @property
    def SMTP_PASSWORD(self) -> str:
        return _get_secret("SMTP_PASSWORD")

    @property
    def SMTP_FROM(self) -> str:
        return _get_secret("SMTP_FROM") or self.SMTP_USER

    @property
    def SERVICENOW_INSTANCE(self) -> str:
        return _get_secret("SERVICENOW_INSTANCE")

    @property
    def SERVICENOW_USER(self) -> str:
        return _get_secret("SERVICENOW_USER")

    @property
    def SERVICENOW_PASSWORD(self) -> str:
        return _get_secret("SERVICENOW_PASSWORD")

    @property
    def is_production(self) -> bool:
        return self.ENV == "production"

    @property
    def demo_access_enabled(self) -> bool:
        """Expose demo credentials locally by default, and in production ONLY when explicitly enabled."""
        flag = _get_secret("EDUMATE_ENABLE_DEMO_ACCOUNTS").lower()
        if self.is_production:
            return flag in ("1", "true", "yes", "on")
        return flag not in ("0", "false", "no", "off")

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
