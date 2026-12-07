"""Schema test for sample-data/expected-fields.json (document-upload, task 1.2).

Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5, 1.6
"""

import json
import re
from pathlib import Path

import pytest

from app.config import get_settings

SAMPLE_DIR = Path(get_settings().SAMPLE_DATA_DIR)
EXPECTED_PATH = SAMPLE_DIR / "expected-fields.json"

DOCUMENT_TYPES = {"death_certificate", "ic_copy", "other"}
FIELD_NAMES = {"full_name", "ic_number", "date_of_death"}
CONFIDENCE_LABELS = {"High", "Medium", "Low"}
FLAG_KINDS = {"missing", "uncertain", "mismatch"}
SUPPORTED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".txt"}
# jpg and jpeg are the same format; one of them satisfies the "each type" rule.
REQUIRED_EXTENSION_GROUPS = [{".pdf"}, {".jpg", ".jpeg"}, {".png"}, {".txt"}]

# Fictional values used by the sample data (Requirement 1.5).
FICTIONAL_NAMES = {"abdul rahman bin yusof", "ahmad faizal bin hassan"}
FICTIONAL_ICS = {"500101-14-1234", "600202-10-5678"}
IC_PATTERN = re.compile(r"\b\d{6}-\d{2}-\d{4}\b")


@pytest.fixture(scope="module")
def documents():
    assert EXPECTED_PATH.is_file(), f"missing {EXPECTED_PATH}"
    data = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and set(data) == {"documents"}
    docs = data["documents"]
    assert isinstance(docs, dict) and docs
    return docs


def test_each_entry_has_the_expected_shape(documents):
    for name, entry in documents.items():
        assert isinstance(entry, dict), name
        assert set(entry) == {"document_type", "fields", "expected_flags"}, name
        assert entry["document_type"] in DOCUMENT_TYPES, name
        assert isinstance(entry["fields"], dict), name
        for fname, f in entry["fields"].items():
            assert fname in FIELD_NAMES, (name, fname)
            assert set(f) == {"value", "source_text", "confidence"}, (name, fname)
            assert isinstance(f["value"], str), (name, fname)
            assert isinstance(f["source_text"], str), (name, fname)
            assert f["confidence"] in CONFIDENCE_LABELS, (name, fname)
        assert isinstance(entry["expected_flags"], list), name
        for flag in entry["expected_flags"]:
            assert set(flag) == {"kind", "field"}, name
            assert flag["kind"] in FLAG_KINDS, name
            assert flag["field"] in FIELD_NAMES, name


def test_entries_are_identified_by_supported_file_names(documents):
    for name in documents:
        assert Path(name).suffix.lower() in SUPPORTED_EXTENSIONS, name
        assert (SAMPLE_DIR / name).is_file(), f"no sample file for {name}"


def test_every_flag_kind_is_covered(documents):
    kinds = {f["kind"] for e in documents.values() for f in e["expected_flags"]}
    assert kinds == FLAG_KINDS


def test_at_least_one_entry_has_no_flag(documents):
    assert any(e["expected_flags"] == [] for e in documents.values())


def test_every_supported_file_type_is_present(documents):
    extensions = {Path(n).suffix.lower() for n in documents}
    for group in REQUIRED_EXTENSION_GROUPS:
        assert extensions & group, f"no sample of type {sorted(group)}"


def test_values_are_fictional_only(documents):
    for name, entry in documents.items():
        for fname, f in entry["fields"].items():
            if fname == "full_name":
                assert f["value"].casefold() in FICTIONAL_NAMES, (name, f["value"])
            if fname == "ic_number":
                assert f["value"] in FICTIONAL_ICS, (name, f["value"])
            for text in (f["value"], f["source_text"]):
                for ic in IC_PATTERN.findall(text):
                    assert ic in FICTIONAL_ICS, (name, "non-fictional IC in text")
