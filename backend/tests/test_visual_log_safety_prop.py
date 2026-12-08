"""Property test: nothing from a visual upload leaks into logs or error messages.

Feature: pdf-image-extraction, Property 5: Nothing from the file leaks into logs
**Validates: Requirements 5.1, 5.3, 8.6**

No real Bedrock call is made: the stub client from bedrock_helpers is used. All data is
fictional and generated.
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
from tests.visual_helpers import make_image, make_pdf

WORD = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=6, max_size=12)
DIGITS = st.text(alphabet="0123456789", min_size=6, max_size=6)


@st.composite
def scenario(draw):
    name = "ZQNAME" + draw(WORD)
    place = "ZQPLACE" + draw(WORD)
    ic_digits = draw(st.text(alphabet="0123456789", min_size=12, max_size=12))
    ic = f"{ic_digits[:6]}-{ic_digits[6:8]}-{ic_digits[8:]}"
    date_line = "Date of death: 2024-0" + str(draw(st.integers(1, 9))) + "-1" + str(draw(st.integers(0, 9)))
    lines = [
        "ZQDOC header " + draw(WORD),
        "Name: " + name,
        "IC: " + ic,
        "Place of death: " + place,
        date_line,
        "ZQDOC note " + draw(WORD),
    ]
    if draw(st.booleans()):
        filename, content, doc_type = "scan.pdf", make_pdf(draw(st.integers(1, 3))), "death_certificate"
    else:
        filename, content, doc_type = "scan.png", make_image("PNG", 16, 16), "ic_copy"
    # Random tail so every 32-byte run of the file is unique to this upload.
    content += draw(st.binary(min_size=64, max_size=96))
    return {
        "lines": lines,
        "name": name,
        "place": place,
        "ic": ic,
        "ic_digits": ic_digits,
        "date_line": date_line,
        "key": "ZQKEY" + draw(WORD) + draw(DIGITS),
        "err": "ZQERR " + draw(WORD) + " " + draw(DIGITS),
        "kind": draw(
            st.sampled_from(
                ["success", "client_error", "generic_error", "read_timeout", "connect_timeout", "bad_source_text"]
            )
        ),
        "file": (filename, content, doc_type),
    }


def _fields(sc, source_text=None):
    def f(value, source, conf):
        return {"value": value, "source_text": source, "confidence": conf}

    return {
        "full_name": f(sc["name"], "Name: " + sc["name"], "High"),
        "ic_number": f(sc["ic"], "IC: " + sc["ic"], "High"),
        "date_of_death": f("2024-01-10", source_text or sc["date_line"], "Medium"),
        "place_of_death": f(sc["place"], "Place of death: " + sc["place"], "Low"),
        "transcription": "\n".join(sc["lines"]),
    }


def _stub_for(sc):
    msg = f"{sc['err']} key={sc['key']} doc={sc['name']} {sc['place']} ic={sc['ic']}"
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
    return StubBedrockClient(response=tool_use_response(_fields(sc)))


def _record_texts(record: logging.LogRecord) -> list[str]:
    texts = [record.getMessage(), str(record.msg), repr(record.args), repr(record.__dict__)]
    if record.exc_info:
        texts.append(repr(record.exc_info[1]))
        texts.append(str(record.exc_info[1]))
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


def _file_runs(content: bytes, size: int = 32) -> list[bytes]:
    return [content[i : i + size] for i in range(0, len(content) - size + 1)]


def _contains_run(text: str, runs: list[bytes]) -> bool:
    candidates = [text.encode("utf-8", "surrogateescape"), text.encode("latin-1", "replace")]
    return any(run in cand for cand in candidates for run in runs)


# Feature: pdf-image-extraction, Property 5: Nothing from the file leaks into logs
@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(sc=scenario())
def test_nothing_from_the_file_leaks_into_logs(client, world, bedrock_harness, caplog, sc):  # noqa: F811
    bedrock_harness.stub = _stub_for(sc)
    bedrock_harness.use_settings(make_settings(AWS_BEARER_TOKEN_BEDROCK=sc["key"]))
    filename, content, doc_type = sc["file"]

    case_id = _create_case(client, world["headers"])
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        r = client.post(
            f"/api/cases/{case_id}/documents",
            data={"document_type": doc_type},
            files=[("file", (filename, content))],
            headers=world["headers"],
        )
    records = list(caplog.records)
    assert r.status_code == 201, r.text

    secrets = list(sc["lines"]) + [
        sc["name"],
        sc["place"],
        sc["date_line"],
        sc["ic"],
        sc["ic_digits"],
        sc["ic_digits"][:8],  # more than the last 4 digits of the IC number
        sc["key"],
        sc["err"],
    ]
    runs = _file_runs(content)

    for record in records:
        for text in _record_texts(record):
            for secret in secrets:
                assert secret not in text, f"log leaked a secret (kind={sc['kind']})"
            assert not _contains_run(text, runs), f"log leaked file bytes (kind={sc['kind']})"

    # Error messages: the key and provider error text never appear in any response.
    body = r.text
    for secret in (sc["key"], sc["err"]):
        assert secret not in body, f"response leaked a secret (kind={sc['kind']})"
    if sc["kind"] != "success":
        assert r.json()["extraction_status"] == "failed"
        for secret in secrets:
            assert secret not in body, f"failed response leaked content (kind={sc['kind']})"
        assert not _contains_run(body, runs)
