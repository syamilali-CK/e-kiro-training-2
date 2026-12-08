"""Smoke tests for the fictional TRN-0003 and TRN-0004 samples.

Inside the backend container the sample data is mounted read-only at
/sample-data (docker-compose.yml: ./sample-data:/sample-data:ro).

Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5
"""

import ast
import json
import os
import re
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader

from app.services import visual_guards
from app.tools import generate_trn_samples as generator

SAMPLE_DIR = Path(os.environ.get("SAMPLE_DATA_DIR", "/sample-data"))
README_NAME = "Abdul Rahman bin Yusof"
README_IC = "500101-14-1234"

PDF_FILE = SAMPLE_DIR / "trn-0003-death-certificate-scan.pdf"
PNG_FILE = SAMPLE_DIR / "trn-0004-ic-copy-photo.png"
PDF_EXPECTED = SAMPLE_DIR / "trn-0003-expected.json"
PNG_EXPECTED = SAMPLE_DIR / "trn-0004-expected.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text("utf-8"))


def test_sample_files_exist_and_open():
    for path in (PDF_FILE, PNG_FILE, PDF_EXPECTED, PNG_EXPECTED):
        assert path.is_file(), path.name
    PdfReader(str(PDF_FILE))
    with Image.open(PNG_FILE) as img:
        img.verify()


def test_trn_0003_is_one_page_without_text_layer():
    reader = PdfReader(str(PDF_FILE))
    assert len(reader.pages) == 1
    assert reader.pages[0].extract_text().strip() == ""


def test_trn_0004_is_png():
    assert PNG_FILE.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    with Image.open(PNG_FILE) as img:
        assert img.format == "PNG"


def test_samples_pass_visual_guards():
    visual_guards.check_pdf(PDF_FILE.read_bytes())
    assert visual_guards.check_image(PNG_FILE.read_bytes(), ".png") == "png"


@pytest.mark.parametrize(
    "path,flags",
    [(PDF_EXPECTED, [{"kind": "unreadable", "field": "place_of_death"}]), (PNG_EXPECTED, [])],
    ids=["trn-0003", "trn-0004"],
)
def test_expected_files_match_readme_and_flags(path, flags):
    data = _load(path)
    assert data["fields"]["full_name"]["value"] == README_NAME
    assert data["fields"]["ic_number"]["value"] == README_IC
    assert data["expected_flags"] == flags


def test_generator_marker_and_no_outside_paths():
    source = Path(generator.__file__).read_text("utf-8")
    assert "FICTIONAL - TRAINING ONLY" in source

    tree = ast.parse(source)
    literals = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    absolute = re.compile(r"^(/|~|[A-Za-z]:[\\/]|\\\\)|\.\.[\\/]")
    for text in literals:
        if text.startswith("FICTIONAL") or "\n" in text:
            continue
        assert not absolute.search(text), "path outside the repository"

    called = {
        n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
    }
    assert not called & {"read_text", "read_bytes", "open", "getenv"}
