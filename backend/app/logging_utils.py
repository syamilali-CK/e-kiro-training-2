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
