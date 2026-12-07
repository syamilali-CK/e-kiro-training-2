"""Property test for the Check_Engine purity and flag uniqueness (fictional data only)."""

import copy
from types import SimpleNamespace

from hypothesis import given, settings, strategies as st

from app.services.check_engine import FIELD_ORDER, run_checks

_text = st.one_of(st.none(), st.text(max_size=30))
_entry = st.tuples(_text, _text, st.sampled_from([None, "High", "Medium", "Low"]))
_fields = st.dictionaries(st.sampled_from(FIELD_ORDER), _entry, max_size=3)
_case = st.builds(
    SimpleNamespace,
    deceased_name=_text,
    deceased_ic=st.one_of(st.none(), st.text(alphabet="0123456789-", max_size=14)),
)


# Feature: document-upload, Property 9: The Check_Engine is pure and flags each field at most once per kind
@settings(max_examples=100, deadline=None)
@given(
    document_type=st.sampled_from(["death_certificate", "ic_copy", "other"]),
    fields=_fields,
    case=_case,
)
def test_check_engine_is_pure_and_flags_are_unique(document_type, fields, case):
    """**Validates: Requirements 6.5, 8.6, 9.6**"""
    fields_before = copy.deepcopy(fields)
    case_before = copy.deepcopy(case)

    first = run_checks(document_type, fields, case)
    second = run_checks(document_type, fields, case)

    assert first == second
    assert fields == fields_before
    assert case == case_before

    keys = [(f.kind, f.field_name) for f in first]
    assert len(keys) == len(set(keys))
