"""Authentication, password hashing, session helpers, and RBAC guards."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

import bcrypt
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from starlette.requests import Request
from starlette.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.models import User

_serializer = URLSafeTimedSerializer(settings.SECRET_KEY, salt="edumate-auth")

PASSWORD_REGEX = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,}$")


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except Exception:
        return False


def validate_password_strength(password: str) -> tuple[bool, str]:
    """Validate minimum password complexity (8+ chars, at least 1 letter and 1 digit)."""
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not PASSWORD_REGEX.match(password):
        return False, "Password must include at least one letter and one number."
    return True, ""


def create_session_token(user_id: int, role: str, remember_me: bool = False) -> str:
    """Create a signed session token for cookie authentication."""
    payload = {"uid": user_id, "role": role, "rem": remember_me}
    return _serializer.dumps(payload)


def verify_session_token(token: str, max_age_seconds: int = 86400 * 14) -> Optional[dict]:
    """Verify and decode a signed session token."""
    if not token:
        return None
    try:
        data = _serializer.loads(token, max_age=max_age_seconds)
        if not data.get("rem", False):
            # Re-verify shorter window if remember_me was false (12 hours)
            _serializer.loads(token, max_age=43200)
        return data
    except (BadSignature, SignatureExpired):
        return None


def get_current_user(request: Request, db: Session) -> Optional[User]:
    """Retrieve the authenticated User from session cookie or signed session."""
    token = request.cookies.get("edumate_session")
    if not token:
        uid = request.session.get("user_id") if hasattr(request, "session") else None
        if uid:
            user = db.query(User).filter(User.id == uid, User.is_active.is_(True)).first()
            return user
        return None

    data = verify_session_token(token)
    if not data:
        return None
    user = db.query(User).filter(User.id == data["uid"], User.is_active.is_(True)).first()
    return user


def require_auth(request: Request, db: Session, roles: Optional[Iterable[str]] = None) -> tuple[Optional[User], Optional[JSONResponse]]:
    """Enforce authentication and optional role membership."""
    user = get_current_user(request, db)
    if not user:
        return None, JSONResponse({"error": "Authentication required."}, status_code=401)
    if roles is not None and user.role not in set(roles):
        return None, JSONResponse({"error": "Access denied for your role."}, status_code=403)
    return user, None


def create_password_reset_token(email: str) -> str:
    return _serializer.dumps({"reset_email": email})


def verify_password_reset_token(token: str) -> Optional[str]:
    try:
        data = _serializer.loads(token, max_age=3600)
        return data.get("reset_email")
    except (BadSignature, SignatureExpired):
        return None


def compute_deadline(hours: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=hours)
