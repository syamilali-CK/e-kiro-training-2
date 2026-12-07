"""Property-based test: session validity follows idle time and logout."""
from datetime import timedelta

from hypothesis import given, settings, strategies as st
from sqlalchemy import delete

from app import models
from app.config import get_settings

ME = "/api/auth/me"
LOGOUT = "/api/auth/logout"
TOUCH = timedelta(seconds=60)


def _cookie(token):
    return {"Cookie": f"session={token}"}


gaps = st.one_of(
    st.sampled_from([0, 1, 59, 60, 61, 1799, 1800, 1801, 3600]),
    st.integers(min_value=0, max_value=3600),
)
# action: me (valid cookie), logout, unknown cookie, no cookie
steps = st.tuples(gaps, st.sampled_from(["me", "me", "me", "logout", "unknown", "none"]))


# Feature: login-and-registration, Property 3: Session validity follows idle time and logout
# **Validates: Requirements 3.5, 3.6, 3.7**
@settings(max_examples=100, deadline=None)
@given(seq=st.lists(steps, min_size=1, max_size=12))
def test_session_validity_follows_idle_time_and_logout(
    client, clock, session_factory, make_user, make_session, seq
):
    idle = timedelta(minutes=get_settings().SESSION_IDLE_MINUTES)
    with session_factory() as s:
        s.execute(delete(models.Session))
        s.execute(delete(models.User))
        s.commit()
    user = make_user("applicant")
    token = make_session(user)
    last_seen = clock.now()
    revoked = False

    for gap, action in seq:
        now = clock.advance(seconds=gap)
        if action == "unknown":
            r = client.get(ME, headers=_cookie("not-a-real-token"))
            assert r.status_code == 401
        elif action == "none":
            client.cookies.clear()
            r = client.get(ME)
            assert r.status_code == 401
        elif action == "me":
            r = client.get(ME, headers=_cookie(token))
            valid = (not revoked) and now - last_seen <= idle
            assert r.status_code == (200 if valid else 401), (gap, now - last_seen)
            if valid and now - last_seen > TOUCH:
                last_seen = now
        else:  # logout: idempotent 204; revokes the session if it exists
            r = client.post(LOGOUT, headers=_cookie(token))
            assert r.status_code == 204
            revoked = True
