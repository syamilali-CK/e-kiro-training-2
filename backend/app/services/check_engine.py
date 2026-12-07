"""Check_Engine: pure checks on extracted document fields.

`run_checks` does no database, file or network access and does not change its inputs.
Per field, in fixed order: "missing" (excludes the others), then "mismatch" and
"uncertain" independently. Flag messages are fixed strings and never contain the IC
number, a case value or a document value.
"""

from typing import Any, Mapping, NamedTuple, Optional, Tuple

FIELD_ORDER: Tuple[str, ...] = ("full_name", "ic_number", "date_of_death")

OPTIONAL_FIELD_ORDER: Tuple[str, ...] = ("place_of_death",)

FIELD_LABELS = {
    "full_name": "full name",
    "ic_number": "IC number",
    "date_of_death": "date of death",
    "place_of_death": "place of death",
}

REQUIRED_FIELDS = {
    "death_certificate": ("full_name", "ic_number", "date_of_death"),
    "ic_copy": ("full_name", "ic_number"),
    "other": (),
}

KIND_MISSING = "missing"
KIND_UNCERTAIN = "uncertain"
KIND_MISMATCH = "mismatch"
KIND_UNREADABLE = "unreadable"

_MESSAGE_PREFIX = {
    KIND_MISSING: "Required field not found",
    KIND_MISMATCH: "Does not match the registered case",
}
UNREADABLE_MESSAGE = "Could not be read: place of death"
UNCERTAIN_MESSAGE = "Low confidence: check this value against the document"

# Fields compared with the case (never for the "other" document type).
_COMPARED = ("full_name", "ic_number")


class Flag(NamedTuple):
    kind: str
    field_name: str
    message: str


def normalise_name(s: str) -> str:
    """Trim, collapse whitespace and case-fold."""
    return " ".join(s.split()).casefold()


def normalise_ic(s: str) -> str:
    """Keep digits only."""
    return "".join(ch for ch in s if ch.isdigit())


def _message(kind: str, field_name: str) -> str:
    if kind == KIND_UNCERTAIN:
        return UNCERTAIN_MESSAGE
    if kind == KIND_UNREADABLE:
        return UNREADABLE_MESSAGE
    return f"{_MESSAGE_PREFIX[kind]}: {FIELD_LABELS[field_name]}"


def _is_mismatch(field_name: str, value: str, case: Any) -> bool:
    if field_name == "full_name":
        return normalise_name(value) != normalise_name(case.deceased_name or "")
    return normalise_ic(value) != normalise_ic(case.deceased_ic or "")


def run_checks(
    document_type: str,
    fields: Mapping[str, Tuple[Optional[str], Optional[str], Optional[str]]],
    case: Any,
) -> list[Flag]:
    """Return the Flags for one document.

    `fields` maps field name to `(value, source_text, confidence)`.
    `case` needs `deceased_name` and `deceased_ic`.
    """
    required = REQUIRED_FIELDS.get(document_type, ())
    flags: list[Flag] = []

    for name in FIELD_ORDER:
        entry = fields.get(name)
        value = ((entry[0] if entry else None) or "").strip()
        confidence = entry[2] if entry else None

        if not value:
            if name in required:
                flags.append(Flag(KIND_MISSING, name, _message(KIND_MISSING, name)))
            continue

        if (
            document_type != "other"
            and name in _COMPARED
            and _is_mismatch(name, value, case)
        ):
            flags.append(Flag(KIND_MISMATCH, name, _message(KIND_MISMATCH, name)))

        if confidence == "Low":
            flags.append(Flag(KIND_UNCERTAIN, name, _message(KIND_UNCERTAIN, name)))

    for name in OPTIONAL_FIELD_ORDER:
        entry = fields.get(name)
        value = ((entry[0] if entry else None) or "").strip()
        source = ((entry[1] if entry else None) or "").strip()
        confidence = entry[2] if entry else None

        if not value:
            if source:
                flags.append(Flag(KIND_UNREADABLE, name, _message(KIND_UNREADABLE, name)))
            continue

        if confidence == "Low":
            flags.append(Flag(KIND_UNCERTAIN, name, _message(KIND_UNCERTAIN, name)))

    return flags
