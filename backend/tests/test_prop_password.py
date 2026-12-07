"""Property-based test for password handling (hashing and log hygiene)."""

import pytest
from argon2 import PasswordHasher
from hypothesis import given, settings, strategies as st

from app import models, security

LOGIN = "/api/auth/login"

# A distinctive prefix keeps the password from matching unrelated log or body text by chance.
passwords = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc")), min_size=0, max_size=60
).map(lambda s: "Zq9#" + s)


@pytest.fixture(autouse=True)
def cheap_argon2(monkeypatch):
    """Lower the argon2 cost inside this module only; verification reads params from the hash."""
    monkeypatch.setattr(
        security, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    )


# Feature: login-and-registration, Property 4: Passwords are only stored as hashes and never logged
# **Validates: Requirements 1.12, 3.9, 3.10, 16.2, 16.3**
@settings(max_examples=100, deadline=None)
@given(password=passwords)
def test_passwords_are_only_stored_as_hashes_and_never_logged(
    client, session_factory, make_user, log_capture, password
):
    log_capture.records.clear()
    user = make_user("applicant", password=password)

    with session_factory() as s:
        stored = s.get(models.User, user.id).password_hash

    # Stored value is a hash, verifies only against the original password.
    assert stored != password
    assert password not in stored
    assert security.verify_password(stored, password)
    assert not security.verify_password(stored, password + "x")
    assert not security.verify_password(stored, password[:-1])

    wrong = password + "x"
    responses = [client.post(LOGIN, json={"email": user.email, "password": password})]
    token = responses[0].cookies.get("session") or ""
    set_cookie = responses[0].headers.get("set-cookie", "")
    assert responses[0].status_code == 200
    assert set_cookie  # a session was issued

    # Wrong attempts until the account locks, then a correct attempt against the lock.
    for _ in range(5):
        responses.append(client.post(LOGIN, json={"email": user.email, "password": wrong}))
    assert responses[-1].status_code in (401, 423)
    responses.append(client.post(LOGIN, json={"email": user.email, "password": password}))
    assert responses[-1].status_code == 423

    # Raw session token: the value of the first cookie in Set-Cookie.
    raw_token = set_cookie.split(";", 1)[0].split("=", 1)[1]
    secrets_ = [password, stored, raw_token]
    if token:
        secrets_.append(token)

    log_text = log_capture.text()
    for r in responses:
        body = r.text
        for secret in secrets_:
            assert secret not in body
    for secret in secrets_:
        assert secret not in log_text
    assert wrong not in log_text
