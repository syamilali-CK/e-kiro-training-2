"""Smoke tests for bedrock-extraction files and configuration (task 6.2).

Validates: Requirements 1.8, 2.8, 3.10, 8.1, 8.2, 8.3, 8.4.

Paths follow the existing tests: sample-data is mounted at SAMPLE_DATA_DIR
(/sample-data), the code is mounted at /app, and .env.example is not mounted in the
backend container, so that check skips when the file is not found.
All data is fictional. Only .env.example is read, never .env.
"""

import json
import os
import re
from pathlib import Path

import pytest

SAMPLE_DIR = Path(os.environ.get("SAMPLE_DATA_DIR", "/sample-data"))
APP_DIR = Path(__file__).resolve().parents[1] / "app"
BEDROCK_VARS = [
    "EXTRACTION_PROVIDER",
    "AWS_BEARER_TOKEN_BEDROCK",
    "AWS_REGION",
    "BEDROCK_MODEL_ID",
    "BEDROCK_TIMEOUT_SECONDS",
]
IC_PATTERN = re.compile(r"\b\d{6}-\d{2}-\d{4}\b")


def _env_example_lines() -> list[str]:
    root = Path(__file__).resolve().parents[2]
    candidates = [root / ".env.example", Path("/app/.env.example")]
    path = next((p for p in candidates if p.exists()), None)
    if path is None:
        pytest.skip(".env.example is not mounted in the backend container")
    return path.read_text(encoding="utf-8").splitlines()


def _env_example_values() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in _env_example_lines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _readme_case() -> tuple[str, str, str]:
    text = (SAMPLE_DIR / "README.md").read_text(encoding="utf-8")
    name = re.search(r"\|\s*Deceased name\s*\|\s*([^|]+?)\s*\|", text)
    ic = re.search(r"\|\s*Deceased IC number\s*\|\s*([^|]+?)\s*\|", text)
    dod = re.search(r"\|\s*Date of death\s*\|\s*(\d{4}-\d{2}-\d{2})", text)
    assert name and ic and dod, "case table not found in sample-data/README.md"
    return name.group(1), ic.group(1), dod.group(1)


def test_env_example_lists_five_bedrock_variables_with_mock_default():
    values = _env_example_values()
    for name in BEDROCK_VARS:
        assert name in values, f"{name} missing from .env.example"
    assert values["EXTRACTION_PROVIDER"] == "mock"


def test_env_example_has_no_real_key():
    values = _env_example_values()
    key = values["AWS_BEARER_TOKEN_BEDROCK"]
    assert "fictional" in key.lower() or "placeholder" in key.lower()
    assert not key.startswith(("ABSK", "AKIA", "ASIA"))
    assert len(key) < 60
    text = "\n".join(_env_example_lines())
    assert not re.search(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b", text)
    assert not re.search(r"\bABSK[A-Za-z0-9+/=]{20,}", text)


def test_trn_0002_files_exist():
    assert (SAMPLE_DIR / "trn-0002-death-certificate.txt").is_file()
    assert (SAMPLE_DIR / "trn-0002-expected.json").is_file()


def test_trn_0002_expected_matches_readme_case():
    name, ic, dod = _readme_case()
    data = json.loads((SAMPLE_DIR / "trn-0002-expected.json").read_text("utf-8"))
    assert data["file"] == "trn-0002-death-certificate.txt"
    assert data["document_type"] == "death_certificate"
    fields = data["fields"]
    assert fields["full_name"]["value"] == name
    assert fields["ic_number"]["value"] == ic
    assert fields["date_of_death"]["value"] == dod
    assert fields["place_of_death"]["value"] == ""
    assert data["expected_flags"] == [{"kind": "unreadable", "field": "place_of_death"}]

    document = (SAMPLE_DIR / "trn-0002-death-certificate.txt").read_text("utf-8")
    for field in fields.values():
        assert field["source_text"] in document


def test_trn_0002_uses_only_fictional_names_and_ic_numbers():
    name, ic, _ = _readme_case()
    document = (SAMPLE_DIR / "trn-0002-death-certificate.txt").read_text("utf-8")
    expected = (SAMPLE_DIR / "trn-0002-expected.json").read_text("utf-8")

    assert "fictional" in document.lower()
    for text in (document, expected):
        assert set(IC_PATTERN.findall(text)) <= {ic}
    assert name.upper() in document.upper()
    # No other personal name appears on a "Name of ..." line.
    names = re.findall(r"Name of [a-z ]+:\s*(.+)", document, flags=re.IGNORECASE)
    assert {n.strip().upper() for n in names} == {name.upper()}


def test_readme_documents_trn_0002_scenario():
    text = (SAMPLE_DIR / "README.md").read_text(encoding="utf-8")
    assert "TRN-0002" in text
    assert "trn-0002-death-certificate.txt" in text
    assert "unreadable" in text.lower()


def test_code_creates_only_bedrock_runtime_clients():
    calls: list[tuple[Path, str]] = []
    for path in APP_DIR.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"\b(?:client|resource|Session)\s*\(\s*([^,)\s]*)", text):
            calls.append((path, match.group(1)))
        assert not re.search(r"boto3\.resource\s*\(", text), path
    boto_calls = [
        (p, arg)
        for p, arg in calls
        if re.search(r"boto3", p.read_text(encoding="utf-8")) and arg
    ]
    assert boto_calls, "expected one boto3.client call"
    for path, arg in boto_calls:
        assert arg in ('"bedrock-runtime"', "'bedrock-runtime'"), f"{path.name}: {arg}"
    assert re.search(
        r"boto3\.client\(\s*[\"']bedrock-runtime[\"']",
        (APP_DIR / "services" / "bedrock_client.py").read_text(encoding="utf-8"),
    )
