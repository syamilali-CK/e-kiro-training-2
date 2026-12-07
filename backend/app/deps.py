"""Shared dependencies: session cookie lookup, current user, role checks."""

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session as DbSession

from app.clock import Clock, get_clock
from app.db import get_db
from app.models import User
from app.schemas import Role
from app.services import auth_service

SESSION_COOKIE = "session"


def current_user(
    token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    db: DbSession = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> User:
    user = auth_service.get_user_for_token(db, token, clock.now())
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def require_role(*roles: Role):
    allowed = {r.value for r in roles}

    def _dependency(user: User = Depends(current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status_code=403, detail="Forbidden")
        return user

    return _dependency
