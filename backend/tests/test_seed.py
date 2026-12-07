"""Seed script example tests. Validates: Requirements 14.1, 14.2, 14.6"""

import pytest
from sqlalchemy import func, select

from app import seed as seed_module
from app.models import User

PASSWORDS = {
    "SEED_APPLICANT_PASSWORD": "Seed-Applicant-One-1!",
    "SEED_APPLICANT2_PASSWORD": "Seed-Applicant-Two-2!",
    "SEED_OFFICER_PASSWORD": "Seed-Officer-Three-3!",
    "SEED_ADMIN_PASSWORD": "Seed-Admin-Four-4!",
}

EXPECTED = {
    "applicant1@example.com": "applicant",
    "applicant2@example.com": "applicant",
    "officer@example.com": "officer",
    "admin@example.com": "administrator",
}


@pytest.fixture
def seed_env(monkeypatch, session_factory):
    for k, v in PASSWORDS.items():
        monkeypatch.setenv(k, v)
    # Point the seed at the test database.
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)


def test_seed_creates_users_with_argon2_hashes_and_no_password_output(
    seed_env, db, capsys, log_capture
):
    seed_module.main()
    out = capsys.readouterr()
    captured = out.out + out.err + log_capture.text()

    users = db.scalars(select(User)).all()
    assert {u.email: u.role for u in users} == EXPECTED
    for u in users:
        assert u.password_hash.startswith("$argon2")
        assert u.password_hash not in PASSWORDS.values()
    for pw in PASSWORDS.values():
        assert pw not in captured
    for email in EXPECTED:
        assert email in captured


def test_seed_is_idempotent(seed_env, db, capsys):
    seed_module.main()
    capsys.readouterr()
    first = {u.email: u.password_hash for u in db.scalars(select(User)).all()}

    seed_module.main()
    out = capsys.readouterr().out
    db.expire_all()

    assert db.scalar(select(func.count()).select_from(User)) == 4
    assert {u.email: u.password_hash for u in db.scalars(select(User)).all()} == first
    assert "created" not in out
