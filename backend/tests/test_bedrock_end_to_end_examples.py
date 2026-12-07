"""End-to-end example tests for bedrock-extraction (task 5.6), through the upload endpoint.

Requirements 3.8, 3.9, 5.1-5.12, 8.6, 8.7, 9.1, 9.2, 10.2, 10.4-10.7.
All data is fictional. The Bedrock client is the stub from bedrock_helpers; no network is used.
"""

import json
import shutil
from pathlib import Path

import pytest
from botocore.exceptions import ReadTimeoutError
from sqlalchemy import func, select

from app import models
from app.config import get_settings
from tests.bedrock_helpers import (  # noqa: F401
    FICTIONAL_TOKEN,
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)

CASE = {
    "deceased_name": "Abdul Rahman bin Yusof",
    "deceased_ic": "500101-14-1234",
    "date_of_death": "2026-03-14",
    "state_of_residence": "Selangor",
    "applicant_relationship": "son",
    "heirs": [{"name": "Siti binti Abdul", "relationship": "spouse"}],
}
NOTICE = "Extraction failed, officer to review"
TRN_FILE = "trn-0002-death-certificate.txt"
LISTED_PDF = "death-certificate-clean.pdf"  # listed in expected-fields.json (mock would read 3 fields)

SAMPLE_SRC = Path(__file__).resolve().parents[2] / "sample-data"
TRN_TEXT = (SAMPLE_SRC / TRN_FILE).read_text(encoding="utf-8")
TRN_EXPECTED = json.loads((SAMPLE_SRC / "trn-0002-expected.json").read_text(encoding="utf-8"))
TRN_ANSWER = TRN_EXPECTED["fields"]

PROVIDER_ERROR_MARKER = "fictional-provider-error-marker"


@pytest.fixture
def env(bedrock_harness, tmp_path, monkeypatch):
    """Bedrock harness first (it clears the settings cache), then per-test directories.

    The sample directory is a temporary copy, so edits to it never touch the repository.
    """
    upload = tmp_path / "uploads"
    upload.mkdir()
    sample = tmp_path / "sample-data"
    shutil.copytree(SAMPLE_SRC, sample)
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload))
    monkeypatch.setattr(settings, "SAMPLE_DATA_DIR", str(sample))
    bedrock_harness.upload_dir = upload
    return bedrock_harness


def use_bedrock(env, stub):
    # List the TRN file in the temporary expected-fields.json, so a fallback would show as fields.
    expected_path = Path(get_settings().SAMPLE_DATA_DIR) / "expected-fields.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected["documents"][TRN_FILE] = {
        "document_type": "death_certificate",
        "fields": {k: v for k, v in TRN_ANSWER.items() if k != "place_of_death"},
        "expected_flags": [],
    }
    expected_path.write_text(json.dumps(expected), encoding="utf-8")
    env.stub = stub
    env.use_settings(make_settings())


def use_mock(env, monkeypatch):
    monkeypatch.setattr(get_settings(), "EXTRACTION_PROVIDER", "mock")
    from app.services.extractor import get_extractor

    get_extractor.cache_clear()


@pytest.fixture
def owner(applicant, make_session):
    return {"Cookie": f"session={make_session(applicant)}"}


@pytest.fixture
def case_id(client, owner):
    r = client.post("/api/cases", json={**CASE, "submit": True}, headers=owner)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def upload(client, owner, case_id, filename=TRN_FILE, content=None):
    content = TRN_TEXT.encode("utf-8") if content is None else content
    return client.post(
        f"/api/cases/{case_id}/documents",
        data={"document_type": "death_certificate"},
        files={"file": (filename, content)},
        headers=owner,
    )


def row_counts(session_factory):
    with session_factory() as s:
        return tuple(
            s.scalar(select(func.count()).select_from(m))
            for m in (models.Document, models.DocumentField, models.DocumentFlag)
        )


def get_case(client, owner, case_id):
    r = client.get(f"/api/cases/{case_id}", headers=owner)
    assert r.status_code == 200
    return r.json()


def stored(env):
    return sorted(env.upload_dir.iterdir())


# ---------- TRN-0002 success ----------


def test_trn_0002_with_bedrock_flags_unreadable_place_of_death(client, owner, case_id, env):
    use_bedrock(env, StubBedrockClient(response=tool_use_response(TRN_ANSWER)))
    r = upload(client, owner, case_id)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extraction_status"] == "extracted"
    assert body["extraction_notice"] is None
    by_name = {f["field_name"]: f for f in body["fields"]}
    assert [f["field_name"] for f in body["fields"]] == [
        "full_name",
        "ic_number",
        "date_of_death",
        "place_of_death",
    ]
    for name in ("full_name", "ic_number", "date_of_death"):
        assert by_name[name]["value"] == TRN_ANSWER[name]["value"] != ""
        assert by_name[name]["source_text"] == TRN_ANSWER[name]["source_text"]
    assert by_name["place_of_death"]["value"] == ""
    assert by_name["place_of_death"]["source_text"] == TRN_ANSWER["place_of_death"]["source_text"]
    assert [(f["kind"], f["field_name"]) for f in body["flags"]] == [("unreadable", "place_of_death")]
    assert len(env.stub.calls) == 1
    assert len(stored(env)) == 1


def test_trn_0002_with_mock_returns_no_fields(client, owner, case_id, env, monkeypatch):
    use_mock(env, monkeypatch)
    r = upload(client, owner, case_id)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extraction_status"] == "extracted"
    assert body["fields"] == []
    assert not any(f["kind"] == "unreadable" for f in body["flags"])
    assert env.factory_calls == []


# ---------- every failure path ----------

LONG_TEXT = ("x" * 50_001).encode("utf-8")


def _field(name, **over):
    return {name: {**TRN_ANSWER[name], **over}}


FAILURES = {
    "client_error": (
        {"error": RuntimeError(PROVIDER_ERROR_MARKER)},
        TRN_FILE,
        None,
        1,
    ),
    "read_timeout": (
        {"error": ReadTimeoutError(endpoint_url="https://bedrock.invalid")},
        TRN_FILE,
        None,
        1,
    ),
    "truncated_answer": (
        {"response": {**tool_use_response(TRN_ANSWER), "stopReason": "max_tokens"}},
        TRN_FILE,
        None,
        1,
    ),
    "unknown_field": (
        {"response": tool_use_response({**TRN_ANSWER, "religion": TRN_ANSWER["full_name"]})},
        TRN_FILE,
        None,
        1,
    ),
    "unsupported_source_text": (
        {"response": tool_use_response(_field("full_name", source_text="Name: NOT IN THE DOCUMENT"))},
        TRN_FILE,
        None,
        1,
    ),
    "bad_date": (
        {"response": tool_use_response(_field("date_of_death", value="14/03/2026"))},
        TRN_FILE,
        None,
        1,
    ),
    "pdf_upload": ({"response": tool_use_response(TRN_ANSWER)}, LISTED_PDF, b"%PDF-1.4\n" + TRN_TEXT.encode(), 0),
    "invalid_utf8": ({"response": tool_use_response(TRN_ANSWER)}, TRN_FILE, b"\xff\xfe\xfa fictional", 0),
    "too_long": ({"response": tool_use_response(TRN_ANSWER)}, TRN_FILE, LONG_TEXT, 0),
}


@pytest.mark.parametrize("name", list(FAILURES))
def test_failure_is_stored_as_failed_document(client, owner, case_id, env, session_factory, name):
    stub_args, filename, content, expected_calls = FAILURES[name]
    use_bedrock(env, StubBedrockClient(**stub_args))
    before_case = get_case(client, owner, case_id)
    before_counts = row_counts(session_factory)
    payload = TRN_TEXT.encode("utf-8") if content is None else content

    r = upload(client, owner, case_id, filename=filename, content=payload)

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extraction_status"] == "failed"
    assert body["extraction_notice"] == NOTICE
    assert body["fields"] == []  # no fallback to expected-fields.json
    assert body["flags"] == []
    assert len(env.stub.calls) == expected_calls
    # one new Document, no field or Flag rows, the file stored byte for byte
    docs, fields, flags = row_counts(session_factory)
    assert (docs, fields, flags) == (before_counts[0] + 1, before_counts[1], before_counts[2])
    files = stored(env)
    assert len(files) == 1 and files[0].read_bytes() == payload
    assert get_case(client, owner, case_id) == before_case
    # the failed Document is also what the list endpoint returns
    listed = client.get(f"/api/cases/{case_id}/documents", headers=owner).json()
    assert [(d["extraction_status"], d["fields"], d["flags"]) for d in listed] == [("failed", [], [])]
    assert PROVIDER_ERROR_MARKER not in r.text


# ---------- mock mode ----------


def test_mock_mode_documents_are_always_extracted_and_factory_unused(
    client, owner, case_id, env, monkeypatch
):
    use_mock(env, monkeypatch)
    for filename in (LISTED_PDF, "unlisted-letter.pdf", TRN_FILE):
        r = upload(client, owner, case_id, filename=filename, content=b"%PDF-1.4\nfictional\n")
        assert r.status_code == 201, r.text
        assert r.json()["extraction_status"] == "extracted"
        assert r.json()["extraction_notice"] is None
    assert env.factory_calls == []
    assert env.stub.calls == []


# ---------- logs ----------


@pytest.mark.parametrize("name", ["success", "client_error", "unsupported_source_text", "too_long"])
def test_no_log_record_contains_document_content_or_key(
    client, owner, case_id, env, log_capture, name
):
    if name == "success":
        stub = StubBedrockClient(response=tool_use_response(TRN_ANSWER))
        content = None
    else:
        stub_args, _, content, _ = FAILURES[name]
        stub = StubBedrockClient(**stub_args)
    use_bedrock(env, stub)

    r = upload(client, owner, case_id, content=content)
    assert r.status_code == 201, r.text

    log_text = log_capture.text()
    secrets = [TRN_TEXT, FICTIONAL_TOKEN, PROVIDER_ERROR_MARKER, "500101-14-1234"]
    for line in TRN_TEXT.splitlines():
        if line.strip():
            secrets.append(line.strip())
    for field in TRN_ANSWER.values():
        secrets.extend(s for s in (field["value"], field["source_text"]) if s)
    for secret in secrets:
        assert secret not in log_text
    if name != "success":
        assert "extraction_failed" in log_text
