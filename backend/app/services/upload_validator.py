"""Upload_Validator: file type, size, empty and signature checks. No parsing, no storage."""

from typing import BinaryIO

MAX_BYTES = 5 * 1024 * 1024

ALLOWED_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png", ".txt")

SIGNATURES: dict[str, bytes] = {
    ".pdf": b"%PDF-",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
}

MSG_TYPE = "Unsupported file type. Allowed types: PDF, JPG, PNG, TXT."
MSG_SIZE = "File is too large. The limit is 5 MB."
MSG_EMPTY = "The file is empty."
MSG_SIGNATURE = "The file content does not match its type."


class UploadRejected(Exception):
    """Raised when a file fails validation. Carries the HTTP status and message."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _extension(filename: str) -> str:
    # Treat both separators as path breaks so only the final component is inspected.
    name = filename.replace("\\", "/")
    base = name.rsplit("/", 1)[-1]
    # Text after the last dot, so a name like ".pdf" counts as a PDF.
    if "." not in base:
        return ""
    return "." + base.rsplit(".", 1)[1].lower()


def validate_upload(filename: str, stream: BinaryIO) -> bytes:
    """Validate an upload and return its content.

    Order: type (no body read), size, empty, signature. Reads at most MAX_BYTES + 1 bytes.
    """
    ext = _extension(filename or "")
    if ext not in ALLOWED_EXTENSIONS:
        raise UploadRejected(415, MSG_TYPE)

    content = stream.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise UploadRejected(413, MSG_SIZE)
    if len(content) == 0:
        raise UploadRejected(422, MSG_EMPTY)

    signature = SIGNATURES.get(ext)
    if signature is not None and not content.startswith(signature):
        raise UploadRejected(415, MSG_SIGNATURE)

    return content
