"""Sample document acceptance test: every real sample file yields exactly its expected Flags."""

import json
import os
from pathlib import Path

import pytest

from app.config import get_settings
from app.schemas import today_in_app_tz

SAMPLE_DIR = Path(os.environ.get("SAMPLE_DATA_DIR", "/sample-data"))
ENTRIES = sorted(json.loads((SAMPLE_DIR / "expected-fields.json").read_text("utf-8"))["documents"].items())


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    settings = get_settings()
    target = tmp_path / "uploads"
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(target))
    monkeypatch.setattr(settings, "SAMPLE_DATA_DIR", str(SAMPLE_DIR))
    return target


@pytest.mark.parametrize("file_name,entry", ENTRIES, ids=[n for n, _ in ENTRIES])
def test_sample_file_flags_match_expected(client, make_session, applicant, upload_dir, file_name, entry):
    headers = {"Cookie": f"session={make_session(applicant)}"}
    created = client.post(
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
    assert created.status_code == 201, created.text
    case_id = created.json()["id"]

    with open(SAMPLE_DIR / file_name, "rb") as fh:
        r = client.post(
            f"/api/cases/{case_id}/documents",
            files={"file": (file_name, fh)},
            data={"document_type": entry["document_type"]},
            headers=headers,
        )
    assert r.status_code == 201, r.text

    got = sorted((f["kind"], f["field_name"]) for f in r.json()["flags"])
    want = sorted((f["kind"], f["field"]) for f in entry["expected_flags"])
    assert got == want
    assert len(list(upload_dir.iterdir())) == 1
