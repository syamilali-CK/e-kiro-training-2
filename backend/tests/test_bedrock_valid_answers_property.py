"""Property test for valid Bedrock model answers (bedrock-extraction, task 3.4).

Fictional data only. No Bedrock call: the stub client from bedrock_helpers answers.
"""

import datetime

from hypothesis import HealthCheck, given, settings, strategies as st

from app.services.mock_extractor import ALL_FIELD_ORDER, CONFIDENCE_LABELS, ExtractedField
from tests.bedrock_helpers import (  # noqa: F401
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)

WORD = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=8)
SPACE = st.sampled_from([" ", "  ", "\n", "\t", " \n ", "\r\n"])


def _join(words, seps):
    out = words[0]
    for w, s in zip(words[1:], seps):
        out += s + w
    return out


@st.composite
def scenario(draw):
    """Return (document_text, fields_dict, expected_list, extra_blocks)."""
    words = draw(st.lists(WORD, min_size=3, max_size=30))
    seps = draw(st.lists(SPACE, min_size=len(words), max_size=len(words)))
    text = _join(words, seps)

    names = draw(st.sets(st.sampled_from(ALL_FIELD_ORDER)))
    fields: dict = {}
    expected: dict[str, ExtractedField] = {}
    for name in names:
        confidence = draw(st.sampled_from(CONFIDENCE_LABELS))
        if draw(st.booleans()) and draw(st.booleans()):
            # Not found: empty value and empty source. Must be left out.
            blank = draw(st.sampled_from(["", " ", "\n"]))
            fields[name] = {"value": draw(st.sampled_from(["", " "])), "source_text": blank,
                            "confidence": confidence}
            continue
        i = draw(st.integers(0, len(words) - 1))
        j = draw(st.integers(i + 1, len(words)))
        src_words = words[i:j]
        src_seps = draw(st.lists(SPACE, min_size=len(src_words), max_size=len(src_words)))
        source = _join(src_words, src_seps)
        if name == "date_of_death":
            d = draw(st.dates(min_value=datetime.date(1900, 1, 1), max_value=datetime.date(2100, 12, 31)))
            value = d.isoformat()
        else:
            value = draw(st.one_of(st.just(""), st.text(alphabet="ABCDEFGH -0123456789", min_size=1, max_size=20)))
        fields[name] = {"value": value, "source_text": source, "confidence": confidence}
        expected[name] = ExtractedField(name, value, " ".join(source.split()), confidence)

    extra = draw(
        st.lists(
            st.one_of(
                st.builds(lambda t: {"text": t}, st.text(max_size=20)),
                st.just({"toolUse": {"toolUseId": "t2", "name": "other_tool", "input": {"x": 1}}}),
                st.just({"reasoningContent": {"reasoningText": {"text": "x"}}}),
            ),
            max_size=3,
        )
    )
    position = draw(st.sampled_from(["before", "after"]))
    return text, fields, [expected[n] for n in ALL_FIELD_ORDER if n in expected], extra, position


# Feature: bedrock-extraction, Property 3: Valid model answers map to the mock's shape
# **Validates: Requirements 3.5, 3.6, 4.6, 4.8**
@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(data=scenario())
def test_valid_model_answers_map_to_mock_shape(bedrock_harness, data):
    text, fields, expected, extra, position = data
    response = tool_use_response(fields)
    content = response["output"]["message"]["content"]
    response["output"]["message"]["content"] = extra + content if position == "before" else content + extra

    bedrock_harness.stub = StubBedrockClient(response=response)
    extractor = bedrock_harness.use_settings(make_settings())
    result = extractor.extract_document("fictional.txt", text.encode("utf-8"))

    assert result == expected
    assert all(isinstance(f, ExtractedField) for f in result)
    assert len(bedrock_harness.stub.calls) == 1
