"""Migration 0003 test: upgrade a scratch database from 0002 to 0003.

Uses its own scratch database (dropped afterwards). The development database and the
shared test database are never touched.

Validates: Requirements 6.9
"""

import logging
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError

from app.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parent.parent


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


def _alembic_cfg(url: URL) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option(
        "sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%")
    )
    return cfg


def _reenable_loggers() -> None:
    # alembic's fileConfig disables pre-existing loggers; undo that for other tests.
    for lg in logging.root.manager.loggerDict.values():
        if isinstance(lg, logging.Logger):
            lg.disabled = False


@pytest.fixture(scope="module")
def scratch():
    """Scratch database at revision 0002 with one document. Yields (engine, cfg, doc_id)."""
    name = f"{get_settings().POSTGRES_DB}_mig0003_{os.getpid()}"
    admin = create_engine(_url("postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{name}"'))

    url = _url(name)
    cfg = _alembic_cfg(url)
    engine = create_engine(url)
    try:
        command.upgrade(cfg, "0002")
        _reenable_loggers()

        with engine.begin() as conn:
            user_id = conn.execute(
                text(
                    "INSERT INTO users (email, name, role, password_hash) "
                    "VALUES ('mig@example.com', 'Migration Tester', 'applicant', 'x') RETURNING id"
                )
            ).scalar_one()
            case_id = conn.execute(
                text(
                    "INSERT INTO cases (deceased_name, created_by) "
                    "VALUES ('Ahmad Test Fictional', :u) RETURNING id"
                ),
                {"u": user_id},
            ).scalar_one()
            doc_id = conn.execute(
                text(
                    "INSERT INTO documents (case_id, document_type, original_filename, "
                    "storage_name, size_bytes, uploaded_by) "
                    "VALUES (:c, 'death_certificate', 'old.txt', 'mig-old-storage', 10, :u) "
                    "RETURNING id"
                ),
                {"c": case_id, "u": user_id},
            ).scalar_one()
            # Pre-existing rows using the old values must survive the upgrade.
            conn.execute(
                text(
                    "INSERT INTO document_fields (document_id, field_name, value, source_text, confidence) "
                    "VALUES (:d, 'full_name', 'Ahmad Test Fictional', 'Name: Ahmad Test Fictional', 'High')"
                ),
                {"d": doc_id},
            )

        # Old constraints reject the new values at 0002.
        with pytest.raises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO document_flags (document_id, kind, field_name, message) "
                        "VALUES (:d, 'unreadable', 'place_of_death', 'm')"
                    ),
                    {"d": doc_id},
                )

        command.upgrade(cfg, "0003")
        _reenable_loggers()
        yield engine, cfg, doc_id
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _rejected(engine, sql: str, params: dict) -> bool:
    try:
        with engine.begin() as conn:
            conn.execute(text(sql), params)
    except IntegrityError:
        return True
    return False


def test_existing_documents_read_as_extracted(scratch):
    engine, _, doc_id = scratch
    with engine.connect() as conn:
        status = conn.execute(
            text("SELECT extraction_status FROM documents WHERE id = :d"), {"d": doc_id}
        ).scalar_one()
        kept = conn.execute(
            text("SELECT count(*) FROM document_fields WHERE document_id = :d"), {"d": doc_id}
        ).scalar_one()
    assert status == "extracted"
    assert kept == 1


def test_new_extraction_status_failed_inserts_and_others_rejected(scratch):
    engine, _, doc_id = scratch
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE documents SET extraction_status = 'failed' WHERE id = :d"), {"d": doc_id}
        )
        conn.execute(
            text("UPDATE documents SET extraction_status = 'extracted' WHERE id = :d"),
            {"d": doc_id},
        )
    assert _rejected(
        engine,
        "UPDATE documents SET extraction_status = 'pending' WHERE id = :d",
        {"d": doc_id},
    )


def test_new_field_name_inserts_and_others_rejected(scratch):
    engine, _, doc_id = scratch
    insert = (
        "INSERT INTO document_fields (document_id, field_name, value, source_text, confidence) "
        "VALUES (:d, :f, '', 'Place of death: unreadable', 'Low')"
    )
    with engine.begin() as conn:
        conn.execute(text(insert), {"d": doc_id, "f": "place_of_death"})
    assert _rejected(engine, insert, {"d": doc_id, "f": "place_of_birth"})


def test_new_flag_kind_and_field_name_insert_and_others_rejected(scratch):
    engine, _, doc_id = scratch
    insert = (
        "INSERT INTO document_flags (document_id, kind, field_name, message) "
        "VALUES (:d, :k, :f, 'm')"
    )
    with engine.begin() as conn:
        conn.execute(text(insert), {"d": doc_id, "k": "unreadable", "f": "place_of_death"})
    assert _rejected(engine, insert, {"d": doc_id, "k": "illegible", "f": "place_of_death"})
    assert _rejected(engine, insert, {"d": doc_id, "k": "unreadable", "f": "place_of_birth"})
