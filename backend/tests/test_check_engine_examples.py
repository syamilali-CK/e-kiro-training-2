"""Example tests for the Check_Engine checks (missing, uncertain, mismatch). Fictional data only."""

from types import SimpleNamespace

from app.services.check_engine import Flag, run_checks

CASE = SimpleNamespace(deceased_name="Ahmad Bin Contoh", deceased_ic="900101-01-0001")

NAME = "Ahmad Bin Contoh"
IC = "900101-01-0001"
DOD = "2024-01-15"


def _f(value, confidence="High", source="source text"):
    return (value, source, confidence)


def _good_cert():
    return {
        "full_name": _f(NAME),
        "ic_number": _f(IC),
        "date_of_death": _f(DOD),
    }


def _kinds(flags):
    return [(f.kind, f.field_name) for f in flags]


# --- missing (Requirements 6.1, 6.4) ---


def test_missing_required_field_produces_flag():
    fields = _good_cert()
    del fields["date_of_death"]
    flags = run_checks("death_certificate", fields, CASE)
    assert _kinds(flags) == [("missing", "date_of_death")]
    assert isinstance(flags[0], Flag)


def test_missing_none_when_all_required_present():
    assert run_checks("death_certificate", _good_cert(), CASE) == []


def test_missing_empty_value_counts_as_missing():
    fields = _good_cert()
    fields["ic_number"] = _f("   ")
    assert _kinds(run_checks("death_certificate", fields, CASE)) == [("missing", "ic_number")]


def test_other_type_never_flags_missing():
    assert run_checks("other", {}, CASE) == []


# --- uncertain (Requirements 7.1, 7.2) ---


def test_low_confidence_produces_uncertain_flag():
    fields = _good_cert()
    fields["date_of_death"] = _f(DOD, "Low")
    assert _kinds(run_checks("death_certificate", fields, CASE)) == [
        ("uncertain", "date_of_death")
    ]


def test_high_and_medium_confidence_produce_no_uncertain_flag():
    fields = _good_cert()
    fields["full_name"] = _f(NAME, "Medium")
    fields["date_of_death"] = _f(DOD, "High")
    assert run_checks("death_certificate", fields, CASE) == []


def test_other_type_still_flags_uncertain():
    flags = run_checks("other", {"date_of_death": _f(DOD, "Low")}, CASE)
    assert _kinds(flags) == [("uncertain", "date_of_death")]


# --- mismatch (Requirements 8.1, 8.2, 8.5) ---


def test_different_name_produces_mismatch_flag():
    fields = _good_cert()
    fields["full_name"] = _f("Siti Binti Lain")
    assert _kinds(run_checks("death_certificate", fields, CASE)) == [("mismatch", "full_name")]


def test_name_spacing_and_case_do_not_mismatch():
    fields = _good_cert()
    fields["full_name"] = _f("  AHMAD   bin  contoh ")
    assert run_checks("death_certificate", fields, CASE) == []


def test_ic_hyphens_do_not_mismatch():
    fields = _good_cert()
    fields["ic_number"] = _f("900101010001")
    assert run_checks("ic_copy", fields, CASE) == []


def test_different_ic_digits_produce_mismatch_flag():
    fields = _good_cert()
    fields["ic_number"] = _f("900101-01-0002")
    assert _kinds(run_checks("ic_copy", fields, CASE)) == [("mismatch", "ic_number")]


def test_other_type_never_flags_mismatch():
    fields = {"full_name": _f("Siti Binti Lain"), "ic_number": _f("111111-11-1111")}
    assert run_checks("other", fields, CASE) == []


def test_date_of_death_is_never_compared_with_case():
    fields = _good_cert()
    fields["date_of_death"] = _f("1999-12-31")
    assert run_checks("death_certificate", fields, CASE) == []


# --- combined ---


def test_low_confidence_and_mismatching_field_gets_both_flags():
    fields = _good_cert()
    fields["full_name"] = _f("Siti Binti Lain", "Low")
    assert _kinds(run_checks("death_certificate", fields, CASE)) == [
        ("mismatch", "full_name"),
        ("uncertain", "full_name"),
    ]


def test_flag_messages_do_not_contain_ic_or_document_values():
    fields = _good_cert()
    fields["ic_number"] = _f("900101-01-0002", "Low")
    for flag in run_checks("ic_copy", fields, CASE):
        assert "0002" not in flag.message and "0001" not in flag.message
