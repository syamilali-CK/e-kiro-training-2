"""Feature: pdf-image-extraction, Property 2: Guards stop the call

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5**

The extractor's visual branch is not built yet (task 2.2), so the guards are
tested directly. The "stub receives no call" part is covered in later tasks.
Limits are patched small so no example builds a multi-MB file. The real
limits get a few targeted examples at the end.
"""

from unittest import mock

import pytest
from hypothesis import given, settings, strategies as st

from app.services import visual_guards
from app.services.extractor import ExtractionFailed
from tests.visual_helpers import make_image, make_pdf

SETTINGS = settings(max_examples=100, deadline=None)

PIL_BY_EXT = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}
TEST_MAX_DIMENSION = 32


def outcome(fn, *args):
    try:
        fn(*args)
    except ExtractionFailed as exc:
        return exc.reason if hasattr(exc, "reason") else str(exc.args[0])
    return None


# ---------------------------------------------------------------- PDFs


@st.composite
def pdf_cases(draw):
    kind = draw(st.sampled_from(["valid", "valid", "valid", "garbage"]))
    pages = draw(st.integers(1, 7))
    encrypted = draw(st.booleans())
    max_bytes = draw(st.sampled_from([1_000, 1_500, 10**6]))
    if kind == "garbage":
        content = b"%PDF-1.4\n" + draw(st.binary(max_size=40))
        return dict(content=content, pages=None, encrypted=False, max_bytes=max_bytes)
    return dict(content=make_pdf(pages, encrypted), pages=pages, encrypted=encrypted, max_bytes=max_bytes)


def expected_pdf(case, max_bytes):
    """Reference rule, written from the requirements and not from the guard code."""
    if len(case["content"]) > max_bytes:
        return "input_too_large"
    if case["pages"] is None or case["encrypted"]:
        return "unsupported_file"
    if case["pages"] > 5:
        return "input_too_large"
    return None


@SETTINGS
@given(pdf_cases())
def test_pdf_guard_matches_reference(case):
    with mock.patch.object(visual_guards, "MAX_PDF_BYTES", case["max_bytes"]):
        assert outcome(visual_guards.check_pdf, case["content"]) == expected_pdf(case, case["max_bytes"])


# ---------------------------------------------------------------- images


@st.composite
def image_cases(draw):
    real_fmt = draw(st.sampled_from(["PNG", "JPEG"]))
    ext = draw(st.sampled_from([".jpg", ".jpeg", ".png"]))
    width = draw(st.integers(1, 64))
    height = draw(st.integers(1, 64))
    max_bytes = draw(st.sampled_from([150, 300, 10**6]))
    damage = draw(st.sampled_from(["none", "none", "none", "header", "png_body"]))
    content = make_image(real_fmt, width, height)
    if damage == "header":
        content = content[:6]
    elif damage == "png_body" and real_fmt == "PNG":
        content = content[:-20]  # drops the IEND chunk and part of the last data chunk
    else:
        damage = "none" if damage == "png_body" else damage
    return dict(
        content=content, ext=ext, real_fmt=real_fmt, width=width, height=height,
        damage=damage, max_bytes=max_bytes,
    )


def expected_image(case, max_bytes, max_dim):
    """Reference rule, in the order the requirements list the checks."""
    if len(case["content"]) > max_bytes:
        return "input_too_large"
    if case["damage"] == "header":
        return "unsupported_file"
    if case["real_fmt"] != PIL_BY_EXT[case["ext"]]:
        return "unsupported_file"
    if max(case["width"], case["height"]) > max_dim:
        return "input_too_large"
    if case["damage"] == "png_body":
        return "unsupported_file"
    return None


@SETTINGS
@given(image_cases())
def test_image_guard_matches_reference(case):
    with mock.patch.object(visual_guards, "MAX_IMAGE_BYTES", case["max_bytes"]), \
         mock.patch.object(visual_guards, "MAX_IMAGE_DIMENSION", TEST_MAX_DIMENSION):
        reason = outcome(visual_guards.check_image, case["content"], case["ext"])
    assert reason == expected_image(case, case["max_bytes"], TEST_MAX_DIMENSION)


@SETTINGS
@given(image_cases())
def test_accepted_image_returns_converse_format(case):
    with mock.patch.object(visual_guards, "MAX_IMAGE_BYTES", case["max_bytes"]), \
         mock.patch.object(visual_guards, "MAX_IMAGE_DIMENSION", TEST_MAX_DIMENSION):
        if expected_image(case, case["max_bytes"], TEST_MAX_DIMENSION) is None:
            assert visual_guards.check_image(case["content"], case["ext"]) == case["real_fmt"].lower()


# ---------------------------------------------------------------- real limits, targeted


def test_image_over_real_byte_limit():
    content = b"\x00" * (visual_guards.MAX_IMAGE_BYTES + 1)
    assert outcome(visual_guards.check_image, content, ".png") == "input_too_large"


def test_pdf_over_real_byte_limit():
    content = b"\x00" * (visual_guards.MAX_PDF_BYTES + 1)
    assert outcome(visual_guards.check_pdf, content) == "input_too_large"


@pytest.mark.parametrize(
    "width,height,expected",
    [(8000, 1, None), (1, 8000, None), (8001, 1, "input_too_large"), (1, 8001, "input_too_large")],
)
def test_image_real_dimension_limit(width, height, expected):
    content = make_image("PNG", width, height)  # flat colour, so only a few KB
    assert outcome(visual_guards.check_image, content, ".png") == expected


def test_pdf_real_page_limit():
    assert outcome(visual_guards.check_pdf, make_pdf(5)) is None
    assert outcome(visual_guards.check_pdf, make_pdf(6)) == "input_too_large"
