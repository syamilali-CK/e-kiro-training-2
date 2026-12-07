"""Feature: bedrock-extraction, Property 8: Flags for the original fields are unchanged

Validates: Requirements 6.8

`check_engine.run_checks` is compared with a frozen copy of the pre-change rule
(three original fields only) for inputs with no `place_of_death` field.
Fictional data only.
"""

from types import SimpleNamespace

from hypothesis import HealthCheck, given, settings, strategies as st

from app.services import check_engine
from app.services.check_engine import Flag

# --- Frozen copy of the pre-change rule (do not edit) -----------------------

_FROZEN_FIELD_ORDER = ("full_name", "ic_number", "date_of_death")
_FROZEN_LABELS = {
    "full_name": "full name",
    "ic_number": "IC number",
    "date_of_death": "date of death",
}
_FROZEN_REQUIRED = {
    "death_certificate": ("full_name", "ic_number", "date_of_death"),
    "ic_copy": ("full_name", "ic_number"),
    "other": (),
}
_FROZEN_PREFIX = {
    "missing": "Required field not found",
    "mismatch": "Does not match the registered case",
}
_FROZEN_UNCERTAIN = "Low confidence: check this value against the document"
_FROZEN_COMPARED = ("full_name", "ic_number")


def _frozen_norm_name(s):
    return " ".join(s.split()).casefold()


def _frozen_norm_ic(s):
    return "".join(ch for ch in s if ch.isdigit())


def _frozen_message(kind, name):
    if kind == "uncertain":
        return _FROZEN_UNCERTAIN
    return f"{_FROZEN_PREFIX[kind]}: {_FROZEN_LABELS[name]}"


def _frozen_run_checks(document_type, fields, case):
    required = _FROZEN_REQUIRED.get(document_type, ())
    flags = []
    for name in _FROZEN_FIELD_ORDER:
        entry = fields.get(name)
        value = ((entry[0] if entry else None) or "").strip()
        confidence = entry[2] if entry else None
        if not value:
            if name in required:
                flags.append(Flag("missing", name, _frozen_message("missing", name)))
            continue
        if document_type != "other" and name in _FROZEN_COMPARED:
            if name == "full_name":
                mismatch = _frozen_norm_name(value) != _frozen_norm_name(case.deceased_name or "")
            else:
                mismatch = _frozen_norm_ic(value) != _frozen_norm_ic(case.deceased_ic or "")
            if mismatch:
                flags.append(Flag("mismatch", name, _frozen_message("mismatch", name)))
        if confidence == "Low":
            flags.append(Flag("uncertain", name, _frozen_message("uncertain", name)))
    return flags


# --- Strategies --------------------------------------------------------------

_text = st.one_of(
    st.none(),
    st.text(alphabet="ABCabc 123-/\t", max_size=12),
    st.sampled_from(["Siti Aminah", "  siti   AMINAH ", "900101-14-1234", "900101141234"]),
)
_entry = st.one_of(
    st.none(),
    st.tuples(_text, _text, st.sampled_from([None, "High", "Medium", "Low"])),
)
_fields = st.fixed_dictionaries({}, optional={n: _entry for n in _FROZEN_FIELD_ORDER})
_case = st.builds(
    lambda n, i: SimpleNamespace(deceased_name=n, deceased_ic=i),
    st.one_of(st.none(), st.sampled_from(["Siti Aminah", "Ali Bin Abu", ""])),
    st.one_of(st.none(), st.sampled_from(["900101-14-1234", "800202-10-5678", ""])),
)
_doc_type = st.sampled_from(["death_certificate", "ic_copy", "other", "unknown_type"])


@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@given(document_type=_doc_type, fields=_fields, case=_case)
def test_original_field_flags_unchanged(document_type, fields, case):
    # Feature: bedrock-extraction, Property 8: Flags for the original fields are unchanged
    assert "place_of_death" not in fields
    assert check_engine.run_checks(document_type, fields, case) == _frozen_run_checks(
        document_type, fields, case
    )
