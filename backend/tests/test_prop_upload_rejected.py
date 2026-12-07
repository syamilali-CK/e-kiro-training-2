"""Property-based test: rejected uploads leave no trace (Requirements 2.9, 2.10, 2.13, 3.6, 4.4, 11.7)."""
import json
import os

import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import func, select

from app import models
from app.config import get_settings
from app.schemas import today_in_app_tz
from app.services.upload_validator import MAX_BYTES

PNG_SIG = b"\x89PNG\r\n\x1a\n"
OVERSIZE = b"a" * (MAX_BYTES + 1)  # built once, reused by every example

stems = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789-_", min_size=1, max_size=10)
unsupported_ext = st.sampled_from([".exe", ".gif", ".doc", ".pdf.exe", ".tx", "", ".jpgg"])
sigged_ext = st.sampled_from([".pdf", ".jpg", ".jpeg", ".png"])
any_ext = st.sampled_from([".pdf", ".jpg", ".jpeg", ".png", ".txt"])
SIGS = {".pdf": b"%PDF-", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": PNG_SIG}
BAD_DOC_TYPES = ["", "passport", "OTHER", "ic copy", "death_certificate ", "x" * 50]
BAD_SAMPLE_DIRS = ["missing", "not_json", "no_documents", "bad_confidence", "bad_field_name"]


@pytest.fixture
def world(client, make_user, make_session, tmp_path, monkeypatch):
    """Two applicants, a draft and a submitted case for the first, a submitted case for the second."""
    settings_obj = get_settings()
    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(settings_obj, "UPLOAD_DIR", str(upload_dir))

    bad_root = tmp_path / "bad"
    entries = {
        "not_json": "{not json",
        "no_documents": json.dumps({"other": {}}),
        "bad_confidence": json.dumps(
            {"documents": {"a.txt": {"fields": {"full_name": {"value": "X", "source_text": "X", "confidence": "Certain"}}}}}
        ),
        "bad_field_name": json.dumps(
            {"documents": {"a.txt": {"fields": {"shoe_size": {"value": "X", "source_text": "X", "confidence": "High"}}}}}
        ),
    }
    for name, text in entries.items():
        d = bad_root / name
        d.mkdir(parents=True)
        (d / "expected-fields.json").write_text(text, encoding="utf-8")
    (bad_root / "missing").mkdir()
    original_sample_dir = settings_obj.SAMPLE_DATA_DIR
    monkeypatch.setattr(settings_obj, "SAMPLE_DATA_DIR", original_sample_dir)

    a, b = make_user("applicant"), make_user("applicant")
    ha = {"Cookie": f"session={make_session(a)}"}
    hb = {"Cookie": f"session={make_session(b)}"}

    def case_body(submit):
        return {
            "submit": submit,
            "deceased_name": "Test Deceased",
            "deceased_ic": "900101-14-5678",
            "date_of_death": today_in_app_tz().isoformat(),
            "state_of_residence": "Selangor",
            "applicant_relationship": "son",
            "heirs": [{"name": "Heir One", "relationship": "spouse"}],
        }

    def make_case(headers, submit):
        r = client.post("/api/cases", json=case_body(submit), headers=headers)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    return {
        "headers": ha,
        "draft": make_case(ha, False),
        "submitted": make_case(ha, True),
        "other": make_case(hb, True),
        "upload_dir": upload_dir,
        "settings": settings_obj,
        "original_sample_dir": original_sample_dir,
        "bad_root": bad_root,
    }


def snapshot(session_factory, upload_dir):
    with session_factory() as s:
        counts = tuple(
            s.scalar(select(func.count()).select_from(m))
            for m in (models.Document, models.DocumentField, models.DocumentFlag)
        )
        cases = [
            tuple(getattr(c, col.key) for col in models.Case.__table__.columns)
            for c in s.scalars(select(models.Case).order_by(models.Case.id))
        ]
    files = sorted(os.listdir(upload_dir)) if upload_dir.exists() else []
    return counts, cases, files


@st.composite
def rejected_upload(draw):
    """Returns (expected_status, case_key, form_data, files, bad_sample_dir_or_None)."""
    kind = draw(
        st.sampled_from(
            ["type", "empty", "signature", "oversize", "doc_type", "unknown_field",
             "no_file", "two_files", "draft", "other_owner", "expected_file"]
        )
    )
    stem = draw(stems)
    doc_type = "death_certificate"
    data = {}
    case_key, status, sample = "submitted", 422, None
    name, content = stem + ".txt", b"hello"

    if kind == "type":
        ext = draw(unsupported_ext)
        name, status = stem + ext, 415
    elif kind == "empty":
        name = stem + draw(any_ext)
        content, status = b"", 422
    elif kind == "signature":
        ext = draw(sigged_ext)
        name = stem + ext
        content = draw(st.binary(min_size=1, max_size=32).filter(lambda x: not x.startswith(SIGS[ext])))
        status = 415
    elif kind == "oversize":
        content, status = OVERSIZE, 413
    elif kind == "doc_type":
        doc_type = draw(st.sampled_from(BAD_DOC_TYPES))
    elif kind == "unknown_field":
        data = {"extra_" + draw(stems): "1"}
    elif kind == "draft":
        case_key, status = "draft", 409
    elif kind == "other_owner":
        case_key, status = "other", 404
    elif kind == "expected_file":
        sample, status = draw(st.sampled_from(BAD_SAMPLE_DIRS)), 503

    form = {"document_type": doc_type, **data}
    if kind == "no_file":
        files = []
    elif kind == "two_files":
        files = [("file", (name, content)), ("file", (name, content))]
    else:
        files = [("file", (name, content))]
    return status, case_key, form, files, sample


# Feature: document-upload, Property 2: Rejected uploads leave no trace
# **Validates: Requirements 2.9, 2.10, 2.13, 3.6, 4.4, 11.7**
@settings(max_examples=100, deadline=None)
@given(plan=rejected_upload())
def test_rejected_uploads_leave_no_trace(client, session_factory, world, plan):
    status, case_key, form, files, sample = plan
    cfg = world["settings"]
    cfg.SAMPLE_DATA_DIR = (
        str(world["bad_root"] / sample) if sample else world["original_sample_dir"]
    )
    before = snapshot(session_factory, world["upload_dir"])
    try:
        r = client.post(
            f"/api/cases/{world[case_key]}/documents",
            data=form,
            files=files or None,
            headers=world["headers"],
        )
    finally:
        cfg.SAMPLE_DATA_DIR = world["original_sample_dir"]
    assert r.status_code == status, r.text
    assert snapshot(session_factory, world["upload_dir"]) == before
