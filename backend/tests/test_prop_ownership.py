"""Property-based test: applicants only see their own cases, newest first."""
from hypothesis import given, settings, strategies as st

# Each entry: (index of owning applicant, seconds to advance before creating the case).
case_plans = st.lists(
    st.tuples(st.integers(0, 2), st.integers(1, 3600)), min_size=0, max_size=12
)


# Feature: login-and-registration, Property 11: Applicants see only their own cases, newest first
# **Validates: Requirements 12.1, 12.4, 12.7, 18.5**
@settings(max_examples=100, deadline=None)
@given(plan=case_plans)
def test_applicants_see_only_own_cases_newest_first(client, clock, make_user, make_session, plan):
    users = [make_user("applicant") for _ in range(3)]

    created: list[list[str]] = [[] for _ in users]  # per user, creation order
    owner_of: dict[str, int] = {}
    for owner, seconds in plan:
        clock.advance(seconds=seconds)
        # Fresh session at the current fake time so idle expiry never interferes.
        r = client.post(
            "/api/cases",
            json={"deceased_name": f"Deceased {len(owner_of)}", "submit": False},
            headers={"Cookie": f"session={make_session(users[owner])}"},
        )
        assert r.status_code == 201, r.text
        case_id = r.json()["id"]
        created[owner].append(case_id)
        owner_of[case_id] = owner

    for i, u in enumerate(users):
        h = {"Cookie": f"session={make_session(u)}"}
        r = client.get("/api/cases", headers=h)
        assert r.status_code == 200, r.text
        assert [c["id"] for c in r.json()] == list(reversed(created[i]))

        for case_id, owner in owner_of.items():
            r = client.get(f"/api/cases/{case_id}", headers=h)
            if owner == i:
                assert r.status_code == 200, r.text
            else:
                assert r.status_code == 404, r.text
