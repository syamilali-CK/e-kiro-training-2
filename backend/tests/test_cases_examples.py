"""Example tests for case registration: validation, ownership, submit flow, settings."""

from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app import models
from app.config import Settings
from app.schemas import today_in_app_tz

CASES = "/api/cases"
QUEUE = "/api/work-queue"


def auth(make_session, user):
    return {"Cookie": f"session={make_session(user)}"}


def payload(**over):
    body = {
        "submit": True,
        "deceased_name": "Test Deceased",
        "deceased_ic": "900101-14-5678",
        "date_of_death": today_in_app_tz().isoformat(),
        "state_of_residence": "Selangor",
        "applicant_relationship": "son",
        "heirs": [{"name": "Heir One", "relationship": "spouse"}],
    }
    body.update(over)
    return body


def fields(response):
    return {e["field"] for e in response.json()["errors"]}


def count_cases(session_factory):
    with session_factory() as s:
        return s.scalar(select(func.count()).select_from(models.Case))


# ------------------------------------------------------------------ validation


@pytest.mark.parametrize(
    "ic",
    ["9001011-4-5678", "900101145678", "900101-14-567", "900101-14-56789", "abcdef-gh-ijkl", "", "900101-14-5678 "],
)
def test_invalid_ic_rejected(client, make_session, applicant, session_factory, ic):
    r = client.post(CASES, json=payload(deceased_ic=ic), headers=auth(make_session, applicant))
    assert r.status_code == 422
    assert "deceased_ic" in fields(r)
    assert count_cases(session_factory) == 0


def test_valid_ic_accepted(client, make_session, applicant):
    r = client.post(CASES, json=payload(), headers=auth(make_session, applicant))
    assert r.status_code == 201


def test_date_of_death_today_accepted_tomorrow_rejected(client, make_session, applicant):
    h = auth(make_session, applicant)
    today = today_in_app_tz()
    ok = client.post(CASES, json=payload(date_of_death=today.isoformat()), headers=h)
    assert ok.status_code == 201
    bad = client.post(
        CASES, json=payload(date_of_death=(today + timedelta(days=1)).isoformat()), headers=h
    )
    assert bad.status_code == 422
    assert "date_of_death" in fields(bad)


def test_submit_missing_state_and_relationship(client, make_session, applicant):
    body = payload()
    del body["state_of_residence"]
    del body["applicant_relationship"]
    r = client.post(CASES, json=body, headers=auth(make_session, applicant))
    assert r.status_code == 422
    assert {"state_of_residence", "applicant_relationship"} <= fields(r)


def test_submit_with_zero_heirs_rejected(client, make_session, applicant, session_factory):
    r = client.post(CASES, json=payload(heirs=[]), headers=auth(make_session, applicant))
    assert r.status_code == 422
    assert "heirs" in fields(r)
    assert count_cases(session_factory) == 0


def test_fifty_heirs_accepted_fifty_one_rejected(client, make_session, applicant):
    h = auth(make_session, applicant)
    heirs = lambda n: [{"name": f"Heir {i}", "relationship": "other"} for i in range(n)]
    assert client.post(CASES, json=payload(heirs=heirs(50)), headers=h).status_code == 201
    assert client.post(CASES, json=payload(heirs=heirs(51)), headers=h).status_code == 422


def test_unknown_fields_rejected(client, make_session, applicant):
    h = auth(make_session, applicant)
    r = client.post(CASES, json=payload(extra_field="x"), headers=h)
    assert r.status_code == 422
    r = client.post(
        CASES, json=payload(heirs=[{"name": "A", "relationship": "son", "age": 3}]), headers=h
    )
    assert r.status_code == 422


def test_error_names_heir_row_field(client, make_session, applicant):
    heirs = [
        {"name": "Good", "relationship": "son"},
        {"name": "", "relationship": "daughter"},
    ]
    r = client.post(CASES, json=payload(heirs=heirs), headers=auth(make_session, applicant))
    assert r.status_code == 422
    body = r.json()
    assert body["detail"] == "Validation failed"
    assert "heirs.1.name" in fields(r)


def test_draft_accepted_with_only_a_name(client, make_session, applicant):
    r = client.post(
        CASES,
        json={"submit": False, "deceased_name": "Only Name"},
        headers=auth(make_session, applicant),
    )
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "draft"
    assert body["reference_number"] is None


# ------------------------------------------------------------------ ownership


def test_other_applicant_gets_404_and_empty_list(client, make_session, make_user, applicant):
    other = make_user("applicant")
    created = client.post(
        CASES, json=payload(submit=False), headers=auth(make_session, applicant)
    ).json()
    hb = auth(make_session, other)
    assert client.get(f"{CASES}/{created['id']}", headers=hb).status_code == 404
    assert (
        client.put(f"{CASES}/{created['id']}", json=payload(submit=False), headers=hb).status_code
        == 404
    )
    listing = client.get(CASES, headers=hb)
    assert listing.status_code == 200
    assert listing.json() == []


def test_officer_and_admin_get_403_on_applicant_endpoints(
    client, make_session, officer, administrator
):
    for user in (officer, administrator):
        h = auth(make_session, user)
        assert client.get(CASES, headers=h).status_code == 403
        assert client.post(CASES, json=payload(), headers=h).status_code == 403
        assert (
            client.get(f"{CASES}/00000000-0000-0000-0000-000000000000", headers=h).status_code
            == 403
        )
        assert (
            client.put(
                f"{CASES}/00000000-0000-0000-0000-000000000000", json=payload(), headers=h
            ).status_code
            == 403
        )


def test_applicant_gets_403_on_work_queue(client, make_session, applicant):
    assert client.get(QUEUE, headers=auth(make_session, applicant)).status_code == 403


def test_officer_sees_submitted_case_and_no_drafts(client, make_session, applicant, officer):
    ha = auth(make_session, applicant)
    client.post(CASES, json=payload(submit=False, deceased_name="Draft Person"), headers=ha)
    sub = client.post(CASES, json=payload(deceased_name="Submitted Person"), headers=ha).json()
    r = client.get(QUEUE, headers=auth(make_session, officer))
    assert r.status_code == 200
    items = r.json()
    assert [i["id"] for i in items] == [sub["id"]]
    assert items[0]["deceased_name"] == "Submitted Person"
    assert items[0]["applicant_name"] == applicant.name
    assert "deceased_ic" not in items[0]


# ------------------------------------------------------------------ submit flow


def test_submit_two_heirs_gets_reference_then_next(client, make_session, applicant, clock):
    h = auth(make_session, applicant)
    year = clock.now().year
    heirs = [
        {"name": "Heir One", "relationship": "spouse"},
        {"name": "Heir Two", "relationship": "daughter"},
    ]
    first = client.post(CASES, json=payload(heirs=heirs), headers=h)
    assert first.status_code == 201
    body = first.json()
    assert body["status"] == "submitted"
    assert body["status_label"] == "Submitted - awaiting documents"
    assert body["reference_number"] == f"EF-{year}-0001"
    assert [x["name"] for x in body["heirs"]] == ["Heir One", "Heir Two"]
    second = client.post(CASES, json=payload(), headers=h)
    assert second.json()["reference_number"] == f"EF-{year}-0002"


def test_put_on_submitted_case_returns_409(client, make_session, applicant):
    h = auth(make_session, applicant)
    created = client.post(CASES, json=payload(), headers=h).json()
    r = client.put(
        f"{CASES}/{created['id']}", json=payload(deceased_name="Changed"), headers=h
    )
    assert r.status_code == 409
    assert client.get(f"{CASES}/{created['id']}", headers=h).json()["deceased_name"] == "Test Deceased"


def test_draft_can_be_updated_then_submitted(client, make_session, applicant):
    h = auth(make_session, applicant)
    created = client.post(CASES, json={"submit": False, "deceased_name": "X"}, headers=h).json()
    r = client.put(f"{CASES}/{created['id']}", json=payload(), headers=h)
    assert r.status_code == 200
    assert r.json()["status"] == "submitted"
    assert r.json()["id"] == created["id"]


def test_creator_comes_from_session_and_body_creator_rejected(
    client, make_session, make_user, applicant, session_factory
):
    other = make_user("applicant")
    h = auth(make_session, applicant)
    r = client.post(CASES, json=payload(created_by=str(other.id)), headers=h)
    assert r.status_code == 422
    assert count_cases(session_factory) == 0
    ok = client.post(CASES, json=payload(), headers=h).json()
    with session_factory() as s:
        assert s.get(models.Case, ok["id"]).created_by == applicant.id


# ------------------------------------------------------------------ settings


def test_env_example_lists_every_required_setting():
    root = Path(__file__).resolve().parents[2]
    candidates = [root / ".env.example", Path("/app/.env.example")]
    path = next((p for p in candidates if p.exists()), None)
    if path is None:
        pytest.skip(".env.example is not mounted in the backend container")
    keys = {
        line.split("=", 1)[0].strip()
        for line in path.read_text().splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    required = {name for name, f in Settings.model_fields.items() if f.is_required()}
    assert required <= keys, f"missing from .env.example: {sorted(required - keys)}"
