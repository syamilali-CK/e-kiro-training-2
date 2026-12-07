"""Example tests for the Upload_Validator (Requirements 3.1-3.5, 13.1)."""

import io

import pytest

from app.services.upload_validator import (
    MAX_BYTES,
    MSG_EMPTY,
    MSG_SIGNATURE,
    MSG_SIZE,
    MSG_TYPE,
    UploadRejected,
    validate_upload,
)

PDF = b"%PDF-1.4\nfictional"
JPG = b"\xff\xd8\xff\xe0fictional"
PNG = b"\x89PNG\r\n\x1a\nfictional"
TXT = b"fictional plain text"


def _run(name: str, data: bytes) -> bytes:
    return validate_upload(name, io.BytesIO(data))


def _reject(name: str, data: bytes) -> UploadRejected:
    with pytest.raises(UploadRejected) as exc:
        _run(name, data)
    return exc.value


@pytest.mark.parametrize(
    "name,data",
    [
        ("a.pdf", PDF),
        ("a.jpg", JPG),
        ("a.jpeg", JPG),
        ("a.png", PNG),
        ("a.txt", TXT),
        ("A.PDF", PDF),
    ],
)
def test_supported_types_accepted(name, data):
    assert _run(name, data) == data


def test_unsupported_type_rejected():
    err = _reject("a.exe", PDF)
    assert (err.status_code, err.message) == (415, MSG_TYPE)


def test_exactly_max_bytes_accepted():
    data = PDF + b"0" * (MAX_BYTES - len(PDF))
    assert len(data) == 5242880
    assert _run("a.pdf", data) == data


def test_one_byte_over_max_rejected():
    data = PDF + b"0" * (MAX_BYTES + 1 - len(PDF))
    assert len(data) == 5242881
    err = _reject("a.pdf", data)
    assert (err.status_code, err.message) == (413, MSG_SIZE)


@pytest.mark.parametrize("name", ["a.pdf", "a.jpg", "a.png", "a.txt"])
def test_empty_file_rejected(name):
    err = _reject(name, b"")
    assert (err.status_code, err.message) == (422, MSG_EMPTY)


@pytest.mark.parametrize(
    "name,data",
    [("a.pdf", b"MZ not a pdf"), ("a.jpg", PNG), ("a.png", JPG)],
)
def test_signature_mismatch_rejected(name, data):
    err = _reject(name, data)
    assert (err.status_code, err.message) == (415, MSG_SIGNATURE)
