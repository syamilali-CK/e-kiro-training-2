"""Password hashing and session token helpers."""

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

_hasher = PasswordHasher()  # argon2id defaults

# Precomputed so unknown-email logins spend the same time as real verifications.
DUMMY_HASH = _hasher.hash("dummy-password-for-timing-equalisation")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def verify_dummy(password: str) -> None:
    """Burn the same time as a real verification; the result is always discarded."""
    verify_password(DUMMY_HASH, password)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str, secret: str | None = None) -> str:
    """HMAC-SHA256 of the token keyed with SESSION_SECRET, as hex."""
    key = (secret if secret is not None else get_settings().SESSION_SECRET).encode()
    return hmac.new(key, token.encode(), hashlib.sha256).hexdigest()
