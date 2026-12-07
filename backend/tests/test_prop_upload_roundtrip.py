"""Property-based test: accepted uploads round trip and keep the case unchanged.

Fictional data only. Users are created once per test; each example uses a fresh submitted
case, a fresh upload directory and a freshly generated expected-fields.json.
"""
import json
import uuid
from datetime import date, datetime, timezone

from hypothesis import given, settings, strategies as st
from sqlalchemy import select

from app import models
from app.config import get_settings

SIGS = {
    ".pdf": b"%PDF-",
    ".jpg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".txt": b"",
}
DOC_TYPES = ["death_certificate", "ic_copy", "other"]
FIELD_ORDER = ["full_name", "ic_number", "date_of_death"]
CASE_COLUMNS = [c.name for c in models.Case.__table__.columns]

text_values = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
    max_size=30,
)
field_entries = st.fixed_dictionaries(
    {
        "value": st.one_of(
            text_values,
            st.sampled_from(["", "  ", "Siti binti Omar", "500101-14-1234", "2026-03-14"]),
        ),
        "source_text": text_values,
        "confidence": st.sampled_from(["High", "Medium", "Low"]),
    }
)
entry_fields = st.dictionaries(st.sampled_from(FIELD_ORDER), field_entries, max_size=3)


@st.composite
def upload_plans(draw):
    """1-4 uploads. Each file name maps to one expected entry (or none)."""
    names = draw(
        st.lists(st.sampled_from(["a", "b", "c", "d", "e"]), min_size=1, max_size=4)
    )
    entries = {}
    uploads = []
    for stem in names:
        ext = draw(st.sampled_from(sorted(SIGS)))
        filename = f"sample-{stem}{ext}"
        if filename not in entries and draw(st.booleans()):
            entries[filename] = draw(entry_fields)
        uploads.append(
            (filename, draw(st.sampled_from(DOC_TYPES)), SIGS[ext] + draw(st.binary(min_size=1, max_size=40)))
        )
    return entries, uploads


def _case_snapshot(session_factory, case_id):
    with session_factory() as s:
        case = s.get(models.Case, case_id)
        return {c: getattr(case, c) for c in CASE_COLUMNS}


def _norm(items, key):
    return sorted(items, key=key)


def _comparable(doc: dict) -> dict:
    return {
        **doc,
        "fields": _norm(doc["fields"], lambda f: f["field_name"]),
        "flags": _norm(doc["flags"], lambda f: (f["kind"], f["field_name"])),
    }


# Feature: document-upload, Property 3: Accepted uploads round trip and keep the case unchanged
# **Validates: Requirements 2.5, 2.6, 2.7, 4.5, 4.6, 5.3, 5.6, 9.1, 12.1**
@settings(max_examples=100, deadline=None)
@given(plan=upload_plans())
def test_accepted_uploads_round_trip_and_keep_case_unchanged(
    plan, client, session_factory, make_user, make_session, tmp_path, monkeypatch, request
):
    # Users and session are created once per test function (Hypothesis reuses fixtures).
    state = request.node.__dict__.setdefault("_rt_state", {})
    if not state:
        owner = make_user("applicant")
        state["owner_id"] = owner.id
        state["token"] = make_session(owner)
        state["n"] = 0
    owner_id, token = state["owner_id"], state["token"]
    state["n"] += 1
    n = state["n"]

    entries, uploads = plan

    sample_dir = tmp_path / f"sample{n}"
    sample_dir.mkdir()
    (sample_dir / "expected-fields.json").write_text(
        json.dumps(
            {
                "documents": {
                    name: {"document_type": "other", "fields": fields, "expected_flags": []}
                    for name, fields in entries.items()
                }
            }
        ),
        encoding="utf-8",
    )
    upload_dir = tmp_path / f"uploads{n}"
    settings_obj = get_settings()
    monkeypatch.setattr(settings_obj, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(settings_obj, "SAMPLE_DATA_DIR", str(sample_dir))

    with session_factory() as s:
        case = models.Case(
            reference_number=f"EF-TEST-{uuid.uuid4().hex[:12]}",
            status="submitted",
            deceased_name="Abdul Rahman bin Yusof",
            deceased_ic="500101-14-1234",
            date_of_death=date(2026, 3, 14),
            state_of_residence="Selangor",
            applicant_relationship="son",
            created_by=owner_id,
            submitted_at=datetime.now(timezone.utc),
        )
        s.add(case)
        s.commit()
        case_id = case.id

    before = _case_snapshot(session_factory, case_id)
    headers = {"Cookie": f"session={token}"}

    uploaded = []
    for filename, doc_type, content in uploads:
        r = client.post(
            f"/api/cases/{case_id}/documents",
            files={"file": (filename, content)},
            data={"document_type": doc_type},
            headers=headers,
        )
        assert r.status_code == 201, (filename, doc_type, r.status_code, r.text)
        doc = r.json()
        assert doc["document_type"] == doc_type
        assert doc["original_filename"] == filename
        assert doc["case_id"] == str(case_id)
        # Fields equal the expected entry exactly (value, source text, confidence), in fixed order.
        entry = entries.get(filename, {})
        expected_fields = [
            {
                "field_name": name,
                "value": entry[name]["value"],
                "source_text": entry[name]["source_text"],
                "confidence": entry[name]["confidence"],
            }
            for name in FIELD_ORDER
            if name in entry
        ]
        got_fields = [
            {k: f[k] for k in ("field_name", "value", "source_text", "confidence")}
            for f in doc["fields"]
        ]
        assert got_fields == expected_fields
        uploaded.append(doc)

    listed = client.get(f"/api/cases/{case_id}/documents", headers=headers)
    assert listed.status_code == 200
    docs = listed.json()

    # Exactly these documents, newest first (uploads were sequential, so reverse upload order).
    assert [d["id"] for d in docs] == [d["id"] for d in reversed(uploaded)]
    by_id = {d["id"]: d for d in uploaded}
    for d in docs:
        assert _comparable(d) == _comparable(by_id[d["id"]])

    # Uploader comes from the session; each file is stored once with its size.
    with session_factory() as s:
        rows = s.execute(
            select(models.Document).where(models.Document.case_id == case_id)
        ).scalars().all()
        assert len(rows) == len(uploads)
        assert all(r.uploaded_by == owner_id for r in rows)
        stored = {p.name: p.stat().st_size for p in upload_dir.iterdir()}
        assert sorted(stored) == sorted(r.storage_name for r in rows)
        assert sorted(stored.values()) == sorted(len(c) for _, _, c in uploads)

    assert _case_snapshot(session_factory, case_id) == before
