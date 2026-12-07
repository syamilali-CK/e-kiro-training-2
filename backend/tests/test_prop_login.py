"""Property-based test for login failure indistinguishability."""

import string

from hypothesis import given, settings, strategies as st
from sqlalchemy import update

from app import models

LOGIN = "/api/auth/login"
REGISTERED_EMAIL = "registered@example.com"
REAL_PASSWORD = "Correct-Horse-1"

_local = st.text(alphabet=string.ascii_lowercase + string.digits, min_size=1, max_size=20)
unknown_emails = _local.map(lambda s: f"u{s}@example.com")
passwords = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc")), min_size=1, max_size=64
).filter(lambda p: p != REAL_PASSWORD)


def _headers(response):
    return {k.lower(): v for k, v in response.headers.items() if k.lower() != "date"}


# Feature: login-and-registration, Property 1: Login failures are indistinguishable
# **Validates: Requirements 1.8, 1.9, 1.10**
@settings(max_examples=100, deadline=None)
@given(unknown_email=unknown_emails, unknown_pw=passwords, wrong_pw=passwords)
def test_login_failures_are_indistinguishable(
    client, session_factory, make_user, unknown_email, unknown_pw, wrong_pw
):
    with session_factory() as s:
        existing = s.query(models.User).filter_by(email=REGISTERED_EMAIL).one_or_none()
    if existing is None:
        make_user("applicant", email=REGISTERED_EMAIL, password=REAL_PASSWORD)
    else:
        # Keep the account unlocked between examples.
        with session_factory() as s:
            s.execute(
                update(models.User)
                .where(models.User.email == REGISTERED_EMAIL)
                .values(failed_attempts=0, locked_until=None)
            )
            s.commit()

    unknown = client.post(LOGIN, json={"email": unknown_email, "password": unknown_pw})
    wrong = client.post(LOGIN, json={"email": REGISTERED_EMAIL, "password": wrong_pw})

    for r in (unknown, wrong):
        assert r.status_code == 401
        assert r.json() == {"detail": "Invalid email or password"}
        assert "set-cookie" not in r.headers

    assert unknown.content == wrong.content
    assert _headers(unknown) == _headers(wrong)
