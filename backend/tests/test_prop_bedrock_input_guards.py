"""Property test for the Bedrock_Extractor input guards. Fictional data only; no Bedrock call.

Feature: bedrock-extraction, Property 5: Input guards stop the call
"""

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from app.services.extractor import ExtractionFailed
from tests.bedrock_helpers import (  # noqa: F401
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)

PBT_SETTINGS = settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)

_stem = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789-_", min_size=1, max_size=12)
_text = st.text(alphabet="abcdefghij klmn\n", max_size=200)

# Extensions that do not end in ".txt" in any letter case.
_bad_ext = st.sampled_from([".pdf", ".png", ".jpg", ".docx", ".json", ".txt.pdf", ".tx", ".text", ""])

def _is_invalid_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


# Bytes that can never be valid UTF-8 (0xFF, 0xFE, lone continuation bytes), mixed with ASCII.
_invalid_utf8 = st.tuples(
    st.binary(max_size=50),
    st.sampled_from([b"\xff", b"\xfe", b"\x80", b"\xc3\x28", b"\xe2\x82"]),
    st.binary(max_size=50),
).map(lambda t: t[0].replace(b"\xff", b"a") + t[1] + b"(" + t[2].replace(b"\xff", b"a")).filter(
    _is_invalid_utf8
)


def _extract(harness, filename: str, content: bytes):
    harness.stub = StubBedrockClient(response=tool_use_response({}))
    extractor = harness.use_settings(make_settings())
    with pytest.raises(ExtractionFailed) as exc_info:
        extractor.extract_document(filename, content)
    assert harness.stub.calls == []
    return exc_info.value


def _reason(exc: ExtractionFailed) -> str:
    return getattr(exc, "reason", None) or str(exc.args[0] if exc.args else "")


# Feature: bedrock-extraction, Property 5: Input guards stop the call
# **Validates: Requirements 5.4, 5.5**
@PBT_SETTINGS
@given(stem=_stem, ext=_bad_ext, text=_text)
def test_non_txt_filename_stops_the_call(bedrock_harness, stem, ext, text):
    exc = _extract(bedrock_harness, stem + ext, text.encode("utf-8"))
    assert _reason(exc) == "unsupported_file"


# Feature: bedrock-extraction, Property 5: Input guards stop the call
# **Validates: Requirements 5.4, 5.5**
@PBT_SETTINGS
@given(stem=_stem, content=_invalid_utf8)
def test_invalid_utf8_stops_the_call(bedrock_harness, stem, content):
    with pytest.raises(UnicodeDecodeError):
        content.decode("utf-8")
    exc = _extract(bedrock_harness, stem + ".txt", content)
    assert _reason(exc) == "unsupported_file"


# Feature: bedrock-extraction, Property 5: Input guards stop the call
# **Validates: Requirements 5.4, 5.5**
@PBT_SETTINGS
@given(
    stem=_stem,
    length=st.integers(min_value=50_001, max_value=52_000),
    ch=st.sampled_from(["a", "b", " ", "\u00e9", "\u4e2d"]),
)
def test_over_50000_characters_stops_the_call(bedrock_harness, stem, length, ch):
    exc = _extract(bedrock_harness, stem + ".txt", (ch * length).encode("utf-8"))
    assert _reason(exc) == "input_too_large"
