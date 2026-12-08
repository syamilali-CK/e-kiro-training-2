"""End-to-end example tests for pdf-image-extraction (task 5.1), through the upload endpoint.

Validates: Requirements 4.6, 5.2, 6.1, 7.7, 8.2, 8.3, 8.4, 8.5.
All data is fictional. The Bedrock client is the stub from bedrock_helpers; no network is used.
Failure files are built in the tests with Pillow and pypdf and never stored in sample-data.
"""

import json
import os
from pathlib import Path

import pytest
from PIL import Image

from app.config import get_settings
from app.schemas import EXTRACTION_FAILED_NOTICE
from app.services import visual_guards
from app.services.bedrock_extractor import BedrockExtractor
from app.services.extractor import ExtractionFailed
from tests.bedrock_helpers import (  # noqa: F401
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)
from tests.visual_helpers import make_image, make_pdf

CASE = {
    "deceased_name": "Abdul Rahman bin Yusof",
    "deceased_ic": "500101-14-1234",
    "date_of_death": "2026-03-14",
    "state_of_residence": "Selangor",
    "applicant_relationship": "son",
    "heirs": [{"name": "Siti binti Abdul", "relationship": "spouse"}],
}

SAMPLE_SRC = Path(__file__).resolve().parents[2] / "sample-data"
TRN3_FILE = "trn-0003-death-certificate-scan.pdf"
TRN4_FILE = "trn-0004-ic-copy-photo.png"
TRN3 = json.loads((SAMPLE_SRC / "trn-0003-expected.json").read_text(encoding="utf-8"))
TRN4 = json.loads((SAMPLE_SRC / "trn-0004-expected.json").read_text(encoding="utf-8"))


@pytest.fixture
def env(bedrock_harness, tmp_path):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    get_settings().UPLOAD_DIR = str(upload_dir)
    return bedrock_harness


@pytest.fixture
def owner(applicant, make_session):
    return {"Cookie": f"session={make_session(applicant)}"}


@pytest.fixture
def case_id(client, owner):
    r = client.post("/api/cases", json={**CASE, "submit": True}, headers=owner)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def upload(client, owner, case_id, filename, content, document_type="death_certificate"):
    return client.post(
        f"/api/cases/{case_id}/documents",
        data={"document_type": document_type},
        files={"file": (filename, content)},
        headers=owner,
    )


def use_bedrock(env, stub):
    env.stub = stub
    env.use_settings(make_settings())


def answer(expected, **over):
    """A stub answer built from an expected file, including its transcription."""
    return tool_use_response({**expected["fields"], "transcription": expected["transcription"], **over})


# ---------- (a) the real samples ----------


@pytest.mark.parametrize(
    "filename,expected,doc_type",
    [(TRN3_FILE, TRN3, "death_certificate"), (TRN4_FILE, TRN4, "ic_copy")],
    ids=["trn-0003", "trn-0004"],
)
def test_sample_with_bedrock_stub_returns_expected_fields_and_flags(
    client, owner, case_id, env, filename, expected, doc_type
):
    use_bedrock(env, StubBedrockClient(response=answer(expected)))
    content = (SAMPLE_SRC / filename).read_bytes()

    r = upload(client, owner, case_id, filename, content, doc_type)

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extraction_status"] == "extracted"
    assert body["extraction_notice"] is None
    got = {f["field_name"]: f for f in body["fields"]}
    assert set(got) == set(expected["fields"])
    for name, want in expected["fields"].items():
        assert got[name]["value"] == want["value"]
        assert got[name]["source_text"] == want["source_text"]
        assert got[name]["source_text"] in expected["transcription"]
    assert sorted((f["kind"], f["field_name"]) for f in body["flags"]) == sorted(
        (fl["kind"], fl["field"]) for fl in expected["expected_flags"]
    )
    assert len(env.stub.calls) == 1
    # the stored file is the sample, byte for byte
    stored = list(Path(get_settings().UPLOAD_DIR).iterdir())
    assert len(stored) == 1 and stored[0].read_bytes() == content


@pytest.mark.parametrize(
    "filename,doc_type",
    [(TRN3_FILE, "death_certificate"), (TRN4_FILE, "ic_copy")],
    ids=["trn-0003", "trn-0004"],
)
def test_sample_with_mock_returns_no_fields(client, owner, case_id, env, monkeypatch, filename, doc_type):
    monkeypatch.setattr(get_settings(), "EXTRACTION_PROVIDER", "mock")
    from app.services.extractor import get_extractor

    get_extractor.cache_clear()

    r = upload(client, owner, case_id, filename, (SAMPLE_SRC / filename).read_bytes(), doc_type)

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extraction_status"] == "extracted"
    assert body["fields"] == []
    assert env.factory_calls == []
    assert env.stub.calls == []


# ---------- (b) failure paths ----------


def _noise_png(width, height):
    from io import BytesIO

    buf = BytesIO()
    Image.frombytes("RGB", (width, height), os.urandom(width * height * 3)).save(buf, "PNG")
    return buf.getvalue()


def _big_image():
    content = _noise_png(1400, 1000)  # random pixels do not compress
    assert visual_guards.MAX_IMAGE_BYTES < len(content) < 5 * 1024 * 1024
    return content


def _big_pdf():
    content = make_pdf(1) + b"\n%" + b"0" * (visual_guards.MAX_PDF_BYTES + 10 - 100)
    assert visual_guards.MAX_PDF_BYTES < len(content) < 5 * 1024 * 1024
    return content


def _truncated_png():
    return make_image("PNG", 64, 64)[:-20]


# Each guard case: (file name, content builder, document_type, reason code). The stub is never called.
GUARDS = {
    "image_over_3_75_mb": (TRN4_FILE, _big_image, "ic_copy", "input_too_large"),
    "image_over_8000_px": (TRN4_FILE, lambda: make_image("PNG", 8001, 1), "ic_copy", "input_too_large"),
    "pdf_over_4_5_mb": (TRN3_FILE, _big_pdf, "death_certificate", "input_too_large"),
    "pdf_6_pages": (TRN3_FILE, lambda: make_pdf(6), "death_certificate", "input_too_large"),
    "pdf_encrypted": (TRN3_FILE, lambda: make_pdf(1, encrypted=True), "death_certificate", "unsupported_file"),
    "truncated_png": (TRN4_FILE, _truncated_png, "ic_copy", "unsupported_file"),
}

# Stub answers that reach the model but fail the transcription check.
BAD_ANSWERS = {
    "no_transcription": (
        tool_use_response(TRN4["fields"]),
        "invalid_output",
    ),
    "empty_transcription": (answer(TRN4, transcription="   "), "invalid_output"),
    "transcription_50001_chars": (answer(TRN4, transcription="x" * 50_001), "invalid_output"),
    "source_text_not_in_transcription": (
        answer(TRN4, transcription="FICTIONAL - TRAINING ONLY\nSome other text entirely"),
        "invalid_output",
    ),
}


def assert_failed(r, log_capture, reason):
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extraction_status"] == "failed"
    assert body["extraction_notice"] == EXTRACTION_FAILED_NOTICE
    assert body["fields"] == []
    assert body["flags"] == []
    records = [m for m in log_capture.lines() if "event=extraction_failed" in m]
    assert len(records) == 1
    assert f"reason={reason}" in records[0]
    assert "provider=bedrock" in records[0]


@pytest.mark.parametrize("name", list(GUARDS))
def test_guard_failure_is_stored_as_failed_and_makes_no_call(client, owner, case_id, env, log_capture, name):
    filename, build, doc_type, reason = GUARDS[name]
    use_bedrock(env, StubBedrockClient(response=answer(TRN4)))
    content = build()

    r = upload(client, owner, case_id, filename, content, doc_type)

    assert_failed(r, log_capture, reason)
    assert env.stub.calls == []
    assert env.factory_calls == []


def test_png_whose_content_is_jpeg_never_reaches_the_extractor(client, owner, case_id, env, log_capture):
    """The upload validator rejects it first (signature check); the guard also refuses it."""
    use_bedrock(env, StubBedrockClient(response=answer(TRN4)))
    content = make_image("JPEG", 64, 64)

    r = upload(client, owner, case_id, TRN4_FILE, content, "ic_copy")

    assert r.status_code == 415, r.text
    assert env.stub.calls == []
    # and if it did get through, the guard stops it before any call
    extractor = BedrockExtractor(make_settings())
    with pytest.raises(ExtractionFailed) as exc:
        extractor.extract_document(TRN4_FILE, content)
    assert exc.value.reason == "unsupported_file"
    assert env.stub.calls == []


@pytest.mark.parametrize("name", list(BAD_ANSWERS))
def test_bad_model_answer_is_stored_as_failed(client, owner, case_id, env, log_capture, name):
    response, reason = BAD_ANSWERS[name]
    use_bedrock(env, StubBedrockClient(response=response))

    r = upload(client, owner, case_id, TRN4_FILE, (SAMPLE_SRC / TRN4_FILE).read_bytes(), "ic_copy")

    assert_failed(r, log_capture, reason)
    assert len(env.stub.calls) == 1
