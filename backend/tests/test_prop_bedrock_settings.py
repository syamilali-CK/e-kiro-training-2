"""Property test for Bedrock settings validation.

Feature: bedrock-extraction, Property 2: Bedrock settings validation names exactly what is wrong

**Validates: Requirements 2.2, 2.3, 2.4**

Settings are built from environment variables set with a MonkeyPatch context.
All values are fictional markers. No Bedrock call is made.
"""

import re

import pytest
from hypothesis import given, settings, strategies as st

from app.config import BEDROCK_REQUIRED, ConfigError, load_settings

# A prefix that never appears in any error message, so "value not echoed" is checkable.
MARK = "QZX"

_text = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs", "Cc"), blacklist_characters="\x00"
    ),
    max_size=20,
)
_marked = _text.map(lambda s: MARK + s)

# A required Bedrock variable: unset, empty/whitespace, or a marked non-blank value.
_blank = st.sampled_from([None, "", " ", "   ", "\t"])
_required_value = st.one_of(_blank, _marked)

_valid_timeout = st.one_of(
    st.none(),  # unset -> default 30
    st.integers(min_value=1, max_value=120).map(str),
    st.integers(min_value=1, max_value=120).map(lambda n: f" {n} "),
    st.integers(min_value=1, max_value=120).map(lambda n: f"{n:04d}"),
)
_invalid_timeout = st.one_of(
    st.sampled_from(
        ["", " ", "0", "121", "-1", "+5", "1.5", "30.0", "1e1", "1000000", "0x10", "٣٠"]
    ),
    st.integers(min_value=121, max_value=10**9).map(str),
    st.integers(min_value=-(10**6), max_value=0).map(str),
    _marked,
)

_BASE_ENV = {
    "POSTGRES_USER": "fictional_user",
    "POSTGRES_PASSWORD": "fictional_password",
    "POSTGRES_DB": "fictional_db",
    "POSTGRES_HOST": "localhost",
    "SESSION_SECRET": "fictional-session-secret",
    "FRONTEND_ORIGIN": "http://localhost:5173",
}
_CLEARED = (
    "EXTRACTION_PROVIDER",
    "BEDROCK_TIMEOUT_SECONDS",
    *BEDROCK_REQUIRED,
)


def _is_blank(v) -> bool:
    return v is None or not v.strip()


def _timeout_ok(v) -> bool:
    if v is None:
        return True
    return re.fullmatch(r"[0-9]{1,6}", v.strip()) is not None and 1 <= int(v.strip()) <= 120


def _load(env: dict, timeout):
    with pytest.MonkeyPatch.context() as mp:
        for k, v in _BASE_ENV.items():
            mp.setenv(k, v)
        for k in _CLEARED:
            mp.delenv(k, raising=False)
        mp.setenv("EXTRACTION_PROVIDER", "bedrock")
        for k, v in env.items():
            if v is not None:
                mp.setenv(k, v)
        if timeout is not None:
            mp.setenv("BEDROCK_TIMEOUT_SECONDS", timeout)
        return load_settings()


def _leaked(message: str, values) -> bool:
    return any(v and v.startswith(MARK) and v in message for v in values)


@settings(max_examples=100, deadline=None)
@given(
    token=_required_value,
    region=_required_value,
    model=_required_value,
    timeout=_valid_timeout,
)
def test_missing_variables_are_named_exactly(token, region, model, timeout):
    """Feature: bedrock-extraction, Property 2: Bedrock settings validation names exactly what is wrong"""
    env = {
        "AWS_BEARER_TOKEN_BEDROCK": token,
        "AWS_REGION": region,
        "BEDROCK_MODEL_ID": model,
    }
    missing = [n for n in BEDROCK_REQUIRED if _is_blank(env[n])]
    values = [token, region, model, timeout]

    if missing:
        with pytest.raises(ConfigError) as info:
            _load(env, timeout)
        message = str(info.value)
        for name in BEDROCK_REQUIRED:
            assert (name in message) == (name in missing)
        assert "BEDROCK_TIMEOUT_SECONDS" not in message
        assert not _leaked(message, values)
    else:
        loaded = _load(env, timeout)
        assert loaded.EXTRACTION_PROVIDER == "bedrock"
        assert loaded.BEDROCK_TIMEOUT_SECONDS == (
            30 if timeout is None else int(timeout.strip())
        )


@settings(max_examples=100, deadline=None)
@given(
    token=_marked,
    region=_marked,
    model=_marked,
    timeout=st.one_of(_valid_timeout, _invalid_timeout),
)
def test_timeout_accepted_only_for_whole_numbers_1_to_120(
    token, region, model, timeout
):
    """Feature: bedrock-extraction, Property 2: Bedrock settings validation names exactly what is wrong"""
    # Marked values contain non-whitespace text, so no required variable is missing.
    env = {
        "AWS_BEARER_TOKEN_BEDROCK": token,
        "AWS_REGION": region,
        "BEDROCK_MODEL_ID": model,
    }
    if _timeout_ok(timeout):
        loaded = _load(env, timeout)
        assert loaded.BEDROCK_TIMEOUT_SECONDS == (
            30 if timeout is None else int(timeout.strip())
        )
    else:
        with pytest.raises(ConfigError) as info:
            _load(env, timeout)
        message = str(info.value)
        assert "BEDROCK_TIMEOUT_SECONDS" in message
        for name in BEDROCK_REQUIRED:
            assert name not in message
        assert not _leaked(message, [token, region, model, timeout])
