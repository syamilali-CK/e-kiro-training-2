"""Property-based test: submitted cases are immutable."""
from datetime import date, timedelta

from hypothesis import given, settings, strategies as st
from sqlalchemy import inspect, select

from app import models

STATES = ["Johor", "Kedah", "Selangor", "Sabah", "Kuala Lumpur", "Putrajaya"]
RELATIONSHIPS = ["spouse", "son", "daughter", "father", "mother", "other"]

names = st.text(alphabet="abcdefghij KLMN", min_size=1, max_size=30).filter(lambda s: s.strip())
digits = lambda n: st.text(alphabet="0123456789", min_size=n, max_size=n)  # noqa: E731
ics = st.builds(lambda a, b, c: f"{a}-{b}-{c}", digits(6), digits(2), digits(4))
heirs = st.lists(
    st.fixed_dictionaries({"name": names, "relationship": st.sampled_from(RELATIONSHIPS)}),
    min_size=1,
    max_size=6,
)


@st.composite
def case_bodies(draw):
    """Valid CaseIn bodies (so FastAPI body validation passes and the 409 rule is reached)."""
    body = {
        "deceased_name": draw(names),
        "deceased_ic": draw(ics),
        "date_of_death": (date.today() - timedelta(days=draw(st.integers(2, 4000)))).isoformat(),
        "state_of_residence": draw(st.sampled_from(STATES)),
        "applicant_relationship": draw(st.sampled_from(RELATIONSHIPS)),
        "heirs": draw(heirs),
    }
    if draw(st.booleans()):
        body["submit"] = draw(st.booleans())
    return body


def _snapshot(session_factory) -> dict:
    """Every stored column of every case and heir row."""
    with session_factory() as s:
        def row_dict(row):
            return {a.key: getattr(row, a.key) for a in inspect(row).mapper.column_attrs}

        cases = [row_dict(r) for r in s.scalars(select(models.Case).order_by(models.Case.id))]
        heir_rows = [
            row_dict(r)
            for r in s.scalars(select(models.DeclaredHeir).order_by(models.DeclaredHeir.id))
        ]
    return {"cases": cases, "heirs": heir_rows}


# Feature: login-and-registration, Property 9: Submitted cases are immutable
# **Validates: Requirements 9.6, 10.7, 11.3**
@settings(max_examples=100, deadline=None)
@given(initial=case_bodies(), update=case_bodies())
def test_submitted_cases_are_immutable(client, session_factory, make_user, make_session,
                                       initial, update):
    user = make_user("applicant")
    headers = {"Cookie": f"session={make_session(user)}"}

    initial = {**initial, "submit": True}
    created = client.post("/api/cases", json=initial, headers=headers)
    assert created.status_code == 201, created.text
    case_id = created.json()["id"]

    before = _snapshot(session_factory)
    r = client.put(f"/api/cases/{case_id}", json=update, headers=headers)

    assert r.status_code == 409, (r.status_code, r.text)
    assert _snapshot(session_factory) == before
