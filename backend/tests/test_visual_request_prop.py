"""Feature: pdf-image-extraction, Property 1: The file type picks the request

**Validates: Requirements 1.1, 1.2, 1.7, 2.2, 3.7**

No real Bedrock call: the stub records the converse arguments.
"""

from hypothesis import HealthCheck, given, settings, strategies as st

from app.services import bedrock_extractor as be
from app.services.extractor import ExtractionFailed
from tests.bedrock_helpers import (  # noqa: F401
    FICTIONAL_MODEL_ID,
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)
from tests.visual_helpers import make_image, make_pdf

# Feature: pdf-image-extraction, Property 1: The file type picks the request
SETTINGS = settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)

EXPECTED_IMAGE_FORMAT = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png"}


@st.composite
def file_names(draw, ext):
    """A name with a distinctive stem and the extension in any letter case."""
    stem = "Zq" + draw(st.text(alphabet="0123456789abcdef", min_size=8, max_size=12))
    cased = "".join(draw(st.sampled_from([c.lower(), c.upper()])) for c in ext)
    return stem + cased


@st.composite
def visual_cases(draw):
    ext = draw(st.sampled_from([".pdf", ".jpg", ".jpeg", ".png"]))
    name = draw(file_names(ext))
    if ext == ".pdf":
        content = make_pdf(draw(st.integers(1, 3)))
    else:
        fmt = "PNG" if ext == ".png" else "JPEG"
        content = make_image(fmt, draw(st.integers(1, 40)), draw(st.integers(1, 40)))
    return ext, name, content


def run(harness, name, content):
    harness.stub = StubBedrockClient(response=tool_use_response({"transcription": "fictional text"}))
    extractor = harness.use_settings(make_settings())
    try:
        extractor.extract_document(name, content)
    except ExtractionFailed:
        pass  # the answer is empty on purpose; only the request is under test
    return harness.stub.calls


@SETTINGS
@given(visual_cases())
def test_file_type_picks_the_request(bedrock_harness, case):
    ext, name, content = case
    calls = run(bedrock_harness, name, content)

    assert len(calls) == 1
    call = calls[0]
    assert call["inferenceConfig"]["maxTokens"] == 8192
    assert call["system"] == [{"text": be.VISUAL_SYSTEM_PROMPT}]

    messages = call["messages"]
    assert len(messages) == 1
    blocks = messages[0]["content"]
    assert len(blocks) == 2
    assert blocks[1] == {"text": be.VISUAL_INSTRUCTION}
    assert [k for b in blocks[:1] for k in b] == (["document"] if ext == ".pdf" else ["image"])
    if ext == ".pdf":
        assert blocks[0] == {
            "document": {"format": "pdf", "name": "uploaded-document", "source": {"bytes": content}}
        }
    else:
        assert blocks[0] == {
            "image": {"format": EXPECTED_IMAGE_FORMAT[ext], "source": {"bytes": content}}
        }

    schema = call["toolConfig"]["tools"][0]["toolSpec"]["inputSchema"]["json"]
    assert "transcription" in schema["required"]
    assert schema == be.VISUAL_TOOL_SCHEMA

    stem = name[: name.rfind(".")]
    rendered = repr({k: v for k, v in call.items()})
    assert name not in rendered and stem not in rendered and stem.lower() not in rendered.lower()


@SETTINGS
@given(
    st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=200),
    file_names(".txt"),
)
def test_txt_request_is_the_bedrock_extraction_request(bedrock_harness, text, name):
    calls = run(bedrock_harness, name, text.encode("utf-8"))

    assert len(calls) == 1
    call = calls[0]
    assert call["system"] == [{"text": be.SYSTEM_PROMPT}]
    assert call["messages"] == [
        {"role": "user", "content": [{"text": "<document>\n" + text + "\n</document>"}]}
    ]
    assert call["inferenceConfig"]["maxTokens"] == 1024
    tool_spec = call["toolConfig"]["tools"][0]["toolSpec"]
    assert tool_spec["inputSchema"]["json"] == be.TOOL_SCHEMA
    assert "transcription" not in tool_spec["inputSchema"]["json"].get("properties", {})
    assert "transcription" not in tool_spec["inputSchema"]["json"].get("required", [])
    assert call["modelId"] == FICTIONAL_MODEL_ID
