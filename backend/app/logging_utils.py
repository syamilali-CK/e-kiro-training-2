"""IC masking and a log filter that redacts IC numbers and secret fields.

Request bodies are never logged anywhere in the application.
"""

import logging
import re
from typing import Any

IC_PATTERN = re.compile(r"\b\d{6}-\d{2}-\d{4}\b")
SENSITIVE_FIELDS = ("password_hash", "password", "token")
REDACTED = "[REDACTED]"

# key=value, key: value, "key": "value", 'key': 'value'
_FIELD_PATTERN = re.compile(
    r"""(?ix)
    (?P<key>["']?\b(?:%s)\b["']?)
    (?P<sep>\s*[=:]\s*)
    (?P<val>"[^"]*"|'[^']*'|[^\s,;&}\]]+)
    """
    % "|".join(SENSITIVE_FIELDS)
)


def mask_ic(ic: str) -> str:
    """'900101-14-5678' -> '******-**-5678'."""
    return IC_PATTERN.sub(lambda m: "******-**-" + m.group(0)[-4:], ic)


def redact_text(text: str) -> str:
    text = IC_PATTERN.sub(REDACTED, text)
    return _FIELD_PATTERN.sub(lambda m: f"{m['key']}{m['sep']}{REDACTED}", text)


def _redact_value(value: Any, key: str | None = None) -> Any:
    if key is not None and key.lower() in SENSITIVE_FIELDS:
        return REDACTED
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {k: _redact_value(v, k if isinstance(k, str) else None) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_redact_value(v) for v in value)
    return value


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _redact_value(record.msg) if isinstance(record.msg, str) else record.msg
        if record.args:
            record.args = _redact_value(record.args)
        # Extra attributes passed via `extra=`
        for name in SENSITIVE_FIELDS:
            if name in record.__dict__:
                record.__dict__[name] = REDACTED
        return True


def install_log_filter() -> None:
    """Attach the filter to the root logger's handlers and to the uvicorn loggers."""
    flt = RedactingFilter()
    for logger in (logging.getLogger(), logging.getLogger("uvicorn"),
                   logging.getLogger("uvicorn.access"), logging.getLogger("uvicorn.error")):
        if not any(isinstance(f, RedactingFilter) for f in logger.filters):
            logger.addFilter(flt)
        for handler in logger.handlers:
            if not any(isinstance(f, RedactingFilter) for f in handler.filters):
                handler.addFilter(flt)


_document_logger = logging.getLogger("app.documents")


def _log_document_event(event: str, document_id: Any, case_id: Any, document_type: Any) -> None:
    """Log only event type, ids and Document_Type. Never pass file names, values or IC numbers."""
    _document_logger.info(
        "event=%s document_id=%s case_id=%s document_type=%s",
        event,
        document_id if document_id is not None else "-",
        case_id,
        getattr(document_type, "value", document_type),
    )


def log_document_uploaded(document_id: Any, case_id: Any, document_type: Any) -> None:
    _log_document_event("document_uploaded", document_id, case_id, document_type)


def log_document_rejected(case_id: Any, document_type: Any) -> None:
    """Rejected uploads have no document id."""
    _log_document_event("document_rejected", None, case_id, document_type)


# Kept local (not imported from services/extractor.py) to avoid a circular import.
# Must match REASONS in services/extractor.py.
_EXTRACTION_FAILURE_REASONS = frozenset(
    {"provider_error", "timeout", "invalid_output", "unsupported_file", "input_too_large"}
)


def log_extraction_failed(document_id: Any, case_id: Any, provider: str, reason: str) -> None:
    """Log a failed extraction. Takes ids, provider name and a reason code only.

    Never pass document text, exception messages or field values. A reason outside
    the allowed set is replaced with provider_error.
    """
    if not isinstance(reason, str) or reason not in _EXTRACTION_FAILURE_REASONS:
        reason = "provider_error"
    _document_logger.info(
        "event=extraction_failed document_id=%s case_id=%s provider=%s reason=%s",
        document_id,
        case_id,
        provider,
        reason,
    )
