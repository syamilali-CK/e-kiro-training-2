"""Property-based test: upload validation matches the reference rule (Requirements 3.1, 3.2, 3.5)."""
import io

from hypothesis import given, settings, strategies as st

from app.services.upload_validator import (
    MAX_BYTES,
    MSG_EMPTY,
    MSG_SIGNATURE,
    MSG_SIZE,
    MSG_TYPE,
    UploadRejected,
    validate_upload,
)

SIGS = {
    ".pdf": b"%PDF-",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
}
SUPPORTED = [".pdf", ".jpg", ".jpeg", ".png", ".txt"]
UNSUPPORTED = [".exe", ".gif", ".doc", ".pdf.exe", ".tx", ".jpgg", "", ".", ".PDFX"]


def _mixed_case(ext: str):
    return st.tuples(*[st.sampled_from([c.lower(), c.upper()]) for c in ext]).map("".join)


stems = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00/\\"),
    min_size=0,
    max_size=20,
)
extensions = st.one_of(
    st.sampled_from(SUPPORTED).flatmap(_mixed_case),
    st.sampled_from(UNSUPPORTED),
)


@st.composite
def contents(draw, ext: str):
    sig = SIGS.get(ext.lower(), b"")
    kind = draw(st.sampled_from(["small", "signed", "empty", "boundary"]))
    if kind == "empty":
        return b""
    if kind == "small":
        return draw(st.binary(max_size=64))
    if kind == "signed":
        return sig + draw(st.binary(max_size=64))
    # Boundary sizes around the limit, with a valid signature when one is needed.
    size = draw(st.sampled_from([MAX_BYTES - 1, MAX_BYTES, MAX_BYTES + 1]))
    return (sig + b"\x00" * size)[:size] if len(sig) <= size else b"\x00" * size


def reference(ext: str, content: bytes):
    """Independent statement of the rule: first failing check decides."""
    if ext.lower() not in SUPPORTED:
        return 415, MSG_TYPE
    if len(content) > MAX_BYTES:
        return 413, MSG_SIZE
    if len(content) == 0:
        return 422, MSG_EMPTY
    sig = SIGS.get(ext.lower())
    if sig is not None and not content.startswith(sig):
        return 415, MSG_SIGNATURE
    return None


# Feature: document-upload, Property 1: Upload validation matches the reference rule
# **Validates: Requirements 3.1, 3.2, 3.5**
@settings(max_examples=100, deadline=None)
@given(data=st.data(), stem=stems, ext=extensions)
def test_upload_validation_matches_reference(data, stem, ext):
    content = data.draw(contents(ext))
    filename = stem + ext
    expected = reference(ext, content)
    try:
        result = validate_upload(filename, io.BytesIO(content))
    except UploadRejected as exc:
        assert expected == (exc.status_code, exc.message)
    else:
        assert expected is None
        assert result == content
