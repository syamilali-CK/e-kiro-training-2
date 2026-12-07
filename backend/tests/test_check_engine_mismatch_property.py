"""Feature: document-upload, Property 8: Mismatch flags follow the normalised comparison

**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5, 8.7**
"""

import random
from types import SimpleNamespace

from hypothesis import given, settings, strategies as st

from app.services.check_engine import (
    KIND_MISMATCH,
    normalise_ic,
    normalise_name,
    run_checks,
)

SETTINGS = settings(max_examples=100, deadline=None)

DOC_TYPES = ["death_certificate", "ic_copy", "other"]
_LETTERS = st.text(alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=1, max_size=8)

# Fictional names only (generated letters), never real people.
names = st.lists(_LETTERS, min_size=0, max_size=4).map(" ".join)
ic_digits = st.text(alphabet="0123456789", min_size=0, max_size=12)
ic_values = st.text(alphabet="0123456789- ", min_size=0, max_size=16)
confidences = st.sampled_from(["High", "Medium", "Low", None])
doc_types = st.sampled_from(DOC_TYPES)


def _case(name, ic):
    return SimpleNamespace(deceased_name=name, deceased_ic=ic)


def _mismatch_fields(flags):
    return {f.field_name for f in flags if f.kind == KIND_MISMATCH}


def _fields(name_value, ic_value, name_conf=None, ic_conf=None):
    return {
        "full_name": (name_value, name_value, name_conf),
        "ic_number": (ic_value, ic_value, ic_conf),
        "date_of_death": ("2020-01-01", "2020-01-01", None),
    }


def _expected(doc_type, value, case_value, norm):
    return bool(value.strip()) and doc_type != "other" and norm(value) != norm(case_value)


@SETTINGS
@given(doc_types, names, ic_values, names, ic_values, confidences, confidences)
def test_mismatch_iff_normalised_values_differ(doc_type, name, ic, case_name, case_ic, nc, ic_conf):
    flags = run_checks(doc_type, _fields(name, ic, nc, ic_conf), _case(case_name, case_ic))
    got = _mismatch_fields(flags)

    assert ("full_name" in got) == _expected(doc_type, name, case_name, normalise_name)
    assert ("ic_number" in got) == _expected(doc_type, ic, case_ic, normalise_ic)
    assert "date_of_death" not in got

    missing = {f.field_name for f in flags if f.kind == "missing"}
    assert not (missing & got)


@SETTINGS
@given(doc_types, names, ic_digits, st.integers(0, 2**32 - 1))
def test_case_spacing_and_separators_never_change_result(doc_type, name, digits, seed):
    rng = random.Random(seed)
    case = _case(name, digits)
    base = run_checks(doc_type, _fields(name, digits), case)

    varied_name = "".join(c.upper() if rng.random() < 0.5 else c.lower() for c in name)
    varied_name = "  " + varied_name.replace(" ", " " * rng.randint(1, 3)) + " "
    varied_ic = "".join(d + rng.choice(["", "-", " "]) for d in digits)
    varied = run_checks(doc_type, _fields(varied_name, varied_ic), case)

    assert _mismatch_fields(base) == _mismatch_fields(varied)
    # Same normalised values never mismatch (non-empty values, comparable types).
    if doc_type != "other":
        assert _mismatch_fields(varied) == set()


@SETTINGS
@given(names, ic_values, names, ic_values)
def test_other_type_never_has_mismatch(name, ic, case_name, case_ic):
    flags = run_checks("other", _fields(name, ic), _case(case_name, case_ic))
    assert _mismatch_fields(flags) == set()
