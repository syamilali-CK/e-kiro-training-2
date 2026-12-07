"""Property test for provider selection.

Feature: bedrock-extraction, Property 1: Provider selection follows the reference rule

**Validates: Requirements 1.1, 1.2, 1.3, 1.4**

Settings load from environment variables set per example. All values are fictional.
No Bedrock call is made (the harness blocks sockets and stubs the client factory).
"""

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from app.config import BEDROCK_REQUIRED, ConfigError, load_settings
from app.services import extractor as extractor_mod
from tests.bedrock_helpers import (  # noqa: F401
    FICTIONAL_MODEL_ID,
    FICTIONAL_REGION,
    FICTIONAL_TOKEN,
    bedrock_harness,
)

# A prefix that never appears in an error message, so "value not echoed" is checkable.
MARK = "QZX"

_BASE_ENV = {
    "POSTGRES_USER": "fictional_user",
    "POSTGRES_PASSWORD": "fictional_password",
    "POSTGRES_DB": "fictional_db",
    "POSTGRES_HOST": "localhost",
    "SESSION_SECRET": "fictional-session-secret",
    "FRONTEND_ORIGIN": "http://localhost:5173",
}

_text = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc"), blacklist_characters="\x00"),
    max_size=20,
)
_ws = st.sampled_from(["", " ", "  ", "\t", " \t "])

_provider = st.one_of(
    st.none(),  # unset
    st.sampled_from(["", " ", "\t", "mock", "bedrock", "MOCK", "Bedrock", "mock2", "aws"]),
    _ws.flatmap(lambda a: _ws.flatmap(lambda b: st.sampled_from(["mock", "bedrock"]).map(lambda p: a + p + b))),
    _text.map(lambda s: MARK + s),
    _text,
)


def _reference(value):
    """Reference rule: 'mock' | 'bedrock' | None (rejected)."""
    if value is None:
        return "mock"
    v = value.strip()
    if v in ("", "mock"):
        return "mock"
    if v == "bedrock":
        return "bedrock"
    return None


@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(provider=_provider)
def test_provider_selection_follows_reference_rule(
    bedrock_harness, monkeypatch, capsys, provider  # noqa: F811
):
    """Feature: bedrock-extraction, Property 1: Provider selection follows the reference rule"""
    for k, v in _BASE_ENV.items():
        monkeypatch.setenv(k, v)
    expected = _reference(provider)
    if expected == "bedrock":
        monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", FICTIONAL_TOKEN)
        monkeypatch.setenv("AWS_REGION", FICTIONAL_REGION)
        monkeypatch.setenv("BEDROCK_MODEL_ID", FICTIONAL_MODEL_ID)
    else:
        # Mock needs no AWS variable (Requirement 1.2).
        for name in BEDROCK_REQUIRED:
            monkeypatch.delenv(name, raising=False)
    bedrock_harness.use_env(provider)
    bedrock_harness.factory_calls.clear()
    capsys.readouterr()

    if expected is None:
        with pytest.raises(ConfigError) as info:
            load_settings()
        message = str(info.value)
        assert "EXTRACTION_PROVIDER" in message
        assert not (provider.startswith(MARK) and provider in message)

        # The cached accessor stops the process, non-zero, with the same message.
        with pytest.raises(SystemExit) as exit_info:
            extractor_mod.get_extractor()
        assert exit_info.value.code not in (0, None)
        err = capsys.readouterr().err
        assert "EXTRACTION_PROVIDER" in err
        assert not (provider.startswith(MARK) and provider in err)
        return

    selected = extractor_mod.get_extractor()
    assert selected.provider == expected
    assert (type(selected).__name__ == "BedrockExtractor") == (expected == "bedrock")
    # Selecting a provider never builds a client by itself.
    assert bedrock_harness.factory_calls == []
    # The choice is fixed once made (Requirement 1.1: read once at start).
    assert extractor_mod.get_extractor() is selected
