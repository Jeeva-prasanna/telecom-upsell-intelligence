"""Privacy-preserving phone identity helpers for customer upserts."""

from __future__ import annotations

import hashlib
import hmac
import re

from app.config import settings


def normalize_phone(value: object) -> str:
    """Return digits only and reject values that cannot be a local phone number."""
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) < 7:
        raise ValueError("Phone Number is required and must contain at least 7 digits.")
    return digits


def phone_lookup_hash(value: object) -> str:
    """Stable HMAC lookup key; the full phone number is never stored."""
    phone = normalize_phone(value)
    # Never derive this from the JWT key: rotating login credentials must not
    # change customer identity and create duplicate database rows.
    key = settings.phone_lookup_secret().encode("utf-8")
    return hmac.new(key, phone.encode("utf-8"), hashlib.sha256).hexdigest()


def mask_phone(value: object) -> str:
    digits = normalize_phone(value)
    return f"XXX-{digits[-4:]}"
