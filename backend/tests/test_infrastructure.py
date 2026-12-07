"""Smoke tests for the test infrastructure itself."""

from datetime import timedelta

from sqlalchemy import func, select

from app import models


def test_health_through_test_db(client):
    assert client.get("/api/health").status_code == 200


def test_factory_creates_user_and_db_is_clean(make_user, db):
    make_user("officer")
    assert db.scalar(select(func.count()).select_from(models.User)) == 1


def test_tables_truncated_between_tests(db):
    assert db.scalar(select(func.count()).select_from(models.User)) == 0


def test_fake_clock_advances(clock):
    start = clock.now()
    clock.advance(minutes=15)
    assert clock.now() - start == timedelta(minutes=15)


def test_log_capture(log_capture):
    import logging

    logging.getLogger("x").warning("ic 900101-14-5678")
    assert "900101-14-5678" not in log_capture.text()
