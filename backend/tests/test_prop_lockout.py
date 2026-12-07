"""Property-based test: login lockout compared against a pure reference model."""

from datetime import datetime, timedelta, timezone

from hypothesis import given, settings, strategies as st
from sqlalchemy import delete, update

from app import models

LOGIN = "/api/auth/login"
EMAIL = "lockme@example.com"
UNKNOWN_EMAIL = "nobody@example.com"
GOOD = "Correct-Horse-1"
BAD = "Wrong-Password-9"
START = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
LOCK = timedelta(minutes=15)


class Model:
    """Reference model: 5th consecutive wrong password locks for 15 minutes."""

    def __init__(self):
        self.failed = 0
        self.locked_until = None

    def attempt(self, registered, correct, now):
        """Return (status_code, locked_until or None)."""
        if not registered:
            return 401, None
        if self.locked_until is not None and self.locked_until > now:
            return 423, self.locked_until
        if self.locked_until is not None:
            self.locked_until = None
            self.failed = 0
        if not correct:
            self.failed += 1
            if self.failed >= 5:
                self.locked_until = now + LOCK
            return 401, None
        self.failed = 0
        return 200, None


gaps = st.one_of(
    st.sampled_from([0, 1, 60, 899, 900, 901]),
    st.integers(min_value=0, max_value=1800),
)
# Bias towards registered/wrong so that locks occur often.
attempts = st.tuples(
    st.sampled_from([True, True, True, True, False]),  # registered
    st.sampled_from([True, False, False, False]),  # correct password
    gaps,
)


# Feature: login-and-registration, Property 2: Lockout follows the reference model
# **Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.7, 2.8, 2.9, 17.7**
@settings(max_examples=100, deadline=None)
@given(seq=st.lists(attempts, min_size=1, max_size=14))
def test_lockout_follows_reference_model(client, clock, session_factory, make_user, seq):
    with session_factory() as s:
        exists = s.query(models.User).filter_by(email=EMAIL).one_or_none() is not None
    if not exists:
        make_user("applicant", email=EMAIL, password=GOOD)
    with session_factory() as s:
        s.execute(
            update(models.User)
            .where(models.User.email == EMAIL)
            .values(failed_attempts=0, locked_until=None)
        )
        s.execute(delete(models.Session))
        s.commit()

    clock.set(START)
    model = Model()
    for registered, correct, gap in seq:
        now = clock.advance(seconds=gap)
        expected, exp_until = model.attempt(registered, correct, now)
        body = {
            "email": EMAIL if registered else UNKNOWN_EMAIL,
            "password": GOOD if correct else BAD,
        }
        r = client.post(LOGIN, json=body)
        assert r.status_code == expected, (body, gap, r.text)
        if expected == 200:
            assert "set-cookie" in r.headers
        else:
            assert "set-cookie" not in r.headers
        if expected == 423:
            assert r.json()["detail"] == "Account locked"
            assert datetime.fromisoformat(r.json()["locked_until"]) == exp_until
        if expected == 401:
            assert r.json() == {"detail": "Invalid email or password"}

    with session_factory() as s:
        u = s.query(models.User).filter_by(email=EMAIL).one()
        assert u.failed_attempts == model.failed
        assert u.locked_until == model.locked_until
