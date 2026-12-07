"""Property test: every extraction failure is stored as a failed Document.

Feature: bedrock-extraction, Property 6: Every failure is stored as a failed Document
**Validates: Requirements 5.1, 5.2, 5.3, 5.6, 5.7, 5.8**

No real Bedrock call is made: the stub client from bedrock_helpers is used and
socket.socket is patched to raise. All data is fictional.
"""

from pathlib import Path

import pytest
from botocore.exceptions import ConnectTimeoutError, ReadTimeoutError
from hypothesis import given, settings, strategies as st
from sqlalchemy import func, select

from app import models
from app.config import get_settings
from app.schemas import EXTRACTION_FAILED_NOTICE, today_in_app_tz
from app.services.bedrock_extractor import MAX_INPUT_CHARS
from tests.bedrock_helpers import (  # noqa: F401
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)

DOC_TEXT = "Name: Test Deceased\nDate of death: 2024-01-02\nPlace: Test Town\n"

# --- failure causes -------------------------------------------------------------------

_exc_types = st.sampled_from(
    [Exception, RuntimeError, ValueError, KeyError, OSError, ConnectionError, TimeoutError, LookupError]
)
_messages = st.text(max_size=60)


@st.composite
def client_exception(draw):
    return draw(_exc_types)(draw(_messages))


@st.composite
def timeout_exception(draw):
    cls = draw(st.sampled_from([ReadTimeoutError, ConnectTimeoutError]))
    return cls(endpoint_url="https://bedrock.example.invalid")


def _field(value, source, confidence="High"):
    return {"value": value, "source_text": source, "confidence": confidence}


INVALID_RESPONSES = [
    None,
    {},
    "not a dict",
    {"stopReason": "end_turn", "output": {"message": {"content": []}}},
    {"stopReason": "max_tokens", "output": {"message": {"content": []}}},
    {"stopReason": "tool_use", "output": {"message": {"content": [{"text": "hi"}]}}},
    {"stopReason": "tool_use", "output": {"message": {"content": "x"}}},
    tool_use_response("not an object"),
    tool_use_response({"shoe_size": _field("9", "Name: Test Deceased")}),
    tool_use_response({"full_name": _field("Test Deceased", "not in the document")}),
    tool_use_response({"full_name": {"value": "Test Deceased", "source_text": "Name: Test Deceased"}}),
    tool_use_response({"full_name": _field("Test Deceased", "Name: Test Deceased", "Certain")}),
    tool_use_response({"full_name": _field(5, "Name: Test Deceased")}),
    tool_use_response({"full_name": _field("Test Deceased", "")}),
    tool_use_response({"date_of_death": _field("02/01/2024", "Date of death: 2024-01-02")}),
    tool_use_response({"date_of_death": _field("2024-13-45", "Date of death: 2024-01-02")}),
]

_stems = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=8)


@st.composite
def failure_plan(draw):
    """Returns (filename, content, stub, expect_call)."""
    kind = draw(
        st.sampled_from(
            ["client_error", "timeout", "invalid_answer", "non_txt", "bad_utf8", "oversized"]
        )
    )
    stem = draw(_stems)
    content = DOC_TEXT.encode()
    name = stem + ".txt"
    if kind == "client_error":
        return name, content, StubBedrockClient(error=draw(client_exception())), True
    if kind == "timeout":
        return name, content, StubBedrockClient(error=draw(timeout_exception())), True
    if kind == "invalid_answer":
        return name, content, StubBedrockClient(response=draw(st.sampled_from(INVALID_RESPONSES))), True
    # Input guards: the stub would succeed if it were (wrongly) called.
    ok = StubBedrockClient(
        response=tool_use_response({"full_name": _field("Test Deceased", "Name: Test Deceased")})
    )
    if kind == "non_txt":
        ext = draw(st.sampled_from([".pdf", ".jpg", ".jpeg", ".png"]))
        sig = {".pdf": b"%PDF-", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG\r\n\x1a\n"}[ext]
        return stem + ext, sig + draw(st.binary(max_size=16)), ok, False
    if kind == "bad_utf8":
        bad = draw(st.sampled_from([b"\xff", b"\xfe\xff", b"\xc3\x28", b"\x80", b"\xf0\x28\x8c\xbc"]))
        return name, DOC_TEXT.encode() + bad + b"tail", ok, False
    extra = draw(st.integers(min_value=1, max_value=50))
    return name, b"a" * (MAX_INPUT_CHARS + extra), ok, False


# --- fixture --------------------------------------------------------------------------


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
    return {
        "headers": headers,
        "case_id": r.json()["id"],
        "upload_dir": upload_dir,
        "harness": bedrock_harness,
    }


def _case_row(session_factory, case_id):
    with session_factory() as s:
        case = s.get(models.Case, case_id)
        return tuple(getattr(case, c.key) for c in models.Case.__table__.columns)


# Feature: bedrock-extraction, Property 6: Every failure is stored as a failed Document
@settings(max_examples=100, deadline=None)
@given(plan=failure_plan())
def test_every_failure_is_stored_as_failed_document(client, session_factory, world, plan):
    filename, content, stub, expect_call = plan
    world["harness"].stub = stub
    # The extractor caches its client, so build a fresh extractor for each stub.
    world["harness"].use_settings(make_settings())
    case_before = _case_row(session_factory, world["case_id"])

    r = client.post(
        f"/api/cases/{world['case_id']}/documents",
        data={"document_type": "death_certificate"},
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
        for model in (models.DocumentField, models.DocumentFlag):
            n = s.scalar(
                select(func.count()).select_from(model).where(model.document_id == doc.id)
            )
            assert n == 0
        stored = Path(world["upload_dir"]) / doc.storage_name
        storage_name, size = doc.storage_name, doc.size_bytes
    assert stored.is_file()
    assert stored.read_bytes() == content
    assert size == len(content)
    assert not (Path(world["upload_dir"]) / (storage_name + ".tmp")).exists()

    assert _case_row(session_factory, world["case_id"]) == case_before
