"""Property-based test: document access control (Requirements 2.10, 10.2, 10.7, 11.1).

All data is fictional. UPLOAD_DIR points at a temporary directory.
"""
import uuid

import pytest
from hypothesis import given, settings, strategies as st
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
UPLOADS = [
    ("death_certificate", "death-certificate-clean.pdf", b"%PDF-1.4\nfictional\n"),
    ("death_certificate", "death-certificate-missing-date.pdf", b"%PDF-1.4\nfictional\n"),
    ("ic_copy", "ic-copy-low-confidence.jpg", b"\xff\xd8\xff\xe0fictional"),
    ("other", "unlisted-letter.pdf", b"%PDF-1.4\nfictional\n"),
]


def hdr(token):
    return {"Cookie": f"session={token}"}


def norm(doc):
    """Order-insensitive view of a document's identity, fields and flags."""
    fields = sorted(
        (f["field_name"], f["value"], f["source_text"], f["confidence"]) for f in doc["fields"]
    )
    flags = sorted((f["kind"], f["field_name"]) for f in doc["flags"])
    return doc["id"], doc["document_type"], fields, flags


def doc_set(docs):
    return sorted(norm(d) for d in docs)


@pytest.fixture
def world(client, make_user, make_session, tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(upload_dir))

    owner = hdr(make_session(make_user("applicant")))
    other = hdr(make_session(make_user("applicant")))
    officer = hdr(make_session(make_user("officer")))

    def make_case(headers, submit):
        r = client.post("/api/cases", json={**CASE, "submit": submit}, headers=headers)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    submitted = make_case(owner, True)
    draft = make_case(owner, False)
    uploaded = []
    for doc_type, name, content in UPLOADS:
        r = client.post(
            f"/api/cases/{submitted}/documents",
            data={"document_type": doc_type},
            files={"file": (name, content)},
            headers=owner,
        )
        assert r.status_code == 201, r.text
        uploaded.append(r.json())
    return {
        "actors": {"owner": owner, "other": other, "officer": officer, "anon": {}},
        "cases": {"submitted": submitted, "draft": draft, "unknown": str(uuid.uuid4())},
        "uploaded": uploaded,
    }


def doc_count(session_factory):
    with session_factory() as s:
        return s.scalar(select(func.count()).select_from(models.Document))


# Feature: document-upload, Property 10: Only the owner and officers can read a case's documents
# **Validates: Requirements 2.10, 10.2, 10.7, 11.1**
@settings(max_examples=100, deadline=None)
@given(
    actor=st.sampled_from(["owner", "other", "officer", "anon"]),
    target=st.sampled_from(["submitted", "draft", "unknown"]),
    endpoint=st.sampled_from(["upload", "list", "officer"]),
)
def test_only_owner_and_officers_read_documents(client, session_factory, world, actor, target, endpoint):
    headers = world["actors"][actor]
    case_id = world["cases"][target]
    before = doc_count(session_factory)

    if endpoint == "upload":
        r = client.post(
            f"/api/cases/{case_id}/documents",
            data={"document_type": "death_certificate"},
            files={"file": ("death-certificate-clean.pdf", b"%PDF-1.4\nfictional\n")},
            headers=headers,
        )
    elif endpoint == "list":
        r = client.get(f"/api/cases/{case_id}/documents", headers=headers)
    else:
        r = client.get(f"/api/work-queue/{case_id}", headers=headers)

    applicant_endpoint = endpoint in ("upload", "list")
    if actor == "anon":
        assert r.status_code == 401, r.text
    elif applicant_endpoint and actor == "officer":
        assert r.status_code == 403, r.text
    elif endpoint == "officer" and actor in ("owner", "other"):
        assert r.status_code == 403, r.text
    elif actor == "other" or target == "unknown":
        assert r.status_code == 404, r.text
    elif endpoint == "upload" and target == "draft":
        assert r.status_code == 409, r.text
    elif endpoint == "officer" and target == "draft":
        assert r.status_code == 404, r.text
    elif endpoint == "upload":
        assert r.status_code == 201, r.text
    else:
        assert r.status_code == 200, r.text
        docs = r.json() if endpoint == "list" else r.json()["documents"]
        expected = [] if target == "draft" else world["uploaded"]  # drafts never hold documents
        assert doc_set(docs) == doc_set(expected)
        if endpoint == "officer":
            assert r.json()["case"]["id"] == case_id

    if not (endpoint == "upload" and r.status_code == 201):
        assert doc_count(session_factory) == before
    else:
        # The owner's accepted upload adds exactly one document to the expected set.
        assert doc_count(session_factory) == before + 1
        world["uploaded"].append(r.json())
