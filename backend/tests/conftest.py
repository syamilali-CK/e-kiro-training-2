"""Shared backend test infrastructure.

- Creates a separate `${POSTGRES_DB}_test` database, migrates it to head once per session
  and truncates every table between tests. The development database is never touched.
- Provides a TestClient wired to the test database, a FakeClock, user factories and a
  log-capture fixture.
"""

import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, settings as hyp_settings
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from app.clock import get_clock
from app.config import get_settings
from app.db import Base, get_db
from app import models
from app.logging_utils import RedactingFilter
from app.main import app
from app.security import hash_password, hash_token, new_token

BACKEND_DIR = Path(__file__).resolve().parent.parent

hyp_settings.register_profile(
    "default",
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
hyp_settings.load_profile("default")


def _url(database: str) -> URL:
    s = get_settings()
    return URL.create(
        "postgresql+psycopg",
        username=s.POSTGRES_USER,
        password=s.POSTGRES_PASSWORD,
        host=s.POSTGRES_HOST,
        port=s.POSTGRES_PORT_INTERNAL,
        database=database,
    )


@pytest.fixture(scope="session")
def test_db_name() -> str:
    # Unique per pytest process so concurrent runs do not collide.
    return f"{get_settings().POSTGRES_DB}_test_{os.getpid()}"


@pytest.fixture(scope="session")
def test_engine(test_db_name):
    admin = create_engine(_url("postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{test_db_name}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{test_db_name}"'))
    admin.dispose()

    url = _url(test_db_name)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option(
        "sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%")
    )
    command.upgrade(cfg, "head")
    # alembic's fileConfig disables pre-existing loggers; undo that for log capture.
    for lg in logging.root.manager.loggerDict.values():
        if isinstance(lg, logging.Logger):
            lg.disabled = False

    engine = create_engine(url, pool_pre_ping=True)
    yield engine
    engine.dispose()
    admin = create_engine(_url("postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{test_db_name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture(scope="session")
def session_factory(test_engine):
    return sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture(autouse=True)
def clean_db(test_engine):
    """Truncate all tables before each test."""
    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with test_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def db(session_factory):
    s = session_factory()
    try:
        yield s
    finally:
        s.close()


class FakeClock:
    """Controllable replacement for the Clock dependency."""

    def __init__(self, start: datetime | None = None):
        self._now = start or datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._now

    def set(self, value: datetime) -> None:
        self._now = value

    def advance(self, **kwargs) -> datetime:
        self._now += timedelta(**kwargs)
        return self._now


@pytest.fixture
def clock():
    c = FakeClock()
    app.dependency_overrides[get_clock] = lambda: c
    yield c
    app.dependency_overrides.pop(get_clock, None)


@pytest.fixture
def client(session_factory, clock):
    def _get_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)


DEFAULT_PASSWORD = "Correct-Horse-1"


@pytest.fixture
def make_user(session_factory):
    """Factory: make_user(role='applicant', email=None, password=..., name=None) -> User."""
    counter = {"n": 0}

    def _make(role="applicant", email=None, password=DEFAULT_PASSWORD, name=None, **extra):
        counter["n"] += 1
        n = counter["n"]
        with session_factory() as s:
            user = models.User(
                email=(email or f"{role}{n}@example.com").strip().lower(),
                name=name or f"Test {role.title()} {n}",
                role=role,
                password_hash=hash_password(password),
                **extra,
            )
            s.add(user)
            s.commit()
            s.refresh(user)
        user.plain_password = password  # convenience for login calls in tests
        return user

    return _make


@pytest.fixture
def applicant(make_user):
    return make_user("applicant")


@pytest.fixture
def officer(make_user):
    return make_user("officer")


@pytest.fixture
def administrator(make_user):
    return make_user("administrator")


@pytest.fixture
def make_session(session_factory, clock):
    """Factory: make_session(user) -> raw cookie token for a fresh valid session."""

    def _make(user):
        token = new_token()
        with session_factory() as s:
            s.add(
                models.Session(
                    user_id=user.id,
                    token_hash=hash_token(token),
                    created_at=clock.now(),
                    last_seen_at=clock.now(),
                )
            )
            s.commit()
        return token

    return _make


class LogCapture:
    def __init__(self):
        self.records: list[logging.LogRecord] = []

    def lines(self) -> list[str]:
        return [r.getMessage() for r in self.records]

    def text(self) -> str:
        return "\n".join(self.lines())


@pytest.fixture
def log_capture():
    """Capture all log records (as the app's redacting filter would emit them)."""
    cap = LogCapture()

    class _Handler(logging.Handler):
        def emit(self, record):
            cap.records.append(record)

    handler = _Handler(level=logging.DEBUG)
    handler.addFilter(RedactingFilter())
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        yield cap
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
