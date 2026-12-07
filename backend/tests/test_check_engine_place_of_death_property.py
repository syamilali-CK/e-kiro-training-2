"""Property test for the place of death rule (fictional data only)."""

from types import SimpleNamespace

from hypothesis import given, settings, strategies as st

from app.services.check_engine import (
    KIND_MISMATCH,
    KIND_MISSING,
    KIND_UNCERTAIN,
    KIND_UNREADABLE,
    UNREADABLE_MESSAGE,
    run_checks,
)

FIELD = "place_of_death"

# Source and value alphabets share no character with the fixed messages
# (lowercase letters, "C", ":"), so a leak of document text is detectable.
_blank = st.one_of(st.none(), st.just(""), st.text(alphabet=" \t", max_size=4))
_filled = st.text(alphabet="XQZ0123456789 ", min_size=1, max_size=20).filter(lambda s: s.strip())
_texts = st.one_of(_blank, _filled)
_confidences = st.sampled_from(["High", "Medium", "Low", None])
_entry = st.one_of(st.none(), st.tuples(_texts, _texts, _confidences))
_case = st.builds(
    SimpleNamespace,
    deceased_name=st.text(alphabet="ABCDabcd ", max_size=15),
    deceased_ic=st.text(alphabet="0123456789-", max_size=14),
)
_doc_types = st.sampled_from(["death_certificate", "ic_copy", "other"])


def _flags_for_place(document_type, entry, case):
    fields = {} if entry is None else {FIELD: entry}
    return [f for f in run_checks(document_type, fields, case) if f.field_name == FIELD]


# Feature: bedrock-extraction, Property 7: Place of death follows the reference rule
# **Validates: Requirements 6.2, 6.3, 6.4, 6.5, 6.6, 6.7**
@settings(max_examples=100, deadline=None)
@given(document_type=_doc_types, entry=_entry, case=_case, other_case=_case)
def test_place_of_death_follows_the_reference_rule(document_type, entry, case, other_case):
    flags = _flags_for_place(document_type, entry, case)
    kinds = [f.kind for f in flags]

    value = ((entry[0] if entry else None) or "").strip()
    source = ((entry[1] if entry else None) or "").strip()
    confidence = entry[2] if entry else None

    # Never "missing" or "mismatch".
    assert KIND_MISSING not in kinds
    assert KIND_MISMATCH not in kinds

    if not value and not source:
        # Absent, or value and source both empty: no flag.
        assert flags == []
    elif not value:
        # Unreadable: exactly one flag, nothing else, fixed message.
        assert len(flags) == 1
        assert flags[0].kind == KIND_UNREADABLE
        assert flags[0].message == UNREADABLE_MESSAGE
    else:
        # Non-empty value: uncertain if and only if Low; never unreadable.
        assert KIND_UNREADABLE not in kinds
        assert (KIND_UNCERTAIN in kinds) == (confidence == "Low")
        assert len(flags) == (1 if confidence == "Low" else 0)

    # No document value or source text appears in any message.
    for f in flags:
        for text in (value, source):
            if text:
                assert text not in f.message

    # Changing the case values never changes the flags for this field.
    assert flags == _flags_for_place(document_type, entry, other_case)
