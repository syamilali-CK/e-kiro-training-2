"""Property test: no document content, key or provider error text leaves the system.

Covers logs and API response bodies for provider failures, invalid model answers and
successful extractions. All data is fictional and generated.
"""

import logging

import pytest
from botocore.exceptions import ClientError, ConnectTimeoutError, ReadTimeoutError
from hypothesis import HealthCheck, given, settings, strategies as st

from app.config import get_settings
from app.schemas import today_in_app_tz
from tests.bedrock_helpers import (  # noqa: F401
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)

WORD = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=6, max_size=12)
DIGITS = st.text(alphabet="0123456789", min_size=6, max_size=6)


@st.composite
def scenario(draw):
    tag = draw(WORD)
    name = "ZQNAME" + tag
    place = "ZQPLACE" + draw(WORD)
    date_line = "Date of death: 2024-0" + str(draw(st.integers(1, 9))) + "-1" + str(draw(st.integers(0, 9)))
    lines = [
        "ZQDOC header " + draw(WORD),
        "Name: " + name,
        "Place of death: " + place,
        date_line,
        "ZQDOC note " + draw(WORD),
    ]
    key = "ZQKEY" + draw(WORD) + draw(DIGITS)
    err_text = "ZQERR " + draw(WORD) + " " + draw(DIGITS)
    kind = draw(
        st.sampled_from(
            [
                "client_error",
                "generic_error",
                "read_timeout",
                "connect_timeout",
                "bad_source_text",
                "bad_date",
                "success",
            ]
        )
    )
    return {
        "lines": lines,
        "name": name,
        "place": place,
        "date_line": date_line,
        "key": key,
        "err": err_text,
        "kind": kind,
    }


def _fields(sc, source_text=None, date="2024-01-10"):
    return {
        "full_name": {"value": sc["name"], "source_text": "Name: " + sc["name"], "confidence": "High"},
        "date_of_death": {
            "value": date,
            "source_text": source_text or sc["date_line"],
            "confidence": "Medium",
        },
        "place_of_death": {
            "value": sc["place"],
            "source_text": "Place of death: " + sc["place"],
            "confidence": "Low",
        },
    }


def _stub_for(sc):
    msg = f"{sc['err']} key={sc['key']} doc={sc['name']} {sc['place']}"
    kind = sc["kind"]
    if kind == "client_error":
        err = ClientError({"Error": {"Code": "AccessDeniedException", "Message": msg}}, "Converse")
        return StubBedrockClient(error=err)
    if kind == "generic_error":
        return StubBedrockClient(error=RuntimeError(msg))
    if kind == "read_timeout":
        return StubBedrockClient(error=ReadTimeoutError(endpoint_url="https://x.invalid/" + msg))
    if kind == "connect_timeout":
        return StubBedrockClient(error=ConnectTimeoutError(endpoint_url="https://x.invalid/" + msg))
    if kind == "bad_source_text":
        return StubBedrockClient(response=tool_use_response(_fields(sc, source_text=msg)))
    if kind == "bad_date":
        return StubBedrockClient(response=tool_use_response(_fields(sc, date="not-a-date " + msg)))
    return StubBedrockClient(response=tool_use_response(_fields(sc)))


def _record_texts(record: logging.LogRecord) -> list[str]:
    texts = [record.getMessage(), str(record.msg), repr(record.args), repr(record.__dict__)]
    if record.exc_info:
        texts.append(repr(record.exc_info[1]))
    if record.exc_text:
        texts.append(record.exc_text)
    return texts


@pytest.fixture
def world(client, make_user, make_session, tmp_path, monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "UPLOAD_DIR", str(tmp_path / "uploads"))
    user = make_user("applicant")
    return {"headers": {"Cookie": f"session={make_session(user)}"}}


def _create_case(client, headers):
    body = {
        "submit": True,
        "deceased_name": "Fictional Deceased",
        "deceased_ic": "800101-10-1234",
        "date_of_death": today_in_app_tz().isoformat(),
        "state_of_residence": "Selangor",
        "applicant_relationship": "son",
        "heirs": [{"name": "Heir One", "relationship": "spouse"}],
    }
    r = client.post("/api/cases", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# Feature: bedrock-extraction, Property 9: No document content, key or provider error text leaves the system
# **Validates: Requirements 2.7, 9.1, 9.2**
@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(sc=scenario())
def test_no_content_key_or_error_text_leaves_the_system(client, world, bedrock_harness, caplog, sc):  # noqa: F811
    bedrock_harness.stub = _stub_for(sc)
    bedrock_harness.use_settings(make_settings(AWS_BEARER_TOKEN_BEDROCK=sc["key"]))
    content = "\n".join(sc["lines"]).encode("utf-8")

    case_id = _create_case(client, world["headers"])
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        r = client.post(
            f"/api/cases/{case_id}/documents",
            data={"document_type": "death_certificate"},
            files=[("file", ("certificate.txt", content))],
            headers=world["headers"],
        )
    records = list(caplog.records)
    assert r.status_code == 201, r.text
    body = r.text

    # Never allowed anywhere, on any path.
    always_secret = [sc["key"], sc["err"]]
    # Document content must not appear in logs on any path, nor in the body of a failed upload.
    content_secrets = list(sc["lines"]) + [sc["name"], sc["place"], sc["date_line"]]

    for record in records:
        for text in _record_texts(record):
            for secret in always_secret + content_secrets:
                assert secret not in text, f"log leaked a secret (kind={sc['kind']})"

    for secret in always_secret:
        assert secret not in body, f"response leaked a secret (kind={sc['kind']})"

    if sc["kind"] != "success":
        assert r.json()["extraction_status"] == "failed"
        for secret in content_secrets:
            assert secret not in body, f"failed response leaked content (kind={sc['kind']})"
