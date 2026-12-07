"""Property-based test: stored file paths are generated and stay inside the upload directory
(Requirements 3.10, 11.5)."""
import os
import re
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import select

from app import models
from app.config import get_settings
from app.schemas import today_in_app_tz

SAMPLE_DIR = Path(os.environ.get("SAMPLE_DATA_DIR", "/sample-data"))
HEX32 = re.compile(r"^[0-9a-f]{32}$")
EXTENSIONS = [".txt", ".pdf", ".png", ".jpg", ".jpeg"]
SIGS = {".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}

# Hostile fragments: separators, traversal, null bytes, drive letters, absolute paths.
fragments = st.sampled_from(
    ["/", "\\", "..", "../", "..\\", "/etc/", "C:\\", "\x00", "../../", ".", "~", "%2e%2e%2f", " "]
)
plain = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\r\n\"")
    | st.just("\x00"),
    max_size=40,
)
stems = st.one_of(
    st.lists(st.one_of(fragments, plain), min_size=0, max_size=8).map("".join),
    st.integers(min_value=256, max_value=1200).map(lambda n: "a" * n),
    st.integers(min_value=256, max_value=600).map(lambda n: "../" * (n // 3)),
)


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    settings_ = get_settings()
    target = tmp_path / "uploads"
    monkeypatch.setattr(settings_, "UPLOAD_DIR", str(target))
    monkeypatch.setattr(settings_, "SAMPLE_DATA_DIR", str(SAMPLE_DIR))
    target.mkdir()
    return target


@pytest.fixture
def submitted_case(client, make_session, applicant):
    headers = {"Cookie": f"session={make_session(applicant)}"}
    r = client.post(
        "/api/cases",
        json={
            "submit": True,
            "deceased_name": "Abdul Rahman bin Yusof",
            "deceased_ic": "500101-14-1234",
            "date_of_death": today_in_app_tz().isoformat(),
            "state_of_residence": "Selangor",
            "applicant_relationship": "son",
            "heirs": [{"name": "Heir One", "relationship": "spouse"}],
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"], headers


# Feature: document-upload, Property 4: Stored file paths are generated and stay inside the upload directory
# **Validates: Requirements 3.10, 11.5**
@settings(max_examples=100, deadline=None)
@given(stem=stems, ext=st.sampled_from(EXTENSIONS))
def test_stored_paths_generated_and_inside_upload_dir(
    client, session_factory, upload_dir, submitted_case, stem, ext
):
    case_id, headers = submitted_case
    filename = stem + ext
    before = set(upload_dir.iterdir())
    parent_before = set(upload_dir.parent.iterdir())

    r = client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": (filename, SIGS.get(ext, b"") + b"content")},
        data={"document_type": "other"},
        headers=headers,
    )
    assert r.status_code == 201, (filename, r.status_code, r.text)
    doc_id = r.json()["id"]

    new = set(upload_dir.iterdir()) - before
    assert len(new) == 1, new
    stored = next(iter(new))
    # Generated name: 32 lowercase hex chars, no extension, no trace of the original name.
    assert HEX32.match(stored.name), stored.name
    assert stored.is_file() and not stored.is_symlink()
    assert stored.resolve().parent == upload_dir.resolve()
    # Nothing was written anywhere else next to the upload directory.
    assert set(upload_dir.parent.iterdir()) - parent_before == set()
    # No leftover temp files.
    assert not [p for p in upload_dir.iterdir() if p.name.endswith(".tmp")]

    with session_factory() as s:
        doc = s.execute(select(models.Document).where(models.Document.id == doc_id)).scalar_one()
        assert doc.storage_name == stored.name
        assert HEX32.match(doc.storage_name)
