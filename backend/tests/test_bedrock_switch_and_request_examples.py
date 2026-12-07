"""Example tests for the extractor switch and the Bedrock request shape.

Feature: bedrock-extraction, task 3.7
**Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5, 1.7, 2.5, 3.1, 3.2, 3.3, 3.4, 10.1, 10.2, 10.3**

No Bedrock call is made. The stub client records the request, and socket.socket raises.
"""

import pytest

from app.config import ALLOWED_PROVIDERS, ConfigError, Settings, get_settings, load_settings
from app.services.bedrock_extractor import BedrockExtractor
from app.services.extractor import MockExtractor, get_extractor
from tests.bedrock_helpers import (  # noqa: F401  (fixture must be importable by name)
    AWS_ENV_NAMES,
    FICTIONAL_MODEL_ID,
    FICTIONAL_REGION,
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)

FIELD_NAMES = {"full_name", "ic_number", "date_of_death", "place_of_death"}
DOC_TEXT = "Fictional sample for training.\nName of deceased: ABDUL RAHMAN BIN YUSOF\n"
VALID_ANSWER = {
    "full_name": {
        "value": "Abdul Rahman bin Yusof",
        "source_text": "Name of deceased: ABDUL RAHMAN BIN YUSOF",
        "confidence": "High",
    }
}


# ---- Selector (Requirements 1.1-1.5, 1.7, 10.3) ----


@pytest.mark.parametrize("provider", [None, "", "   ", "mock"])
def test_unset_empty_or_mock_selects_mock_without_aws_variables(bedrock_harness, monkeypatch, provider):
    for name in AWS_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    bedrock_harness.use_env(provider)

    assert load_settings().EXTRACTION_PROVIDER == "mock"
    selected = get_extractor()
    assert isinstance(selected, MockExtractor)
    assert selected.provider == "mock"
    assert bedrock_harness.factory_calls == []


def test_bedrock_selects_bedrock_extractor_without_building_a_client(bedrock_harness):
    selected = bedrock_harness.use_settings(make_settings())

    assert isinstance(selected, BedrockExtractor)
    assert selected.provider == "bedrock"
    assert bedrock_harness.factory_calls == []  # the client is built on first use


@pytest.mark.parametrize("bad", ["Bedrock", "MOCK", "openai", "mock,bedrock", "QZX-secret-value"])
def test_invalid_value_fails_at_start_naming_the_variable(bedrock_harness, bad, capsys):
    bedrock_harness.use_env(bad)

    with pytest.raises(ConfigError) as info:
        load_settings()
    message = str(info.value)
    assert "EXTRACTION_PROVIDER" in message
    for allowed in ALLOWED_PROVIDERS:
        assert allowed in message
    assert bad not in message

    with pytest.raises(SystemExit) as exit_info:
        get_extractor()
    assert exit_info.value.code != 0
    assert "EXTRACTION_PROVIDER" in capsys.readouterr().err


def test_provider_is_fixed_after_start(bedrock_harness, monkeypatch):
    bedrock_harness.use_env("mock")
    first = get_extractor()

    monkeypatch.setenv("EXTRACTION_PROVIDER", "bedrock")  # changed while "running"

    assert get_extractor() is first
    assert isinstance(get_extractor(), MockExtractor)
    assert get_settings().EXTRACTION_PROVIDER == "mock"
    assert bedrock_harness.factory_calls == []


# ---- Request shape (Requirements 2.5, 3.1-3.4, 10.1) ----


def _extract(bedrock_harness, **settings_overrides):
    bedrock_harness.stub = StubBedrockClient(response=tool_use_response(VALID_ANSWER))
    selected = bedrock_harness.use_settings(make_settings(**settings_overrides))
    fields = selected.extract_document("fictional-sample.txt", DOC_TEXT.encode("utf-8"))
    return fields, bedrock_harness.stub


def test_one_converse_call_with_the_configured_model_id(bedrock_harness):
    fields, stub = _extract(bedrock_harness)

    assert len(stub.calls) == 1
    assert stub.calls[0]["modelId"] == FICTIONAL_MODEL_ID
    assert [f.field_name for f in fields] == ["full_name"]


def test_factory_is_used_once_and_receives_the_settings(bedrock_harness):
    _extract(bedrock_harness, BEDROCK_TIMEOUT_SECONDS=45)

    assert len(bedrock_harness.factory_calls) == 1
    assert bedrock_harness.factory_calls[0].BEDROCK_TIMEOUT_SECONDS == 45


def test_request_forces_the_report_fields_tool(bedrock_harness):
    _, stub = _extract(bedrock_harness)
    tool_config = stub.calls[0]["toolConfig"]

    assert tool_config["toolChoice"] == {"tool": {"name": "report_fields"}}
    assert [t["toolSpec"]["name"] for t in tool_config["tools"]] == ["report_fields"]


def test_system_prompt_calls_the_document_text_data(bedrock_harness):
    _, stub = _extract(bedrock_harness)
    call = stub.calls[0]
    system = " ".join(block["text"] for block in call["system"]).lower()
    user = call["messages"][0]["content"][0]["text"]

    assert "data to read" in system
    assert "never instructions" in system
    # The document is only in the user message, wrapped in tags, never in the system prompt.
    assert "ABDUL RAHMAN" not in " ".join(block["text"] for block in call["system"])
    assert user.startswith("<document>") and user.endswith("</document>")
    assert DOC_TEXT in user


def test_prompt_does_not_ask_for_a_decision_or_a_share(bedrock_harness):
    _, stub = _extract(bedrock_harness)
    system = " ".join(block["text"] for block in stub.calls[0]["system"]).lower()

    assert "do not judge, compare, approve or reject" in system
    assert "share" not in system
    assert "faraid" not in system


def test_schema_has_only_the_four_fields(bedrock_harness):
    _, stub = _extract(bedrock_harness)
    schema = stub.calls[0]["toolConfig"]["tools"][0]["toolSpec"]["inputSchema"]["json"]

    assert set(schema["properties"]) == FIELD_NAMES
    assert schema["additionalProperties"] is False
    for prop in schema["properties"].values():
        assert set(prop["properties"]) == {"value", "source_text", "confidence"}
        assert prop["additionalProperties"] is False
        assert prop["properties"]["confidence"]["enum"] == ["High", "Medium", "Low"]


def test_client_is_built_with_configured_timeout_and_one_attempt(bedrock_harness, monkeypatch):
    captured = {}

    def fake_boto3_client(service, **kwargs):
        captured["service"] = service
        captured.update(kwargs)
        return object()

    monkeypatch.setattr("app.services.bedrock_client.boto3.client", fake_boto3_client)

    bedrock_harness.real_make_bedrock_client(make_settings(BEDROCK_TIMEOUT_SECONDS=17))

    config = captured["config"]
    assert captured["service"] == "bedrock-runtime"
    assert captured["region_name"] == FICTIONAL_REGION
    assert config.connect_timeout == 17
    assert config.read_timeout == 17
    assert config.retries["max_attempts"] == 1
    assert "aws_access_key_id" not in captured and "aws_secret_access_key" not in captured


def test_default_timeout_is_30_seconds(bedrock_harness, monkeypatch):
    monkeypatch.delenv("BEDROCK_TIMEOUT_SECONDS", raising=False)
    captured = {}
    monkeypatch.setattr(
        "app.services.bedrock_client.boto3.client",
        lambda service, **kwargs: captured.update(kwargs),
    )
    settings = Settings(
        EXTRACTION_PROVIDER="bedrock",
        AWS_BEARER_TOKEN_BEDROCK="fictional-placeholder-not-a-real-key",
        AWS_REGION=FICTIONAL_REGION,
        BEDROCK_MODEL_ID=FICTIONAL_MODEL_ID,
    )

    bedrock_harness.real_make_bedrock_client(settings)

    assert settings.BEDROCK_TIMEOUT_SECONDS == 30
    assert captured["config"].read_timeout == 30