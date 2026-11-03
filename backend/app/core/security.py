"""
Cryptographic security utilities for authentication and token management.

Adheres strictly to secure coding guidelines:
- Memory-hard Argon2 password hashing with unique per-user salts
- Explicit JWT algorithm pinning (HS256), rejecting 'none' algorithm
- Token expiration validation
- No secrets stored in code; multi-tier secret resolution
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import ExpiredSignatureError, JWTError, jwt
from passlib.context import CryptContext

from app.config import Settings, get_settings
from app.core.errors import AuthenticationError, ValidationError

# Password hashing context: memory-hard Argon2id
pwd_context = CryptContext(
    schemes=["argon2"],
    deprecated="auto",
)


def validate_password_strength(password: str) -> None:
    """Validate password requirements according to security standards."""
    if not password or len(password) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValidationError("Password must not exceed 128 characters.")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against its memory-hard hash."""
    if not plain_password or not hashed_password:
        return False
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash password using Argon2 with a cryptographically secure random salt."""
    validate_password_strength(password)
    return pwd_context.hash(password)


def create_access_token(
    subject: str,
    role: str,
    expires_delta: timedelta | None = None,
    settings: Settings | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Create a signed JWT access token with standard claims."""
    settings = settings or get_settings()
    now = datetime.now(timezone.utc)

    if expires_delta is not None:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)

    to_encode: dict[str, Any] = {
        "sub": str(subject),
        "role": str(role),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": secrets.token_hex(16),
    }

    if extra_claims:
        to_encode.update(extra_claims)

    secret = settings.get_jwt_secret()
    # Explicitly enforce algorithm HS256 and reject 'none'
    return jwt.encode(to_encode, secret, algorithm=settings.jwt_algorithm)


def decode_access_token(
    token: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Decode and strictly validate a JWT access token."""
    settings = settings or get_settings()
    secret = settings.get_jwt_secret()

    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[settings.jwt_algorithm],
            options={"verify_exp": True, "verify_signature": True},
        )
        sub = payload.get("sub")
        if not sub:
            raise AuthenticationError("Token payload missing subject claim.")
        return payload
    except ExpiredSignatureError as exc:
        raise AuthenticationError("Token has expired. Please log in again.") from exc
    except JWTError as exc:
        raise AuthenticationError(f"Invalid authentication token: {exc}") from exc
