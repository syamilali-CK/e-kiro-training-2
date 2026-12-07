"""Property test for seed idempotence.

Feature: login-and-registration, Property 15: Seeding is idempotent
**Validates: Requirements 14.5**
"""

from argon2 import PasswordHasher
from hypothesis import given, settings, strategies as st
from sqlalchemy import select, text

from app import seed as seed_module
from app.db import Base
from app.models import User

_fast = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)

SEED_EMAILS = [email for _, email, _, _ in seed_module.SEED_USERS]
PASSWORD_VARS = [var for *_, var in seed_module.SEED_USERS]


def _rows(session_factory):
    with session_factory() as s:
        return {
            u.email: (u.password_hash, u.name, u.role)
            for u in s.scalars(select(User)).all()
        }


@settings(max_examples=100, deadline=None)
@given(
    runs=st.integers(min_value=1, max_value=4),
    pre_existing=st.sets(st.sampled_from(SEED_EMAILS)),
    tweak=st.text(min_size=1, max_size=10, alphabet="abcdefgh"),
)
def test_seeding_is_idempotent(monkeypatch, session_factory, test_engine, runs, pre_existing, tweak):
    # Feature: login-and-registration, Property 15: Seeding is idempotent
    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with test_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))

    for var in PASSWORD_VARS:
        monkeypatch.setenv(var, f"Seed-{var}-9!")
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)
    monkeypatch.setattr(seed_module, "hash_password", _fast.hash)

    # Pre-existing seed users with deliberately different values must be left alone.
    with session_factory() as s:
        for name, email, role, _ in seed_module.SEED_USERS:
            if email in pre_existing:
                s.add(
                    User(
                        email=email,
                        name=f"{name}-{tweak}",
                        role="applicant",
                        password_hash=_fast.hash(f"other-{tweak}"),
                    )
                )
        s.commit()
    initial = _rows(session_factory)

    seed_module.seed()
    after_first = _rows(session_factory)
    assert set(after_first) == set(SEED_EMAILS)
    for email, row in initial.items():
        assert after_first[email] == row

    for _ in range(runs - 1):
        results = seed_module.seed()
        assert not any(created for *_, created in results)
        assert _rows(session_factory) == after_first
