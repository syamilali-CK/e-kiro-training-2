"""Example tests for authentication (login, lockout, logout, CORS, settings)."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app import models
from app.config import MissingSettingsError, get_settings, load_settings
from app.main import app

LOGIN = "/api/auth/login"
PASSWORD = "Correct-Horse-1"


def _login(client, email, password=PASSWORD):
    return client.post(LOGIN, json={"email": email, "password": password})


def _user_row(session_factory, user_id):
    with session_factory() as s:
        return s.get(models.User, user_id)


@pytest.mark.parametrize("role", ["applicant", "officer", "administrator"])
def test_login_success_for_each_role(client, make_user, role):
    user = make_user(role)
    r = _login(client, user.email)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"id", "name", "email", "role"}
    assert body["role"] == role
    assert body["email"] == user.email
    assert body["name"] == user.name
    assert "password" not in r.text and "password_hash" not in r.text


def test_login_email_is_case_and_space_insensitive(client, make_user):
    user = make_user("applicant", email="mixed@example.com")
    assert _login(client, "  MIXED@Example.com ").status_code == 200
    assert user.email == "mixed@example.com"


def test_login_cookie_attributes(client, applicant):
    r = _login(client, applicant.email)
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith("session=")
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie
    assert "secure" not in cookie.replace("samesite", "")  # COOKIE_SECURE defaults to false


def test_unknown_email_and_wrong_password_give_identical_401(client, applicant):
    unknown = _login(client, "nobody@example.com", "whatever-1")
    wrong = _login(client, applicant.email, "wrong-password")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.content == wrong.content
    assert "set-cookie" not in unknown.headers and "set-cookie" not in wrong.headers


@pytest.mark.parametrize("email", ["not-an-email", "a@", "", "plain"])
def test_bad_email_returns_422_naming_email(client, email):
    r = client.post(LOGIN, json={"email": email, "password": "x"})
    assert r.status_code == 422
    assert any(e["field"] == "email" for e in r.json()["errors"])


def test_empty_password_returns_422_naming_password(client, applicant):
    r = client.post(LOGIN, json={"email": applicant.email, "password": ""})
    assert r.status_code == 422
    assert any(e["field"] == "password" for e in r.json()["errors"])


def test_fifth_wrong_password_is_401_and_sets_lock_sixth_is_423(
    client, applicant, session_factory, clock
):
    for _ in range(4):
        assert _login(client, applicant.email, "bad").status_code == 401
    assert _user_row(session_factory, applicant.id).locked_until is None

    assert _login(client, applicant.email, "bad").status_code == 401
    row = _user_row(session_factory, applicant.id)
    assert row.failed_attempts == 5
    assert row.locked_until == clock.now() + timedelta(minutes=15)

    r = _login(client, applicant.email, "bad")
    assert r.status_code == 423
    assert r.json()["locked_until"]
    assert "set-cookie" not in r.headers


def test_correct_password_during_lock_returns_423(client, applicant, clock):
    for _ in range(5):
        _login(client, applicant.email, "bad")
    clock.advance(minutes=14, seconds=59)
    r = _login(client, applicant.email)
    assert r.status_code == 423
    assert "locked_until" in r.json()


def test_login_succeeds_after_lock_expires(client, applicant, clock, session_factory):
    for _ in range(5):
        _login(client, applicant.email, "bad")
    clock.advance(minutes=15, seconds=1)
    assert _login(client, applicant.email).status_code == 200
    row = _user_row(session_factory, applicant.id)
    assert row.failed_attempts == 0 and row.locked_until is None


def test_success_resets_failed_count(client, applicant, session_factory):
    for _ in range(4):
        _login(client, applicant.email, "bad")
    assert _user_row(session_factory, applicant.id).failed_attempts == 4
    assert _login(client, applicant.email).status_code == 200
    assert _user_row(session_factory, applicant.id).failed_attempts == 0
    # four more failures do not lock: the count started over
    for _ in range(4):
        assert _login(client, applicant.email, "bad").status_code == 401
    assert _login(client, applicant.email).status_code == 200


def test_unknown_email_never_changes_counters(client, applicant, session_factory):
    for _ in range(8):
        assert _login(client, "ghost@example.com", "bad").status_code == 401
    with session_factory() as s:
        users = s.execute(select(models.User)).scalars().all()
    assert len(users) == 1
    assert users[0].failed_attempts == 0 and users[0].locked_until is None


def test_logout_invalidates_session(client, applicant):
    _login(client, applicant.email)
    assert client.get("/api/auth/me").status_code == 200
    token = client.cookies.get("session")
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set("session", token)  # replay the old token
    assert client.get("/api/auth/me").status_code == 401


def test_me_returns_user_with_session(client, applicant):
    _login(client, applicant.email)
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    assert r.json()["email"] == applicant.email


def test_me_without_session_returns_401(client):
    assert client.get("/api/auth/me").status_code == 401


def test_cors_allows_configured_origin(client):
    origin = get_settings().FRONTEND_ORIGIN
    r = client.get("/api/health", headers={"Origin": origin})
    assert r.headers["access-control-allow-origin"] == origin
    assert r.headers["access-control-allow-credentials"] == "true"


def test_cors_omits_headers_for_other_origin(client):
    r = client.get("/api/health", headers={"Origin": "https://evil.example.org"})
    assert "access-control-allow-origin" not in r.headers


def test_no_sign_up_route_exists(client):
    paths = [getattr(r, "path", "") for r in app.routes]
    assert not any(
        word in p.lower() for p in paths for word in ("register", "signup", "sign-up")
    )
    for path in ("/api/auth/register", "/api/auth/signup", "/api/users"):
        assert client.post(path, json={"email": "a@example.com", "password": "x"}).status_code in (
            404,
            405,
        )


def test_settings_loader_names_missing_variables(monkeypatch):
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    monkeypatch.delenv("FRONTEND_ORIGIN", raising=False)
    with pytest.raises(MissingSettingsError) as exc:
        load_settings()
    assert "SESSION_SECRET" in str(exc.value)
    assert "FRONTEND_ORIGIN" in str(exc.value)
