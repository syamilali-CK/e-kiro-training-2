"""API example tests for the document endpoints.

Requirements 2.9-2.13, 3.6, 4.3, 4.4, 5.8, 10.7, 10.8, 11.7, 13.1, 13.2.
All data is fictional. UPLOAD_DIR and SAMPLE_DATA_DIR point at per-test temporary directories.
"""

import json
import shutil
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app import models
from app.config import get_settings

CASE = {
    "deceased_name": "Abdul Rahman bin Yusof",
    "deceased_ic": "500101-14-1234",
    "date_of_death": "2026-03-14",
    "state_of_residence": "Selangor",
    "applicant_relationship": "son",
    "heirs": [{"name": "Siti binti Abdul", "relationship": "spouse"}],
}
PDF = b"%PDF-1.4\nfictional sample\n"


@pytest.fixture
def sample_src() -> Path:
    # Real sample data, read before any monkeypatching.
    return Path(get_settings().SAMPLE_DATA_DIR)


@pytest.fixture
def dirs(tmp_path, monkeypatch, sample_src):
    upload = tmp_path / "uploads"
    upload.mkdir()
    sample = tmp_path / "sample-data"
    shutil.copytree(sample_src, sample)
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload))
    monkeypatch.setattr(settings, "SAMPLE_DATA_DIR", str(sample))
    return upload, sample


@pytest.fixture
def upload_dir(dirs) -> Path:
    return dirs[0]


@pytest.fixture
def sample_dir(dirs) -> Path:
    return dirs[1]


def hdr(token):
    return {"Cookie": f"session={token}"}


@pytest.fixture
def owner(applicant, make_session):
    return hdr(make_session(applicant))


@pytest.fixture
def make_case(client):
    def _make(headers, submit=True):
        r = client.post("/api/cases", json={**CASE, "submit": submit}, headers=headers)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    return _make


def counts(session_factory):
    with session_factory() as s:
        return tuple(
            s.scalar(select(func.count()).select_from(m))
            for m in (models.Document, models.DocumentField, models.DocumentFlag)
        )


def stored_files(upload_dir: Path):
    return sorted(p.name for p in upload_dir.iterdir())


class Snapshot:
    """Captures document counts, stored files and the case before an upload."""

    def __init__(self, client, session_factory, upload_dir, headers, case_id):
        self.client, self.sf, self.dir = client, session_factory, upload_dir
        self.headers, self.case_id = headers, case_id
        self.counts = counts(session_factory)
        self.files = stored_files(upload_dir)
        self.case = self._case()

    def _case(self):
        r = self.client.get(f"/api/cases/{self.case_id}", headers=self.headers)
        assert r.status_code == 200
        return r.json()

    def assert_unchanged(self):
        assert counts(self.sf) == self.counts
        assert stored_files(self.dir) == self.files
        assert self._case() == self.case


@pytest.fixture
def snapshot(client, session_factory, upload_dir):
    def _snap(headers, case_id):
        return Snapshot(client, session_factory, upload_dir, headers, case_id)

    return _snap


def post(client, headers, case_id, data=None, filename="death-certificate-clean.pdf", content=PDF):
    data = {"document_type": "death_certificate"} if data is None else data
    return client.post(
        f"/api/cases/{case_id}/documents",
        data=data,
        files={"file": (filename, content)},
        headers=headers,
    )


# ---------- rejected uploads leave nothing behind ----------


def test_upload_to_draft_is_409(client, owner, make_case, snapshot):
    cid = make_case(owner, submit=False)
    snap = snapshot(owner, cid)
    assert post(client, owner, cid).status_code == 409
    snap.assert_unchanged()


def test_upload_to_other_applicants_case_is_404(client, owner, make_case, make_user, make_session, snapshot):
    cid = make_case(owner)
    snap = snapshot(owner, cid)
    other = hdr(make_session(make_user("applicant")))
    assert post(client, other, cid).status_code == 404
    assert post(client, other, str(uuid.uuid4())).status_code == 404
    snap.assert_unchanged()


def test_upload_as_officer_is_403(client, owner, make_case, officer, make_session, snapshot):
    cid = make_case(owner)
    snap = snapshot(owner, cid)
    assert post(client, hdr(make_session(officer)), cid).status_code == 403
    snap.assert_unchanged()


def test_upload_without_session_is_401(client, owner, make_case, snapshot):
    cid = make_case(owner)
    snap = snapshot(owner, cid)
    assert post(client, {}, cid).status_code == 401
    snap.assert_unchanged()


@pytest.mark.parametrize("data", [{"document_type": "passport"}, {"document_type": ""}, {}])
def test_invalid_document_type_is_422(client, owner, make_case, snapshot, data):
    cid = make_case(owner)
    snap = snapshot(owner, cid)
    r = post(client, owner, cid, data=data)
    assert r.status_code == 422
    snap.assert_unchanged()


def test_unknown_form_field_is_422(client, owner, make_case, snapshot):
    cid = make_case(owner)
    snap = snapshot(owner, cid)
    r = post(client, owner, cid, data={"document_type": "death_certificate", "extra": "x"})
    assert r.status_code == 422
    snap.assert_unchanged()


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_unsupported_methods_are_405(client, owner, make_case, snapshot, method):
    cid = make_case(owner)
    snap = snapshot(owner, cid)
    r = client.request(method, f"/api/cases/{cid}/documents", headers=owner)
    assert r.status_code == 405
    snap.assert_unchanged()


# ---------- expected-fields file problems ----------


def test_missing_expected_file_is_503(client, owner, make_case, snapshot, sample_dir):
    cid = make_case(owner)
    (sample_dir / "expected-fields.json").unlink()
    snap = snapshot(owner, cid)
    assert post(client, owner, cid).status_code == 503
    snap.assert_unchanged()


@pytest.mark.parametrize(
    "text",
    [
        "{not json",
        json.dumps({"nope": {}}),
        json.dumps(
            {
                "documents": {
                    "death-certificate-clean.pdf": {
                        "document_type": "death_certificate",
                        "fields": {"favourite_colour": {"value": "x", "source_text": "x", "confidence": "High"}},
                        "expected_flags": [],
                    }
                }
            }
        ),
        json.dumps(
            {
                "documents": {
                    "death-certificate-clean.pdf": {
                        "document_type": "death_certificate",
                        "fields": {"full_name": {"value": "x", "source_text": "x", "confidence": "Certain"}},
                        "expected_flags": [],
                    }
                }
            }
        ),
    ],
)
def test_invalid_expected_file_is_503(client, owner, make_case, snapshot, sample_dir, text):
    cid = make_case(owner)
    (sample_dir / "expected-fields.json").write_text(text, encoding="utf-8")
    snap = snapshot(owner, cid)
    r = post(client, owner, cid)
    assert r.status_code == 503
    assert "Traceback" not in r.text
    snap.assert_unchanged()


# ---------- accepted uploads ----------


def test_unknown_file_name_saves_document_with_missing_flags(client, owner, make_case, upload_dir):
    cid = make_case(owner)
    r = post(client, owner, cid, filename="unlisted-letter.pdf")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["fields"] == []
    assert {(f["kind"], f["field_name"]) for f in body["flags"]} == {
        ("missing", "full_name"),
        ("missing", "ic_number"),
        ("missing", "date_of_death"),
    }
    assert len(stored_files(upload_dir)) == 1
    listed = client.get(f"/api/cases/{cid}/documents", headers=owner).json()
    assert [d["id"] for d in listed] == [body["id"]]


def test_known_sample_is_stored_without_flags(client, owner, make_case, upload_dir):
    cid = make_case(owner)
    r = post(client, owner, cid)
    assert r.status_code == 201
    assert r.json()["flags"] == []
    assert len(r.json()["fields"]) == 3
    assert len(stored_files(upload_dir)) == 1


# ---------- officer read path ----------


def test_officer_reads_documents_of_submitted_case(client, owner, make_case, officer, make_session):
    cid = make_case(owner)
    uploaded = post(client, owner, cid).json()
    r = client.get(f"/api/work-queue/{cid}", headers=hdr(make_session(officer)))
    assert r.status_code == 200
    body = r.json()
    assert [d["id"] for d in body["documents"]] == [uploaded["id"]]
    # Compared by field name: the upload response uses extraction order, reads use DB order.
    by_name = lambda items: sorted(items, key=lambda i: (i["field_name"], i.get("kind", "")))  # noqa: E731
    assert by_name(body["documents"][0]["fields"]) == by_name(uploaded["fields"])
    assert by_name(body["documents"][0]["flags"]) == by_name(uploaded["flags"])
    assert body["case"]["id"] == cid


def test_officer_gets_404_for_draft(client, owner, make_case, officer, make_session):
    cid = make_case(owner, submit=False)
    r = client.get(f"/api/work-queue/{cid}", headers=hdr(make_session(officer)))
    assert r.status_code == 404


def test_officer_gets_404_for_unknown_case(client, officer, make_session):
    r = client.get(f"/api/work-queue/{uuid.uuid4()}", headers=hdr(make_session(officer)))
    assert r.status_code == 404


def test_applicant_cannot_use_officer_endpoint(client, owner, make_case):
    cid = make_case(owner)
    assert client.get(f"/api/work-queue/{cid}", headers=owner).status_code == 403
    assert client.get(f"/api/work-queue/{cid}").status_code == 401
