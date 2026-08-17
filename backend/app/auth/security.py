"""Password hashing and JWT issuing/verification (spec section 32)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from jose import JWTError, jwt

from app.config import settings


# --------------------------------------------------------------------------
# Passwords - bcrypt directly (passlib's bcrypt backend is unstable across
# bcrypt 4.x releases, and bcrypt's own API is small enough to use as-is).
# --------------------------------------------------------------------------
def hash_password(plain: str) -> str:
    # bcrypt silently truncates beyond 72 bytes; truncate explicitly so the
    # behaviour is visible rather than surprising.
    return bcrypt.hashpw(plain.encode("utf-8")[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8")[:72], hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------
def create_access_token(subject: str, role: str, user_id: int,
                        expires_minutes: int | None = None) -> tuple[str, int]:
    """Returns (token, expires_in_seconds)."""
    minutes = expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    expire = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    payload: dict[str, Any] = {
        "sub": subject,
        "uid": user_id,
        "role": role,             # authoritative role, signed by the server
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access",
    }
    token = jwt.encode(payload, settings.jwt_secret(), algorithm=settings.JWT_ALGORITHM)
    return token, minutes * 60


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.jwt_secret(),
                             algorithms=[settings.JWT_ALGORITHM])
        return payload if payload.get("type") == "access" else None
    except JWTError:
        return None
