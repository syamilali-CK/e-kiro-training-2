"""Login, lockout and session handling. Framework-free: the router maps results to HTTP."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.models import Session, User
from app.security import hash_token, new_token, verify_dummy, verify_password

logger = logging.getLogger(__name__)

MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION = timedelta(minutes=15)
TOUCH_INTERVAL = timedelta(seconds=60)


class LoginStatus(str, Enum):
    OK = "ok"
    INVALID = "invalid"  # generic 401: unknown email or wrong password
    LOCKED = "locked"  # 423


@dataclass(frozen=True)
class LoginResult:
    status: LoginStatus
    user: User | None = None
    token: str | None = None  # raw token, only on OK; goes into the cookie
    locked_until: datetime | None = None


def normalise_email(email: str) -> str:
    return email.strip().lower()


def login(db: DbSession, email: str, password: str, now: datetime) -> LoginResult:
    """Authenticate in one transaction. Always commits (or rolls back) before returning."""
    normalised = normalise_email(email)
    user = db.execute(
        select(User).where(func.lower(User.email) == normalised).with_for_update()
    ).scalar_one_or_none()

    if user is None:
        verify_dummy(password)
        db.rollback()
        return LoginResult(LoginStatus.INVALID)

    if user.locked_until is not None and user.locked_until > now:
        locked_until = user.locked_until
        db.rollback()
        logger.info("event=account_locked user_id=%s", user.id)
        return LoginResult(LoginStatus.LOCKED, locked_until=locked_until)

    if user.locked_until is not None:  # lock has ended
        user.locked_until = None
        user.failed_attempts = 0

    if not verify_password(user.password_hash, password):
        user.failed_attempts += 1
        if user.failed_attempts >= MAX_FAILED_ATTEMPTS:
            user.locked_until = now + LOCK_DURATION
        db.commit()  # persist counter before returning the generic 401
        logger.info("event=login_failed user_id=%s", user.id)
        return LoginResult(LoginStatus.INVALID)

    user.failed_attempts = 0
    token = new_token()
    db.add(
        Session(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=now,
            last_seen_at=now,
        )
    )
    db.commit()
    logger.info("event=login_ok user_id=%s", user.id)
    return LoginResult(LoginStatus.OK, user=user, token=token)


def get_user_for_token(db: DbSession, token: str | None, now: datetime) -> User | None:
    """Return the user for a valid session, else None.

    Valid: not revoked and last_seen_at >= now - SESSION_IDLE_MINUTES.
    last_seen_at is updated only when it is more than 60 seconds old.
    """
    if not token:
        return None
    idle = timedelta(minutes=get_settings().SESSION_IDLE_MINUTES)
    row = db.execute(
        select(Session, User)
        .join(User, User.id == Session.user_id)
        .where(Session.token_hash == hash_token(token), Session.revoked_at.is_(None))
    ).first()
    if row is None:
        return None
    session, user = row
    if session.last_seen_at < now - idle:
        return None
    if now - session.last_seen_at > TOUCH_INTERVAL:
        db.execute(
            update(Session)
            .where(Session.id == session.id, Session.revoked_at.is_(None))
            .values(last_seen_at=now)
        )
        db.commit()
    return user


def revoke_session(db: DbSession, token: str | None, now: datetime) -> None:
    """Revoke the session for a token. Idempotent; unknown tokens are ignored."""
    if not token:
        return
    db.execute(
        update(Session)
        .where(Session.token_hash == hash_token(token), Session.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()
