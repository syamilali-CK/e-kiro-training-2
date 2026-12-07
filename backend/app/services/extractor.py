"""Extractor interface and selector.

get_extractor() returns a MockExtractor or a BedrockExtractor, chosen once from
EXTRACTION_PROVIDER. Failures carry only a reason code, never document text.
"""

from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.config import get_settings
from app.services import mock_extractor
from app.services.mock_extractor import ExtractedField

EXPECTED_FILE_NAME = "expected-fields.json"

REASONS = (
    "provider_error",
    "timeout",
    "invalid_output",
    "unsupported_file",
    "input_too_large",
)


class ExtractionFailed(Exception):
    """Extraction could not produce usable fields. `reason` is one of REASONS."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Extractor(Protocol):
    provider: str  # "mock" | "bedrock"

    def extract_document(self, filename: str, content: bytes) -> list[ExtractedField]: ...


class MockExtractor:
    provider = "mock"

    def extract_document(self, filename: str, content: bytes) -> list[ExtractedField]:
        # content is ignored, as before. ExpectedFileError propagates (router maps it to 503).
        expected = mock_extractor.load_expected(
            Path(get_settings().SAMPLE_DATA_DIR) / EXPECTED_FILE_NAME
        )
        return mock_extractor.extract(filename, expected)


@lru_cache
def get_extractor() -> Extractor:
    settings = get_settings()
    if settings.EXTRACTION_PROVIDER == "bedrock":
        # Lazy import: the module must load before bedrock_extractor exists or boto3 is needed.
        from app.services.bedrock_extractor import BedrockExtractor

        return BedrockExtractor(settings)
    return MockExtractor()
