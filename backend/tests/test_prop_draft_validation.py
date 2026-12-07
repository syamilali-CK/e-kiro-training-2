"""Property test for draft validation (CaseIn with submit=False).

Feature: login-and-registration, Property 7: Draft validation requires only the name and valid values

**Validates: Requirements 7.10**
"""

import re
from datetime import timedelta

from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from app.schemas import MAX_HEIRS, CaseIn, Relationship, State, today_in_app_tz

ABSENT = object()  # field omitted from the payload

_IC_RE = re.compile(r"[0-9]{6}-[0-9]{2}-[0-9]{4}")
_ALPHABET = "0123456789- ab"


def _name_ok(v) -> bool:
    return isinstance(v, str) and 1 <= len(v.strip()) <= 200


# ---- value strategies: (value, is_valid) pairs ----
valid_name = st.text(alphabet="abcXYZ 'ñ.-", min_size=1, max_size=60).filter(_name_ok)
invalid_name = st.one_of(
    st.just(""),
    st.text(alphabet=" \t", min_size=1, max_size=5),
    st.just("a" * 201),
    st.just(None),
    st.integers(),
)

valid_ic = st.builds(
    lambda a, b, c: f"{a:06d}-{b:02d}-{c:04d}",
    st.integers(0, 999999),
    st.integers(0, 99),
    st.integers(0, 9999),
)
invalid_ic = st.one_of(
    st.text(alphabet=_ALPHABET, max_size=20).filter(lambda s: not _IC_RE.fullmatch(s)),
    st.just("900101145678"),
    st.just(12345),
)

valid_state = st.sampled_from([s.value for s in State])
invalid_state = st.one_of(st.just("Atlantis"), st.just(""), st.just("johor"), st.just(7))

valid_rel = st.sampled_from([r.value for r in Relationship])
invalid_rel = st.one_of(st.just("cousin"), st.just(""), st.just("Spouse"), st.just(3))


def _past(n):
    return (today_in_app_tz() - timedelta(days=n)).isoformat()


def _future(n):
    return (today_in_app_tz() + timedelta(days=n)).isoformat()


valid_date = st.integers(0, 40000).map(_past)
invalid_date = st.one_of(
    st.integers(1, 5000).map(_future),
    st.just("not-a-date"),
    st.just("2020-13-45"),
)


def field(valid, invalid):
    """Absent, valid, or invalid, tagged with validity."""
    return st.one_of(
        st.just((ABSENT, True)),
        valid.map(lambda v: (v, True)),
        invalid.map(lambda v: (v, False)),
    )


heir = st.fixed_dictionaries(
    {
        "name": field(valid_name, invalid_name),
        "relationship": field(valid_rel, invalid_rel),
    }
)

heirs_list = st.one_of(
    st.just((ABSENT, True)),
    st.lists(heir, max_size=8).map(lambda hs: (hs, True)),
)


def _build(name, ic, dod, state, rel, heirs):
    payload, expected = {"submit": False}, True

    def put(key, pair):
        nonlocal expected
        value, ok = pair
        if value is not ABSENT:
            payload[key] = value
        expected = expected and ok

    # deceased_name is required: absent is invalid
    value, ok = name
    if value is not ABSENT:
        payload["deceased_name"] = value
    expected = expected and ok and value is not ABSENT

    put("deceased_ic", ic)
    put("date_of_death", dod)
    put("state_of_residence", state)
    put("applicant_relationship", rel)

    heirs_value, _ = heirs
    if heirs_value is not ABSENT:
        rows = []
        for h in heirs_value:
            row = {}
            for key in ("name", "relationship"):
                v, ok = h[key]
                if v is not ABSENT:
                    row[key] = v
                expected = expected and ok
            rows.append(row)
        payload["heirs"] = rows
    return payload, expected


@settings(max_examples=300, deadline=None)
@given(
    name=field(valid_name, invalid_name),
    ic=field(valid_ic, invalid_ic),
    dod=field(valid_date, invalid_date),
    state=field(valid_state, invalid_state),
    rel=field(valid_rel, invalid_rel),
    heirs=heirs_list,
)
def test_draft_accepted_iff_name_present_and_present_values_valid(
    name, ic, dod, state, rel, heirs
):
    # Feature: login-and-registration, Property 7: Draft validation requires only the name and valid values
    payload, expected = _build(name, ic, dod, state, rel, heirs)
    try:
        CaseIn.model_validate(payload)
        accepted = True
    except ValidationError:
        accepted = False
    assert accepted == expected, payload


@settings(max_examples=100, deadline=None)
@given(
    name=valid_name,
    heirs=st.lists(
        st.fixed_dictionaries({}, optional={"name": valid_name, "relationship": valid_rel}),
        max_size=MAX_HEIRS,
    ),
)
def test_name_only_and_incomplete_heirs_never_rejected(name, heirs):
    # Feature: login-and-registration, Property 7: Draft validation requires only the name and valid values
    CaseIn.model_validate({"deceased_name": name, "heirs": heirs})
