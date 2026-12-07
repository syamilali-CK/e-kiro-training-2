"""Property-based test: logs never contain IC numbers, field values or source text (Requirements 11.2, 11.3)."""
import json
import logging

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from app.config import get_settings
from app.schemas import today_in_app_tz

PDF = b"%PDF-1.4 fictional"
TOKEN_CHARS = "abcdefghijklmnopqrstuvwxyz"

token = st.text(alphabet=TOKEN_CHARS, min_size=4, max_size=10)
digits = lambda n: st.text(alphabet="0123456789", min_size=n, max_size=n)  # noqa: E731
ic_numbers = st.builds(lambda a, b, c: f"{a}-{b}-{c}", digits(6), digits(2), digits(4))


@st.composite
def scenario(draw):
    ic = draw(ic_numbers)
    return {
        "ic": ic,
        "name": "ZQNAME" + draw(token),
        "source_ic": "ZQSRC" + draw(token) + " " + ic,
        "source_name": "ZQSRC" + draw(token),
        "source_date": "ZQSRC" + draw(token),
        "stem": "zqfile" + draw(token),
        "kind": draw(
            st.sampled_from(
                ["ok", "ok", "bad_ext", "bad_doc_type", "unknown_field", "no_file",
                 "bad_signature", "expected_missing"]
            )
        ),
        "doc_type": draw(st.sampled_from(["death_certificate", "ic_copy", "other"])),
    }


@pytest.fixture
def world(client, make_user, make_session, tmp_path, monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "UPLOAD_DIR", str(tmp_path / "uploads"))
    user = make_user("applicant")
    headers = {"Cookie": f"session={make_session(user)}"}
    return {"headers": headers, "settings": cfg, "tmp": tmp_path, "n": [0]}


def _create_case(client, headers, ic):
    body = {
        "submit": True,
        "deceased_name": "Fictional Deceased",
        "deceased_ic": ic,
        "date_of_death": today_in_app_tz().isoformat(),
        "state_of_residence": "Selangor",
        "applicant_relationship": "son",
        "heirs": [{"name": "Heir One", "relationship": "spouse"}],
    }
    r = client.post("/api/cases", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _record_texts(record: logging.LogRecord) -> list[str]:
    texts = [record.getMessage(), str(record.msg), repr(record.args), repr(record.__dict__)]
    if record.exc_info:
        texts.append(repr(record.exc_info[1]))
    return texts


# Feature: document-upload, Property 11: Logs never contain IC numbers, field values or source text
# **Validates: Requirements 11.2, 11.3**
@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(sc=scenario())
def test_logs_never_contain_ic_values_or_source_text(client, world, caplog, sc):
    cfg = world["settings"]
    world["n"][0] += 1
    sample_dir = world["tmp"] / f"sample{world['n'][0]}"
    sample_dir.mkdir()
    filename = sc["stem"] + ".pdf"
    expected = {
        "documents": {
            filename: {
                "fields": {
                    "full_name": {"value": sc["name"], "source_text": sc["source_name"], "confidence": "High"},
                    "ic_number": {"value": sc["ic"], "source_text": sc["source_ic"], "confidence": "Medium"},
                    "date_of_death": {
                        "value": "ZQVAL" + sc["stem"],
                        "source_text": sc["source_date"],
                        "confidence": "Low",
                    },
                }
            }
        }
    }
    if sc["kind"] != "expected_missing":
        (sample_dir / "expected-fields.json").write_text(json.dumps(expected), encoding="utf-8")
    original = cfg.SAMPLE_DATA_DIR
    cfg.SAMPLE_DATA_DIR = str(sample_dir)

    secrets = [
        sc["ic"],
        sc["ic"].replace("-", ""),
        sc["name"],
        "ZQVAL" + sc["stem"],
        sc["source_ic"],
        sc["source_name"],
        sc["source_date"],
    ]

    form = {"document_type": sc["doc_type"]}
    files = [("file", (filename, PDF))]
    kind = sc["kind"]
    if kind == "bad_ext":
        files = [("file", (sc["stem"] + ".exe", PDF))]
    elif kind == "bad_doc_type":
        form = {"document_type": "passport"}
    elif kind == "unknown_field":
        form["extra"] = "1"
    elif kind == "no_file":
        files = None
    elif kind == "bad_signature":
        files = [("file", (filename, b"not a pdf"))]

    try:
        case_id = _create_case(client, world["headers"], sc["ic"])
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            r = client.post(
                f"/api/cases/{case_id}/documents", data=form, files=files, headers=world["headers"]
            )
        records = list(caplog.records)
    finally:
        cfg.SAMPLE_DATA_DIR = original

    expected_status = 201 if kind == "ok" else None
    if expected_status:
        assert r.status_code == expected_status, r.text
    else:
        assert r.status_code >= 400

    for record in records:
        for text in _record_texts(record):
            for secret in secrets:
                assert secret not in text, (
                    f"log record from {record.name!r} leaked a sensitive value (kind={kind})"
                )
