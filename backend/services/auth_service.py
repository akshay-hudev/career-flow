"""Password hashing (bcrypt) and access tokens (HS256 JWT via PyJWT)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import lru_cache

import bcrypt
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.models import User

ALGORITHM = "HS256"

# bcrypt only uses the first 72 bytes and bcrypt>=5 raises instead of
# truncating, so truncate explicitly (consistently for hash and verify).
_BCRYPT_MAX_BYTES = 72


class InvalidTokenError(Exception):
    pass


def _pw_bytes(password: str) -> bytes:
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(password: str, rounds: int = 12) -> str:
    return bcrypt.hashpw(_pw_bytes(password), bcrypt.gensalt(rounds)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_pw_bytes(password), hashed.encode("utf-8"))
    except ValueError:  # malformed stored hash
        return False


@lru_cache(maxsize=4)
def _dummy_hash(rounds: int) -> str:
    return hash_password("timing-equaliser", rounds)


def authenticate(db: Session, email: str, password: str, rounds: int = 12) -> User | None:
    """Return the user for valid credentials, else None.

    When the e-mail is unknown we still run one bcrypt check so response time
    does not reveal which addresses have accounts.
    """
    user = db.scalars(select(User).where(User.email == email)).first()
    if user is None or not user.hashed_password:
        verify_password(password, _dummy_hash(rounds))
        return None
    return user if verify_password(password, user.hashed_password) else None


def create_access_token(user_id: int, secret: str, ttl_minutes: int) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=ttl_minutes),
        "typ": "access",
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, secret: str) -> int:
    """Return the user id, or raise InvalidTokenError (bad signature, expired, malformed)."""
    try:
        payload = jwt.decode(
            token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "iat", "sub"]}
        )
        if payload.get("typ") != "access":
            raise InvalidTokenError("wrong token type")
        return int(payload["sub"])
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise InvalidTokenError(str(exc)) from exc
