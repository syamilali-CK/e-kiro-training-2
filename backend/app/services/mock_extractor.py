"""Mock_Extractor: looks up extracted fields by file name in expected-fields.json.

It imports no HTTP or AI library, opens no socket and only reads a local JSON file.
It never decides or approves a case and never calculates shares. Error messages name
the problem but never include document values or IC numbers.
"""

import json
from pathlib import Path
from typing import Any, NamedTuple, Optional, Union

FIELD_ORDER = ("full_name", "ic_number", "date_of_death")
ALL_FIELD_ORDER = FIELD_ORDER + ("place_of_death",)
CONFIDENCE_LABELS = ("High", "Medium", "Low")


class ExpectedFileError(Exception):
    """The expected-fields file is missing, unreadable or invalid."""


class ExtractedField(NamedTuple):
    field_name: str
    value: Optional[str]
    source_text: Optional[str]
    confidence: str


def load_expected(path: Union[str, Path]) -> dict:
    """Read and validate expected-fields.json. Raises ExpectedFileError."""
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ExpectedFileError("The expected fields file was not found.") from None
    except (OSError, UnicodeDecodeError):
        raise ExpectedFileError("The expected fields file could not be read.") from None

    try:
        data = json.loads(raw)
    except ValueError:
        raise ExpectedFileError("The expected fields file is not valid JSON.") from None

    if not isinstance(data, dict) or not isinstance(data.get("documents"), dict):
        raise ExpectedFileError(
            "The expected fields file has no 'documents' object."
        )

    for entry in data["documents"].values():
        fields = entry.get("fields") if isinstance(entry, dict) else None
        if not isinstance(fields, dict):
            raise ExpectedFileError(
                "The expected fields file has a document entry without a 'fields' object."
            )
        for name, field in fields.items():
            if name not in ALL_FIELD_ORDER:
                raise ExpectedFileError(
                    f"The expected fields file has an unknown field name: {name!s:.40}"
                )
            if not isinstance(field, dict) or field.get("confidence") not in CONFIDENCE_LABELS:
                raise ExpectedFileError(
                    f"The expected fields file has an invalid confidence label for field: {name}"
                )
    return data


def extract(filename: str, expected: dict) -> list[ExtractedField]:
    """Return the entry's fields in fixed order, or [] when the name has no entry."""
    entry: Any = expected.get("documents", {}).get(filename)
    if not isinstance(entry, dict):
        return []
    fields = entry.get("fields", {})
    result: list[ExtractedField] = []
    for name in ALL_FIELD_ORDER:
        field = fields.get(name)
        if field is None:
            continue
        result.append(
            ExtractedField(
                name,
                field.get("value"),
                field.get("source_text"),
                field["confidence"],
            )
        )
    return result
