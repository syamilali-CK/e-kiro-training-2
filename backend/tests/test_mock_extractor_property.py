"""Property test for the mock extractor (fictional generated data only)."""

import json
import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from app.services.mock_extractor import (
    CONFIDENCE_LABELS,
    FIELD_ORDER,
    ExtractedField,
    extract,
    load_expected,
)

_text = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd"), max_codepoint=0x24F),
    min_size=1,
    max_size=20,
)

_field = st.fixed_dictionaries(
    {"confidence": st.sampled_from(CONFIDENCE_LABELS)},
    optional={
        "value": st.one_of(st.none(), _text),
        "source_text": st.one_of(st.none(), _text),
    },
)

_entry = st.dictionaries(
    st.sampled_from(FIELD_ORDER), _field, max_size=len(FIELD_ORDER)
).map(lambda fields: {"fields": fields})

_documents = st.dictionaries(_text.map(lambda s: f"fake_{s}.pdf"), _entry, max_size=5)


# Feature: document-upload, Property 5: The mock extractor returns the entry for the file name, deterministically
# **Validates: Requirements 4.1, 4.3, 4.7**
@settings(max_examples=100, deadline=None)
@given(documents=_documents, other_name=_text.map(lambda s: f"other_{s}.pdf"), data=st.data())
def test_extract_returns_entry_for_file_name_deterministically(documents, other_name, data):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "expected-fields.json"
        path.write_text(json.dumps({"documents": documents}), encoding="utf-8")
        expected = load_expected(path)

    names = list(documents) + [other_name]
    filename = data.draw(st.sampled_from(names))

    result = extract(filename, expected)

    if filename in documents:
        fields = documents[filename]["fields"]
        want = [
            ExtractedField(
                n, fields[n].get("value"), fields[n].get("source_text"), fields[n]["confidence"]
            )
            for n in FIELD_ORDER
            if n in fields
        ]
    else:
        want = []

    assert result == want
    assert extract(filename, expected) == result
