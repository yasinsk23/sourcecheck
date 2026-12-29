"""Password hashing, access tokens and API key helpers.

Uses Argon2id for passwords (argon2-cffi default), HS256 JWTs for short-lived
access tokens, and SHA-256 hashes for stored refresh tokens and API keys.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.config import Settings
from app.core.errors import AuthenticationError

_hasher = PasswordHasher()
MIN_PASSWORD_LENGTH = 10


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    settings: Settings,
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    role: str | None,
) -> tuple[str, int]:
    now = datetime.now(UTC)
    expires_in = settings.access_token_minutes * 60
    payload = {
        "sub": str(user_id),
        "org": str(organization_id) if organization_id else None,
        "role": role,
        "type": "access",
        "jti": secrets.token_urlsafe(12),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        "iss": "sourcecheck",
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(settings: Settings, token: str) -> dict:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer="sourcecheck",
            options={"require": ["exp", "iat", "sub", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("The access token has expired.") from exc
    except jwt.PyJWTError as exc:
        raise AuthenticationError("The access token is not valid.") from exc
    if payload.get("type") != "access":
        raise AuthenticationError("The access token type is not valid.")
    return payload


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str]:
    """Return (full_key, prefix). The full key is shown to the user once."""
    prefix = secrets.token_hex(4)
    secret = secrets.token_urlsafe(32)
    return f"sc_{prefix}_{secret}", prefix


def parse_api_key_prefix(full_key: str) -> str | None:
    if not full_key.startswith("sc_"):
        return None
    parts = full_key.split("_", 2)
    if len(parts) != 3 or len(parts[1]) != 8:
        return None
    return parts[1]
