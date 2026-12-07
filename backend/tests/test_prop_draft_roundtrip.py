"""Property-based test: a saved draft reads back unchanged."""
from datetime import date, datetime, timedelta

from hypothesis import given, settings, strategies as st
from sqlalchemy import select

from app import models
from app.schemas import Relationship, State

names = st.text(
    alphabet=st.characters(blacklist_categories=("Cc", "Cs")), min_size=1, max_size=60
).filter(lambda s: s.strip() != "")
ics = st.builds(
    lambda a, b, c: f"{a:06d}-{b:02d}-{c:04d}",
    st.integers(0, 999999),
    st.integers(0, 99),
    st.integers(0, 9999),
)
# Stay clear of "today" so the future-date rule never depends on the real clock edge.
dates = st.dates(min_value=date(1900, 1, 1), max_value=date.today() - timedelta(days=2))
states = st.sampled_from([s.value for s in State])
relationships = st.sampled_from([r.value for r in Relationship])

heirs = st.lists(
    st.fixed_dictionaries(
        {"name": st.one_of(st.none(), names), "relationship": st.one_of(st.none(), relationships)}
    ),
    max_size=10,
)
payloads = st.fixed_dictionaries(
    {
        "deceased_name": names,
        "deceased_ic": st.one_of(st.none(), ics),
        "date_of_death": st.one_of(st.none(), dates.map(lambda d: d.isoformat())),
        "state_of_residence": st.one_of(st.none(), states),
        "applicant_relationship": st.one_of(st.none(), relationships),
        "heirs": heirs,
    }
)
offsets = st.integers(min_value=0, max_value=86400)


# Feature: login-and-registration, Property 8: Saved drafts round trip
# **Validates: Requirements 9.1, 9.2, 9.4, 11.1**
@settings(max_examples=100, deadline=None)
@given(payload=payloads, offset=offsets)
def test_saved_draft_round_trips(
    client, clock, session_factory, applicant, make_session, payload, offset
):
    clock.advance(seconds=offset)
    # Fresh session at the current fake time so idle expiry never applies.
    headers = {"Cookie": f"session={make_session(applicant)}"}
    before = clock.now()

    r = client.post("/api/cases", json={**payload, "submit": False}, headers=headers)
    assert r.status_code == 201, r.text
    after = clock.now()
    case_id = r.json()["id"]

    r = client.get(f"/api/cases/{case_id}", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["deceased_name"] == payload["deceased_name"].strip()
    for field in ("deceased_ic", "date_of_death", "state_of_residence", "applicant_relationship"):
        assert body[field] == payload[field], field
    assert body["heirs"] == [
        {
            "name": h["name"].strip() if h["name"] is not None else None,
            "relationship": h["relationship"],
        }
        for h in payload["heirs"]
    ]
    assert body["status"] == "draft"
    assert body["reference_number"] is None
    assert body["submitted_at"] is None
    assert before <= datetime.fromisoformat(body["created_at"]) <= after

    with session_factory() as s:
        case = s.execute(select(models.Case).where(models.Case.id == case_id)).scalar_one()
        assert case.created_by == applicant.id
        assert before <= case.created_at <= after
