"""Property test for uncertain flags (fictional data only)."""

from types import SimpleNamespace

from hypothesis import given, settings, strategies as st

from app.services.check_engine import FIELD_ORDER, KIND_MISSING, KIND_UNCERTAIN, run_checks

_values = st.one_of(
    st.none(),
    st.just(""),
    st.text(alphabet=" \t", max_size=4),
    st.text(alphabet="ABCDabcd 0123-", min_size=1, max_size=20),
)
_confidences = st.sampled_from(["High", "Medium", "Low", None])
_entry = st.tuples(_values, st.text(max_size=20), _confidences)
_fields = st.dictionaries(st.sampled_from(FIELD_ORDER), _entry)
_case = st.builds(
    SimpleNamespace,
    deceased_name=st.text(alphabet="ABCDabcd ", max_size=15),
    deceased_ic=st.text(alphabet="0123456789-", max_size=14),
)


# Feature: document-upload, Property 7: Uncertain flags equal low-confidence non-empty fields
# **Validates: Requirements 7.1, 7.2, 7.3**
@settings(max_examples=100, deadline=None)
@given(
    document_type=st.sampled_from(["death_certificate", "ic_copy", "other"]),
    fields=_fields,
    case=_case,
)
def test_uncertain_flags_equal_low_confidence_non_empty_fields(document_type, fields, case):
    flags = run_checks(document_type, fields, case)

    expected = {
        name
        for name, (value, _src, conf) in fields.items()
        if (value or "").strip() and conf == "Low"
    }
    uncertain = [f.field_name for f in flags if f.kind == KIND_UNCERTAIN]
    missing = {f.field_name for f in flags if f.kind == KIND_MISSING}

    assert set(uncertain) == expected
    assert len(uncertain) == len(set(uncertain))
    assert not (set(uncertain) & missing)
