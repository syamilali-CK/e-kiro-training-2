"""Property-based test: IC numbers never appear in list responses or logs."""
from datetime import date, timedelta

from hypothesis import given, settings, strategies as st

from app.logging_utils import mask_ic

names = st.text(alphabet="abcdefghijklmnopqrstuvwxyz ", min_size=1, max_size=40).filter(
    lambda s: s.strip() != ""
)
ics = st.builds(
    lambda a, b, c: f"{a:06d}-{b:02d}-{c:04d}",
    st.integers(0, 999999),
    st.integers(0, 99),
    st.integers(0, 9999),
)


def _payload(name, ic, submit):
    return {
        "deceased_name": name,
        "deceased_ic": ic,
        "date_of_death": (date.today() - timedelta(days=5)).isoformat(),
        "state_of_residence": "Selangor",
        "applicant_relationship": "spouse",
        "heirs": [{"name": name, "relationship": "spouse"}],
        "submit": submit,
    }


# Feature: login-and-registration, Property 12: IC numbers are never exposed in lists or logs
# **Validates: Requirements 12.9, 16.1**
@settings(max_examples=100, deadline=None)
@given(name=names, ic=ics, submit_via=st.sampled_from(["create", "update"]))
def test_ic_never_in_lists_or_logs(
    client, make_user, make_session, log_capture, name, ic, submit_via
):
    applicant = make_user("applicant")
    officer = make_user("officer")
    a_headers = {"Cookie": f"session={make_session(applicant)}"}
    o_headers = {"Cookie": f"session={make_session(officer)}"}

    if submit_via == "create":
        r = client.post("/api/cases", json=_payload(name, ic, True), headers=a_headers)
        assert r.status_code == 201, r.text
    else:
        r = client.post("/api/cases", json=_payload(name, ic, False), headers=a_headers)
        assert r.status_code == 201, r.text
        r = client.put(
            f"/api/cases/{r.json()['id']}", json=_payload(name, ic, True), headers=a_headers
        )
        assert r.status_code == 200, r.text
    # Owner detail view is allowed to carry the IC.
    case_id = r.json()["id"]
    assert client.get(f"/api/cases/{case_id}", headers=a_headers).json()["deceased_ic"] == ic

    own = client.get("/api/cases", headers=a_headers)
    queue = client.get("/api/work-queue", headers=o_headers)
    assert own.status_code == 200 and queue.status_code == 200
    assert len(own.json()) >= 1 and len(queue.json()) >= 1
    assert ic not in own.text
    assert ic not in queue.text

    assert ic not in log_capture.text()

    masked = mask_ic(ic)
    assert masked == "******-**-" + ic[-4:]
    assert ic[:-4] not in masked
