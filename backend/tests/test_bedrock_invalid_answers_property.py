"""Property test: invalid Bedrock model answers are rejected.

Uses the stub client only. No real Bedrock call, no network. All data is fictional.
"""

import re

from hypothesis import HealthCheck, given, settings, strategies as st

from app.services.extractor import ExtractionFailed
from tests.bedrock_helpers import (  # noqa: F401
    StubBedrockClient,
    bedrock_harness,
    make_settings,
    tool_use_response,
)

FIELD_NAMES = ("full_name", "ic_number", "date_of_death", "place_of_death")
LABELS = ("High", "Medium", "Low")

WORDS = st.text(alphabet="abcdefgh", min_size=1, max_size=6)
WS = st.sampled_from([" ", "  ", "\n", "\t", " \n "])

ABSENT = "XYZ"  # upper-case, never in a document (documents use a-h only)


@st.composite
def documents(draw):
    words = draw(st.lists(WORDS, min_size=1, max_size=12))
    seps = [draw(WS) for _ in words]
    return "".join(w + s for w, s in zip(words, seps))


@st.composite
def sources(draw, text):
    """A Source_Text: empty, whitespace only, absent, or a word span from the text."""
    kind = draw(st.sampled_from(["span", "span", "span", "empty", "blank", "absent"]))
    if kind == "empty":
        return ""
    if kind == "blank":
        return draw(st.sampled_from([" ", "\n", " \t "]))
    if kind == "absent":
        return draw(st.sampled_from([ABSENT, "a " + ABSENT]))
    words = text.split()
    i = draw(st.integers(0, len(words) - 1))
    j = draw(st.integers(i + 1, len(words)))
    span = words[i:j]
    out = span[0]
    for w in span[1:]:
        out += draw(WS) + w
    return out


VALID_DATES = st.dates().map(lambda d: f"{d.year:04d}-{d.month:02d}-{d.day:02d}")
BAD_DATES = st.sampled_from(
    ["2024-02-30", "2024-13-01", "2023-02-29", "24-01-01", "2024/01/01",
     "20240101", " 2024-01-01", "2024-01-01 ", "2024-1-1", "not a date", "0000-01-01"]
)


@st.composite
def values(draw, name):
    kinds = ["text", "empty", "blank", "nonstr"]
    if name == "date_of_death":
        kinds += ["gooddate", "gooddate", "baddate"]
    kind = draw(st.sampled_from(kinds))
    if kind == "text":
        return draw(WORDS)
    if kind == "empty":
        return ""
    if kind == "blank":
        return " "
    if kind == "gooddate":
        return draw(VALID_DATES)
    if kind == "baddate":
        return draw(BAD_DATES)
    return draw(st.sampled_from([None, 5, ["x"], {"a": 1}]))


@st.composite
def field_entries(draw, name, text):
    shape = draw(st.sampled_from(["ok"] * 8 + ["notdict", "missing_key", "extra_key"]))
    if shape == "notdict":
        return draw(st.sampled_from([None, "text", 3, ["x"]]))
    entry = {
        "value": draw(values(name)),
        "source_text": draw(sources(text)),
        "confidence": draw(st.sampled_from(list(LABELS) * 4 + ["high", "", "Certain", None, 1])),
    }
    if draw(st.integers(0, 9)) == 0:
        entry["source_text"] = draw(st.sampled_from([None, 7, ["x"]]))
    if shape == "missing_key":
        del entry[draw(st.sampled_from(sorted(entry)))]
    elif shape == "extra_key":
        entry["note"] = "x"
    return entry


@st.composite
def cases(draw):
    text = draw(documents())
    fields = {}
    for name in FIELD_NAMES:
        if draw(st.booleans()):
            fields[name] = draw(field_entries(name, text))
    if draw(st.integers(0, 7)) == 0:
        fields[draw(st.sampled_from(["notes", "nric", "place"]))] = draw(field_entries("full_name", text))
    tool_input = fields
    if draw(st.integers(0, 15)) == 0:
        tool_input = draw(st.sampled_from([None, [], "text", 4]))
    stop = draw(st.sampled_from(["tool_use"] * 9 + ["end_turn", "max_tokens", None]))
    tool_name = draw(st.sampled_from(["report_fields"] * 9 + ["other_tool"]))
    with_tool = draw(st.integers(0, 15)) != 0
    extra_before = draw(st.booleans())
    return text, tool_input, stop, tool_name, with_tool, extra_before


def build_response(tool_input, stop, tool_name, with_tool, extra_before):
    content = []
    if extra_before:
        content.append({"text": "thinking about it"})
    if with_tool:
        content.append({"toolUse": {"toolUseId": "t1", "name": tool_name, "input": tool_input}})
    response = {"output": {"message": {"role": "assistant", "content": content}}}
    if stop is not None:
        response["stopReason"] = stop
    return response


def _is_str(x):
    return isinstance(x, str)


def _blank(s):
    return re.fullmatch(r"\s*", s) is not None


def _real_date(s):
    m = re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})", s)
    if not m:
        return False
    y, mo, d = (int(g) for g in m.groups())
    if y < 1 or not 1 <= mo <= 12:
        return False
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    days = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1]
    return 1 <= d <= days


def reference_accepts(text, tool_input, stop, tool_name, with_tool) -> bool:
    """Independent statement of the design's accept rule (Property 4)."""
    if stop != "tool_use" or not with_tool or tool_name != "report_fields":
        return False
    if not isinstance(tool_input, dict):
        return False
    if any(k not in FIELD_NAMES for k in tool_input):
        return False
    folded = re.sub(r"\s+", " ", text).strip()
    for entry in tool_input.values():
        if not isinstance(entry, dict) or set(entry) != {"value", "source_text", "confidence"}:
            return False
        v, s, c = entry["value"], entry["source_text"], entry["confidence"]
        if not (_is_str(v) and _is_str(s) and _is_str(c) and c in LABELS):
            return False
        if _blank(v) and _blank(s):
            continue
        if _blank(s):
            return False
        if re.sub(r"\s+", " ", s).strip() not in folded:
            return False
    date = tool_input.get("date_of_death")
    if date is not None:
        v, s = date["value"], date["source_text"]
        if not (_blank(v) and _blank(s)) and not _blank(v) and not _real_date(v):
            return False
    return True


def test_reference_rule_sanity():
    text = "full name  a\nb"
    ok = {"full_name": {"value": "a", "source_text": "name a  b", "confidence": "High"}}
    assert reference_accepts(text, ok, "tool_use", "report_fields", True)
    bad = {"full_name": {"value": "a", "source_text": ABSENT, "confidence": "High"}}
    assert not reference_accepts(text, bad, "tool_use", "report_fields", True)


# Feature: bedrock-extraction, Property 4: Invalid model answers are rejected
# Validates: Requirements 3.7, 4.1, 4.2, 4.3, 4.4, 4.7
@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(cases())
def test_property_4_invalid_model_answers_are_rejected(bedrock_harness, case):
    text, tool_input, stop, tool_name, with_tool, extra_before = case
    response = build_response(tool_input, stop, tool_name, with_tool, extra_before)
    bedrock_harness.stub = StubBedrockClient(response=response)
    extractor = bedrock_harness.use_settings(make_settings())

    expected_ok = reference_accepts(text, tool_input, stop, tool_name, with_tool)
    try:
        result = extractor.extract_document("doc.txt", text.encode("utf-8"))
    except ExtractionFailed as exc:
        assert not expected_ok, "answer satisfied the reference rule but was rejected"
        assert exc.reason == "invalid_output"
    else:
        assert expected_ok, "answer violated the reference rule but was accepted"
        assert isinstance(result, list)
    assert len(bedrock_harness.stub.calls) == 1
