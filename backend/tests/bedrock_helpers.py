"""Shared helpers for the bedrock-extraction tests. Nothing here calls Bedrock.

Usage in a test module::

    from tests.bedrock_helpers import StubBedrockClient, bedrock_harness, make_settings, tool_use_response  # noqa: F401

    def test_something(bedrock_harness):
        bedrock_harness.stub = StubBedrockClient(response=tool_use_response({...}))
        extractor = bedrock_harness.use_settings(make_settings())
        extractor.extract_document("a.txt", b"fictional text")
        assert len(bedrock_harness.stub.calls) == 1

(Import the fixture name `bedrock_harness` so pytest can find it in your module.)

API
---
StubBedrockClient(response=None, error=None)
    Test double for the boto3 `bedrock-runtime` client. `converse(**kwargs)` records the
    keyword arguments in `.calls`, then raises `error` if given, else returns `response`.

tool_use_response(fields)
    Builds a Converse-shaped response whose `report_fields` tool input is `fields`
    (a dict keyed by field name, each value a dict with value/source_text/confidence).

make_settings(**overrides)
    Builds a `Settings` for the bedrock provider from explicit fictional values. The real
    process environment is not changed.

bedrock_harness (fixture)
    - replaces `bedrock_client.make_bedrock_client` with a factory that records the settings
      it receives in `.factory_calls` and returns `.stub` (assign a new stub at any time)
    - clears the `get_extractor` and `get_settings` caches before and after the test
    - patches `socket.socket` to raise, so any real connection fails the test
    - `.use_settings(settings)` makes `get_extractor()` use `settings` and returns a fresh
      extractor
    - `.use_env(provider, **extra)` sets or removes EXTRACTION_PROVIDER in the environment
      (None removes it) and clears the caches, so settings load from the environment
    - `.real_make_bedrock_client` is the original factory, for tests of client configuration
"""

import socket

import pytest

from app.config import Settings
from app.services import bedrock_client, extractor as extractor_mod

# Fictional placeholders. Never a real key, region or model ID.
FICTIONAL_TOKEN = "fictional-placeholder-not-a-real-key"
FICTIONAL_REGION = "xx-test-1"
FICTIONAL_MODEL_ID = "fictional.model-id-v1:0"

AWS_ENV_NAMES = ("AWS_BEARER_TOKEN_BEDROCK", "AWS_REGION", "BEDROCK_MODEL_ID")


class StubBedrockClient:
    """Records converse(**kwargs) calls and returns a canned response or raises an error."""

    def __init__(self, response=None, error: BaseException | None = None) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict] = []

    def converse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


def tool_use_response(fields: dict) -> dict:
    """A Converse response in which the model called report_fields with `fields`."""
    return {
        "stopReason": "tool_use",
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "toolUse": {
                            "toolUseId": "tool-1",
                            "name": "report_fields",
                            "input": fields,
                        }
                    }
                ],
            }
        },
    }


def make_settings(**overrides) -> Settings:
    """Settings for the bedrock provider from explicit fictional values."""
    values = {
        "EXTRACTION_PROVIDER": "bedrock",
        "AWS_BEARER_TOKEN_BEDROCK": FICTIONAL_TOKEN,
        "AWS_REGION": FICTIONAL_REGION,
        "BEDROCK_MODEL_ID": FICTIONAL_MODEL_ID,
        "BEDROCK_TIMEOUT_SECONDS": 30,
    }
    values.update(overrides)
    return Settings(**values)


def _clear_caches() -> None:
    from app.config import get_settings

    get_settings.cache_clear()
    extractor_mod.get_extractor.cache_clear()


class BedrockHarness:
    def __init__(self, monkeypatch, real_factory) -> None:
        self._mp = monkeypatch
        self.stub = StubBedrockClient()
        self.factory_calls: list[Settings] = []
        self.real_make_bedrock_client = real_factory

    def _factory(self, settings):
        self.factory_calls.append(settings)
        return self.stub

    def use_settings(self, settings: Settings):
        """Make get_extractor() build from `settings`; return the new extractor."""
        self._mp.setattr(extractor_mod, "get_settings", lambda: settings)
        extractor_mod.get_extractor.cache_clear()
        return extractor_mod.get_extractor()

    def use_env(self, provider: str | None) -> None:
        """Set (or remove, with None) EXTRACTION_PROVIDER and reload settings from the environment."""
        if provider is None:
            self._mp.delenv("EXTRACTION_PROVIDER", raising=False)
        else:
            self._mp.setenv("EXTRACTION_PROVIDER", provider)
        _clear_caches()


@pytest.fixture
def bedrock_harness(monkeypatch):
    real_factory = bedrock_client.make_bedrock_client
    harness = BedrockHarness(monkeypatch, real_factory)
    monkeypatch.setattr(bedrock_client, "make_bedrock_client", harness._factory)

    def _blocked(*args, **kwargs):
        raise RuntimeError("network access is blocked in bedrock tests")

    monkeypatch.setattr(socket, "socket", _blocked)
    _clear_caches()
    try:
        yield harness
    finally:
        monkeypatch.undo()  # restore env, get_settings and socket before clearing caches
        _clear_caches()
