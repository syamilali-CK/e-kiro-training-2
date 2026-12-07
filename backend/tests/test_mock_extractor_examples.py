"""Example tests for the Mock_Extractor (fictional data only).

Requirements: 4.1, 4.2, 4.3, 4.4, 7.4, 13.5
"""

import json
import socket

import pytest

from app.services.mock_extractor import (
    ExpectedFileError,
    ExtractedField,
    extract,
    load_expected,
)

KNOWN = "sample-death-cert.pdf"


def _write(tmp_path, data):
    path = tmp_path / "expected-fields.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _valid():
    return {
        "documents": {
            KNOWN: {
                "fields": {
                    # Deliberately out of order to check the fixed output order.
                    "date_of_death": {
                        "value": "2024-01-15",
                        "source_text": "Died on 15 Jan 2024",
                        "confidence": "Low",
                    },
                    "full_name": {
                        "value": "Ahmad Contoh bin Fiktif",
                        "source_text": "Name: AHMAD CONTOH BIN FIKTIF",
                        "confidence": "High",
                    },
                    "ic_number": {
                        "value": "000000-00-0000",
                        "source_text": "IC 000000-00-0000",
                        "confidence": "Medium",
                    },
                }
            }
        }
    }


def test_known_file_returns_fields_in_fixed_order(tmp_path):
    expected = load_expected(_write(tmp_path, _valid()))
    fields = extract(KNOWN, expected)
    assert [f.field_name for f in fields] == ["full_name", "ic_number", "date_of_death"]
    assert all(isinstance(f, ExtractedField) for f in fields)
    assert fields[0] == ExtractedField(
        "full_name", "Ahmad Contoh bin Fiktif", "Name: AHMAD CONTOH BIN FIKTIF", "High"
    )
    assert fields[2].confidence == "Low"


def test_unknown_file_returns_empty_list(tmp_path):
    expected = load_expected(_write(tmp_path, _valid()))
    assert extract("not-in-file.pdf", expected) == []


def test_missing_file_raises(tmp_path):
    with pytest.raises(ExpectedFileError):
        load_expected(tmp_path / "absent.json")


def test_invalid_json_raises(tmp_path):
    path = tmp_path / "expected-fields.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ExpectedFileError):
        load_expected(path)


def test_bad_confidence_label_raises_without_leaking_values(tmp_path):
    data = _valid()
    data["documents"][KNOWN]["fields"]["full_name"]["confidence"] = "Certain"
    with pytest.raises(ExpectedFileError) as exc:
        load_expected(_write(tmp_path, data))
    assert "000000-00-0000" not in str(exc.value)


def test_extract_opens_no_socket(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("socket opened")

    monkeypatch.setattr(socket, "socket", boom)
    expected = load_expected(_write(tmp_path, _valid()))
    assert len(extract(KNOWN, expected)) == 3
    assert extract("other.pdf", expected) == []
