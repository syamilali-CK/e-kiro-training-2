"""Property test: every visual failure is stored as a failed Document.

Feature: pdf-image-extraction, Property 4: Visual failures are stored as failed Documents
**Validates: Requirements 4.6**

No real Bedrock call is made: the stub client from bedrock_helpers is used. Guard limits are
patched down so no example builds a multi-MB file. All data is fictional.
"""

from pathlib import Path
from unittest import mock

import pytest
from botocore.exceptions import ConnectTimeoutError, ReadTimeoutError
from hypothesis import given, settings, strategies as st
from sqlalchemy import func, select

from app import models
from app.config import get_settings
from app.schemas import EXTRACTION_FAILED_NOTICE, today_in_app_tz
from app.services import visual_guards
from tests.bedrock_helpers import (  # noqa: F401
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)
from tests.visual_helpers import make_image, make_pdf

TRANSCRIPTION = "FICTIONAL - TRAINING ONLY\nName: Test Deceased\nDate of death: 2024-01-02\n"


def _field(value, source, confidence="High"):
    return {"value": value, "source_text": source, "confidence": confidence}


GOOD_FIELD = _field("Test Deceased", "Name: Test Deceased")

INVALID_ANSWERS = [
    None,
    {},
    "not a dict",
    {"stopReason": "max_tokens", "output": {"message": {"content": []}}},
    {"stopReason": "tool_use", "output": {"message": {"content": [{"text": "hi"}]}}},
    tool_use_response({"full_name": GOOD_FIELD}),  # no transcription
    tool_use_response({"full_name": GOOD_FIELD, "transcription": "   "}),
    tool_use_response({"full_name": GOOD_FIELD, "transcription": "x" * 50_001}),
    tool_use_response({"full_name": GOOD_FIELD, "transcription": 5}),
    tool_use_response({"full_name": GOOD_FIELD, "transcription": "Some other text entirely"}),
    tool_use_response({"shoe_size": _field("9", "Name: Test Deceased"), "transcription": TRANSCRIPTION}),
    tool_use_response(
        {"full_name": _field("Test Deceased", "Name: Test Deceased", "Certain"), "transcription": TRANSCRIPTION}
    ),
]

_exc_types = st.sampled_from([Exception, RuntimeError, ValueError, KeyError, OSError, ConnectionError, TimeoutError])
_stems = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=8)


@st.composite
def visual_file(draw):
    """A valid-looking PDF or image: (filename, content, document_type)."""
    stem = draw(_stems)
    if draw(st.booleans()):
        return stem + ".pdf", make_pdf(draw(st.integers(1, 5))), "death_certificate"
    ext, fmt = draw(st.sampled_from([(".png", "PNG"), (".jpg", "JPEG"), (".jpeg", "JPEG")]))
    return stem + ext, make_image(fmt, draw(st.integers(1, 32)), draw(st.integers(1, 32))), "ic_copy"


@st.composite
def guard_file(draw):
    """A file a guard refuses: (filename, content, document_type, patches)."""
    stem = draw(_stems)
    kind = draw(
        st.sampled_from(
            ["pdf_bytes", "pdf_pages", "pdf_encrypted", "pdf_garbage", "img_bytes", "img_dim", "png_truncated"]
        )
    )
    if kind == "pdf_bytes":
        content = make_pdf(draw(st.integers(1, 3)))
        return stem + ".pdf", content, "death_certificate", {"MAX_PDF_BYTES": len(content) - 1}
    if kind == "pdf_pages":
        return stem + ".pdf", make_pdf(draw(st.integers(6, 8))), "death_certificate", {}
    if kind == "pdf_encrypted":
        return stem + ".pdf", make_pdf(draw(st.integers(1, 3)), encrypted=True), "death_certificate", {}
    if kind == "pdf_garbage":
        return stem + ".pdf", b"%PDF-1.4\n" + draw(st.binary(max_size=40)), "death_certificate", {}
    ext, fmt = draw(st.sampled_from([(".png", "PNG"), (".jpg", "JPEG"), (".jpeg", "JPEG")]))
    if kind == "img_bytes":
        content = make_image(fmt, 16, 16)
        return stem + ext, content, "ic_copy", {"MAX_IMAGE_BYTES": len(content) - 1}
    if kind == "img_dim":
        w = draw(st.integers(9, 40))
        return stem + ext, make_image(fmt, w, draw(st.integers(1, 8))), "ic_copy", {"MAX_IMAGE_DIMENSION": 8}
    content = make_image("PNG", 32, 32)[:-20]
    return stem + ".png", content, "ic_copy", {}


@st.composite
def failure_plan(draw):
    """Returns (filename, content, document_type, stub, expect_call, patches)."""
    kind = draw(st.sampled_from(["guard", "client_error", "timeout", "invalid_answer"]))
    ok = StubBedrockClient(response=tool_use_response({"full_name": GOOD_FIELD, "transcription": TRANSCRIPTION}))
    if kind == "guard":
        name, content, doc_type, patches = draw(guard_file())
        return name, content, doc_type, ok, False, patches
    name, content, doc_type = draw(visual_file())
    if kind == "client_error":
        stub = StubBedrockClient(error=draw(_exc_types)(draw(st.text(max_size=40))))
    elif kind == "timeout":
        cls = draw(st.sampled_from([ReadTimeoutError, ConnectTimeoutError]))
        stub = StubBedrockClient(error=cls(endpoint_url="https://bedrock.example.invalid"))
    else:
        stub = StubBedrockClient(response=draw(st.sampled_from(INVALID_ANSWERS)))
    return name, content, doc_type, stub, True, {}


@pytest.fixture
def world(client, make_user, make_session, tmp_path, monkeypatch, bedrock_harness):
    cfg = get_settings()
    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(cfg, "UPLOAD_DIR", str(upload_dir))
    bedrock_harness.use_settings(make_settings())

    user = make_user("applicant")
    headers = {"Cookie": f"session={make_session(user)}"}
    body = {
        "submit": True,
        "deceased_name": "Test Deceased",
        "deceased_ic": "900101-14-5678",
        "date_of_death": today_in_app_tz().isoformat(),
        "state_of_residence": "Selangor",
        "applicant_relationship": "son",
        "heirs": [{"name": "Heir One", "relationship": "spouse"}],
    }
    r = client.post("/api/cases", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return {"headers": headers, "case_id": r.json()["id"], "upload_dir": upload_dir, "harness": bedrock_harness}


def _case_row(session_factory, case_id):
    with session_factory() as s:
        case = s.get(models.Case, case_id)
        return tuple(getattr(case, c.key) for c in models.Case.__table__.columns)


# Feature: pdf-image-extraction, Property 4: Visual failures are stored as failed Documents
@settings(max_examples=100, deadline=None)
@given(plan=failure_plan())
def test_visual_failures_are_stored_as_failed_documents(client, session_factory, world, plan):
    filename, content, doc_type, stub, expect_call, patches = plan
    world["harness"].stub = stub
    world["harness"].use_settings(make_settings())  # fresh extractor for each stub
    case_before = _case_row(session_factory, world["case_id"])
    with session_factory() as s:
        docs_before = s.scalar(select(func.count()).select_from(models.Document))
    before_files = set(Path(world["upload_dir"]).glob("*")) if Path(world["upload_dir"]).exists() else set()

    with mock.patch.multiple(visual_guards, **{"MAX_PDF_BYTES": visual_guards.MAX_PDF_BYTES, **patches}):
        r = client.post(
            f"/api/cases/{world['case_id']}/documents",
            data={"document_type": doc_type},
            files=[("file", (filename, content))],
            headers=world["headers"],
        )

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extraction_status"] == "failed"
    assert body["extraction_notice"] == EXTRACTION_FAILED_NOTICE
    assert body["fields"] == []
    assert body["flags"] == []
    assert len(stub.calls) == (1 if expect_call else 0)

    with session_factory() as s:
        doc = s.get(models.Document, body["id"])
        assert doc is not None
        assert doc.extraction_status == "failed"
        total = s.scalar(select(func.count()).select_from(models.Document))
        assert total == docs_before + 1
        for model in (models.DocumentField, models.DocumentFlag):
            n = s.scalar(select(func.count()).select_from(model).where(model.document_id == doc.id))
            assert n == 0
        storage_name, size, doc_id = doc.storage_name, doc.size_bytes, doc.id
    stored = Path(world["upload_dir"]) / storage_name
    assert stored.is_file()
    assert stored.read_bytes() == content
    assert size == len(content)
    # exactly one new stored file and no leftover temp file from this upload
    assert set(Path(world["upload_dir"]).glob("*")) - before_files == {stored}

    assert _case_row(session_factory, world["case_id"]) == case_before
