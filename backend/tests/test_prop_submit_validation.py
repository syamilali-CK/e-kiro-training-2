"""Property-based test: submit validation matches an independent reference validator."""
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from hypothesis import given, settings, strategies as st
from sqlalchemy import func, select

from app import models
from app.config import get_settings

STATES = [
    "Johor", "Kedah", "Kelantan", "Melaka", "Negeri Sembilan", "Pahang", "Perak", "Perlis",
    "Pulau Pinang", "Sabah", "Sarawak", "Selangor", "Terengganu", "Kuala Lumpur", "Labuan",
    "Putrajaya",
]
RELATIONSHIPS = [
    "spouse", "son", "daughter", "father", "mother", "brother", "sister", "grandfather",
    "grandmother", "grandson", "granddaughter", "other",
]
KNOWN_TOP = {
    "submit", "deceased_name", "deceased_ic", "date_of_death", "state_of_residence",
    "applicant_relationship", "heirs",
}
IC_RE = re.compile(r"^[0-9]{6}-[0-9]{2}-[0-9]{4}$")
DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

MISSING = object()  # key omitted from the payload


# ------------------------------------------------------------------ reference validator
def _bad_name(value) -> bool:
    return not isinstance(value, str) or not (1 <= len(value.strip()) <= 200)


def _bad_choice(value, allowed) -> bool:
    return not isinstance(value, str) or value not in allowed


def _bad_date(value, today: date) -> bool:
    if not isinstance(value, str) or not DATE_RE.match(value):
        return True
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return True
    return parsed > today


def reference_invalid_fields(payload: dict, today: date) -> set[str]:
    """Return the set of field paths a strict (submit) validation must reject."""
    bad: set[str] = set()
    get = lambda k: payload.get(k)  # noqa: E731  (absent and null are both "missing")
    if _bad_name(get("deceased_name")):
        bad.add("deceased_name")
    ic = get("deceased_ic")
    if not isinstance(ic, str) or not IC_RE.match(ic):
        bad.add("deceased_ic")
    if _bad_date(get("date_of_death"), today):
        bad.add("date_of_death")
    if _bad_choice(get("state_of_residence"), STATES):
        bad.add("state_of_residence")
    if _bad_choice(get("applicant_relationship"), RELATIONSHIPS):
        bad.add("applicant_relationship")
    heirs = get("heirs")
    if not isinstance(heirs, list) or not (1 <= len(heirs) <= 50):
        bad.add("heirs")
    # An oversized list is rejected as a whole ("heirs"); rows are checked only otherwise.
    if isinstance(heirs, list) and len(heirs) <= 50:
        for i, heir in enumerate(heirs):
            if _bad_name(heir.get("name")):
                bad.add(f"heirs.{i}.name")
            if _bad_choice(heir.get("relationship"), RELATIONSHIPS):
                bad.add(f"heirs.{i}.relationship")
            for key in heir:
                if key not in ("name", "relationship"):
                    bad.add(f"heirs.{i}.{key}")
    for key in payload:
        if key not in KNOWN_TOP:
            bad.add(key)
    return bad


# ------------------------------------------------------------------ strategies
_letters = st.text(alphabet="abcdefghijkl MNOP\t", min_size=0, max_size=12)


def _name_of_length(n: int, pad: bool):
    core = "A" * n
    return core if not pad else f" {core} "


names = st.one_of(
    st.just("Ahmad bin Ali"),
    _letters,
    st.just("   "),
    st.integers(min_value=0, max_value=210).map(lambda n: "x" * n),
    st.sampled_from([199, 200, 201]).flatmap(
        lambda n: st.booleans().map(lambda p: _name_of_length(n, p))
    ),
    st.integers(min_value=1, max_value=5).map(lambda n: n),  # wrong type
    st.none(),
)
top_names = st.one_of(names, st.just(MISSING))

_digits = lambda n: st.text(alphabet="0123456789", min_size=n, max_size=n)  # noqa: E731
good_ic = st.builds(lambda a, b, c: f"{a}-{b}-{c}", _digits(6), _digits(2), _digits(4))
ics = st.one_of(
    good_ic,
    good_ic,
    st.text(alphabet="0123456789-", max_size=16),
    st.builds(lambda a, b, c: f"{a}{b}{c}", _digits(6), _digits(2), _digits(4)),
    good_ic.map(lambda s: s + "0"),
    good_ic.map(lambda s: s[1:]),
    good_ic.map(lambda s: s.replace("-", "/")),
    good_ic.map(lambda s: "a" + s[1:]),
    st.just(""),
    st.none(),
    st.just(MISSING),
)

dates = st.one_of(
    st.integers(min_value=-4000, max_value=-1).map(lambda d: ("off", d)),
    st.sampled_from([0, 0, 1, 2, 30, -1]).map(lambda d: ("off", d)),
    st.sampled_from(["", "not-a-date", "2020-13-01", "2021-02-30", "2020-1-1", "01/02/2020"])
    .map(lambda s: ("raw", s)),
    st.just(("raw", None)),
    st.just(("raw", MISSING)),
)

states = st.one_of(
    st.sampled_from(STATES), st.sampled_from(STATES), st.sampled_from(["Atlantis", "johor", ""]),
    st.none(), st.just(MISSING),
)
rels = st.one_of(
    st.sampled_from(RELATIONSHIPS), st.sampled_from(RELATIONSHIPS),
    st.sampled_from(["cousin", "Son", ""]), st.none(), st.just(MISSING),
)


@st.composite
def heir_rows(draw, mostly_valid: bool):
    heir = {}
    name = draw(st.just("Heir Name") if mostly_valid else names)
    rel = draw(st.sampled_from(RELATIONSHIPS) if mostly_valid else rels)
    if name is not MISSING:
        heir["name"] = name
    if rel is not MISSING:
        heir["relationship"] = rel
    if draw(st.integers(0, 15)) == 0:
        heir["nickname"] = "x"  # unknown heir field
    return heir


@st.composite
def payloads(draw):
    count = draw(
        st.one_of(
            st.sampled_from([0, 1, 2, 50, 51]),
            st.integers(min_value=0, max_value=51),
        )
    )
    mostly_valid = count > 5
    heirs = draw(st.lists(heir_rows(mostly_valid), min_size=count, max_size=count))
    heirs_value = draw(st.sampled_from(["list"] * 12 + ["none", "missing"]))
    payload = {"submit": True}
    values = {
        "deceased_name": draw(top_names),
        "deceased_ic": draw(ics),
        "state_of_residence": draw(states),
        "applicant_relationship": draw(rels),
    }
    date_kind = draw(dates)
    for key, value in values.items():
        if value is not MISSING:
            payload[key] = value
    if heirs_value == "list":
        payload["heirs"] = heirs
    elif heirs_value == "none":
        payload["heirs"] = None
    if draw(st.integers(0, 9)) == 0:
        payload["unknown_field"] = draw(st.sampled_from(["x", 1, None]))
    return payload, date_kind, draw(st.integers(0, 3)) == 0


def _counts(session_factory) -> tuple[int, int]:
    with session_factory() as s:
        cases = s.scalar(select(func.count()).select_from(models.Case))
        heirs = s.scalar(select(func.count()).select_from(models.DeclaredHeir))
    return cases, heirs


# Feature: login-and-registration, Property 6: Submit validation matches the reference rules and leaves no trace on rejection
# **Validates: Requirements 7.8, 7.9, 7.11, 8.5**
@settings(max_examples=150, deadline=None)
@given(data=payloads())
def test_submit_validation_matches_reference_and_leaves_no_trace(
    client, session_factory, make_user, make_session, data
):
    payload, (kind, dval), _unused = data
    today = datetime.now(ZoneInfo(get_settings().APP_TIMEZONE)).date()
    if kind == "off":
        payload["date_of_death"] = (today + timedelta(days=dval)).isoformat()
    elif dval is not MISSING:
        payload["date_of_death"] = dval

    user = make_user("applicant")
    token = make_session(user)
    before = _counts(session_factory)

    expected_bad = reference_invalid_fields(payload, today)
    r = client.post("/api/cases", json=payload, headers={"Cookie": f"session={token}"})

    after = _counts(session_factory)
    if expected_bad:
        assert r.status_code == 422, (r.status_code, expected_bad, payload)
        reported = {e["field"] for e in r.json()["errors"]}
        assert expected_bad <= reported, (expected_bad - reported, payload)
        assert after == before
    else:
        assert r.status_code == 201, (r.status_code, r.text, payload)
        assert after == (before[0] + 1, before[1] + len(payload["heirs"]))
