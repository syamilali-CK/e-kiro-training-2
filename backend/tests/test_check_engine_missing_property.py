"""Property test for Check_Engine missing flags (fictional data only)."""

from types import SimpleNamespace

from hypothesis import given, settings, strategies as st

from app.services.check_engine import FIELD_ORDER, REQUIRED_FIELDS, run_checks

CASE = SimpleNamespace(deceased_name="Ahmad Bin Fiktif", deceased_ic="900101015555")

_value = st.one_of(
    st.none(),
    st.just(""),
    st.text(alphabet=" \t\n", max_size=5),
    st.text(alphabet="abcXYZ 0123456789-", min_size=1, max_size=20),
)
_entry = st.tuples(
    _value,
    st.one_of(st.none(), st.text(max_size=20)),
    st.sampled_from([None, "High", "Medium", "Low"]),
)
_fields = st.dictionaries(st.sampled_from(FIELD_ORDER), _entry)


# Feature: document-upload, Property 6: Missing flags equal the required fields that are absent or empty
# **Validates: Requirements 6.1, 6.2, 6.3, 6.4**
@settings(max_examples=100, deadline=None)
@given(
    document_type=st.sampled_from(["death_certificate", "ic_copy", "other"]),
    fields=_fields,
)
def test_missing_flags_equal_absent_or_empty_required_fields(document_type, fields):
    flags = run_checks(document_type, fields, CASE)
    got = {f.field_name for f in flags if f.kind == "missing"}
    expected = {
        n
        for n in REQUIRED_FIELDS[document_type]
        if not ((fields.get(n) or (None,))[0] or "").strip()
    }
    assert got == expected
    if document_type == "other":
        assert got == set()


def test_no_fields_gives_all_required_missing():
    for doc_type, required in REQUIRED_FIELDS.items():
        flags = run_checks(doc_type, {}, CASE)
        assert {f.field_name for f in flags if f.kind == "missing"} == set(required)
