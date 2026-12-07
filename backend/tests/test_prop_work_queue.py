"""Property-based test: the officer work queue is the submitted cases, oldest first."""
from datetime import datetime, timedelta, timezone

from hypothesis import given, settings, strategies as st
from sqlalchemy import delete

from app import models

T0 = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)

VALID = {
    "deceased_name": "Ahmad bin Ali",
    "deceased_ic": "500101-01-1234",
    "date_of_death": "2024-12-01",
    "state_of_residence": "Selangor",
    "applicant_relationship": "son",
    "heirs": [{"name": "Siti", "relationship": "spouse"}],
}

# Each case: (applicant index, submitted?, minutes offset from T0). Offsets may repeat (ties)
# and are unordered, so creation order is independent of submission-time order.
cases_strategy = st.lists(
    st.tuples(st.integers(0, 2), st.booleans(), st.integers(-500, 500)),
    min_size=0,
    max_size=12,
)


# Feature: login-and-registration, Property 13: The work queue is the set of submitted cases, oldest first
# **Validates: Requirements 13.1, 13.4, 13.7**
@settings(max_examples=100, deadline=None)
@given(specs=cases_strategy)
def test_work_queue_is_submitted_cases_oldest_first(
    client, session_factory, clock, make_user, make_session, specs
):
    with session_factory() as s:  # examples share one DB; start each from no cases
        s.execute(delete(models.Case))
        s.commit()

    applicants = [make_user("applicant") for _ in range(3)]
    officer = make_user("officer")

    submitted: dict[str, tuple[datetime, str]] = {}  # id -> (submitted_at, applicant name)
    draft_ids: set[str] = set()
    for idx, is_submitted, minutes in specs:
        when = T0 + timedelta(minutes=minutes)
        clock.set(when)
        token = make_session(applicants[idx])  # fresh session at the simulated time
        r = client.post(
            "/api/cases",
            json={**VALID, "submit": is_submitted},
            headers={"Cookie": f"session={token}"},
        )
        assert r.status_code == 201, r.text
        if is_submitted:
            submitted[r.json()["id"]] = (when, applicants[idx].name)
        else:
            draft_ids.add(r.json()["id"])

    clock.set(T0)
    officer_token = make_session(officer)
    r = client.get("/api/work-queue", headers={"Cookie": f"session={officer_token}"})
    assert r.status_code == 200
    items = r.json()

    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids))
    assert set(ids) == set(submitted)  # exactly the submitted cases
    assert not set(ids) & draft_ids  # no drafts
    times = [datetime.fromisoformat(i["submitted_at"]) for i in items]
    assert times == sorted(times)  # oldest first
    for item in items:
        when, name = submitted[item["id"]]
        assert datetime.fromisoformat(item["submitted_at"]) == when
        assert item["applicant_name"] == name
        assert item["status"] == "submitted"
