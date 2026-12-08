"""Feature: pdf-image-extraction, Property 3: Source_Text must come from the transcription

**Validates: Requirements 4.1, 4.2, 4.3, 4.5**

Pure parser test: no Bedrock call, no network. All data is fictional.
"""

import copy

from hypothesis import given, settings, strategies as st

from app.services.bedrock_extractor import (
    MAX_TRANSCRIPTION_CHARS,
    parse_response,
    parse_visual_response,
)
from app.services.extractor import ExtractionFailed
from tests.bedrock_helpers import tool_use_response

FIELD_NAMES = ("full_name", "ic_number", "date_of_death", "place_of_death")
LABELS = ("High", "Medium", "Low")
ABSENT = "XYZ"  # upper-case; transcriptions use a-h only

WORDS = st.text(alphabet="abcdefgh", min_size=1, max_size=6)
WS = st.sampled_from([" ", "  ", "\n", "\t", " \n "])

SETTINGS = settings(max_examples=100, deadline=None)


@st.composite
def transcriptions(draw):
    """1 to 50 000 chars, never blank. Mostly short; sometimes at the length limits."""
    kind = draw(st.sampled_from(["short"] * 8 + ["max", "near_max"]))
    if kind == "short":
        words = draw(st.lists(WORDS, min_size=1, max_size=12))
        return "".join(w + draw(WS) for w in words)
    n = MAX_TRANSCRIPTION_CHARS if kind == "max" else MAX_TRANSCRIPTION_CHARS - draw(st.integers(1, 5))
    return ("abcdefgh " * (n // 9 + 1))[:n]


@st.composite
def sources(draw, text):
    kind = draw(st.sampled_from(["span"] * 4 + ["empty", "blank", "absent"]))
    if kind == "empty":
        return ""
    if kind == "blank":
        return draw(st.sampled_from([" ", "\n", " \t "]))
    if kind == "absent":
        return draw(st.sampled_from([ABSENT, "a " + ABSENT]))
    words = text.split()[:200]
    i = draw(st.integers(0, len(words) - 1))
    j = draw(st.integers(i + 1, min(len(words), i + 6)))
    out = words[i]
    for w in words[i + 1 : j]:
        out += draw(WS) + w
    return out


VALID_DATES = st.dates().map(lambda d: f"{d.year:04d}-{d.month:02d}-{d.day:02d}")
BAD_DATES = st.sampled_from(["2024-02-30", "2024-13-01", "24-01-01", "2024/01/01", "not a date"])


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
    return draw(st.sampled_from([None, 5, ["x"]]))


@st.composite
def field_entries(draw, name, text):
    shape = draw(st.sampled_from(["ok"] * 8 + ["notdict", "missing_key", "extra_key"]))
    if shape == "notdict":
        return draw(st.sampled_from([None, "text", 3]))
    entry = {
        "value": draw(values(name)),
        "source_text": draw(sources(text)),
        "confidence": draw(st.sampled_from(list(LABELS) * 4 + ["high", "", None])),
    }
    if shape == "missing_key":
        del entry[draw(st.sampled_from(sorted(entry)))]
    elif shape == "extra_key":
        entry["note"] = "x"
    return entry


@st.composite
def cases(draw):
    text = draw(transcriptions())
    fields = {}
    for name in FIELD_NAMES:
        if draw(st.booleans()):
            fields[name] = draw(field_entries(name, text))
    if draw(st.integers(0, 7)) == 0:
        fields[draw(st.sampled_from(["notes", "nric"]))] = draw(field_entries("full_name", text))
    return text, fields


def outcome(fn):
    try:
        return ("ok", fn())
    except ExtractionFailed as exc:
        return ("failed", exc.reason)


# Feature: pdf-image-extraction, Property 3: Source_Text must come from the transcription
@SETTINGS
@given(cases())
def test_property_3_visual_parser_matches_parse_response(case):
    text, fields = case
    visual = outcome(lambda: parse_visual_response(tool_use_response({**copy.deepcopy(fields), "transcription": text})))
    plain = outcome(lambda: parse_response(tool_use_response(copy.deepcopy(fields)), text))
    assert visual == plain
    if visual[0] == "failed":
        assert visual[1] == "invalid_output"


# Feature: pdf-image-extraction, Property 3: Source_Text must come from the transcription
@SETTINGS
@given(
    st.sampled_from(["missing", "none", "int", "list", "dict", "empty", "blank", "too_long"]),
    st.sampled_from([" ", "\n", " \t \n"]),
)
def test_property_3_bad_transcription_is_invalid_output(kind, blank):
    fields = {"full_name": {"value": "abc", "source_text": "abc", "confidence": "High"}}
    bad = {
        "none": None,
        "int": 5,
        "list": ["abc"],
        "dict": {"a": "abc"},
        "empty": "",
        "blank": blank,
        "too_long": "abc " * (MAX_TRANSCRIPTION_CHARS // 4) + "abc d",
    }
    tool_input = dict(fields)
    if kind != "missing":
        tool_input["transcription"] = bad[kind]
    if kind == "too_long":
        assert len(bad[kind]) > MAX_TRANSCRIPTION_CHARS
    try:
        parse_visual_response(tool_use_response(tool_input))
    except ExtractionFailed as exc:
        assert exc.reason == "invalid_output"
    else:
        raise AssertionError("bad transcription was accepted")
