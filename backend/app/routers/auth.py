"""Authentication endpoints."""

from datetime import timezone

from fastapi import APIRouter, Cookie, Depends, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session as DbSession

from app.clock import Clock, get_clock
from app.config import get_settings
from app.db import get_db
from app.deps import SESSION_COOKIE, current_user
from app.models import User
from app.schemas import LoginIn, UserOut
from app.services import auth_service
from app.services.auth_service import LoginStatus

router = APIRouter(prefix="/api/auth", tags=["auth"])


def invalid_credentials_response() -> JSONResponse:
    """The single builder for the generic 401, so both causes are byte-identical."""
    return JSONResponse(status_code=401, content={"detail": "Invalid email or password"})


def _cookie_kwargs() -> dict:
    return {
        "key": SESSION_COOKIE,
        "path": "/",
        "httponly": True,
        "samesite": "lax",
        "secure": get_settings().COOKIE_SECURE,
    }


@router.post("/login", response_model=UserOut)
def login(
    body: LoginIn,
    db: DbSession = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    result = auth_service.login(db, str(body.email), body.password, clock.now())

    if result.status is LoginStatus.INVALID:
        return invalid_credentials_response()

    if result.status is LoginStatus.LOCKED:
        locked_until = result.locked_until.astimezone(timezone.utc).isoformat()
        return JSONResponse(
            status_code=423,
            content={"detail": "Account locked", "locked_until": locked_until},
        )

    response = JSONResponse(content=UserOut.model_validate(result.user).model_dump(mode="json"))
    response.set_cookie(value=result.token, **_cookie_kwargs())
    return response


@router.post("/logout", status_code=204)
def logout(
    token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    db: DbSession = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    auth_service.revoke_session(db, token, clock.now())
    response = Response(status_code=204)
    response.set_cookie(value="", max_age=0, **_cookie_kwargs())
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
