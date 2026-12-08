"""Local guards for PDF and image Documents, run before any Bedrock call.

Only ExtractionFailed with `unsupported_file` or `input_too_large` leaves this
module. Library exceptions are dropped, and nothing is logged, so no file
content can reach a log or an error message.
"""

import warnings
from io import BytesIO

from PIL import Image
from pypdf import PdfReader

from app.services.extractor import ExtractionFailed

MAX_IMAGE_BYTES = 3_932_160  # 3.75 MB
MAX_IMAGE_DIMENSION = 8_000  # pixels, width or height
MAX_PDF_BYTES = 4_718_592  # 4.5 MB
MAX_PDF_PAGES = 5
IMAGE_FORMATS = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png"}  # extension -> Converse format
PIL_FORMATS = {"jpeg": "JPEG", "png": "PNG"}  # Converse format -> Pillow format


def check_pdf(content: bytes) -> None:
    """Raise ExtractionFailed unless the PDF may be sent to Bedrock."""
    if len(content) > MAX_PDF_BYTES:
        raise ExtractionFailed("input_too_large")

    try:
        reader = PdfReader(BytesIO(content))
        encrypted = reader.is_encrypted
    except Exception:
        raise ExtractionFailed("unsupported_file") from None
    if encrypted:
        raise ExtractionFailed("unsupported_file")

    try:
        page_count = len(reader.pages)
    except Exception:
        raise ExtractionFailed("unsupported_file") from None
    if page_count == 0:
        raise ExtractionFailed("unsupported_file")
    if page_count > MAX_PDF_PAGES:
        raise ExtractionFailed("input_too_large")


def check_image(content: bytes, ext: str) -> str:
    """Raise ExtractionFailed unless the image may be sent; return the Converse format."""
    if len(content) > MAX_IMAGE_BYTES:
        raise ExtractionFailed("input_too_large")

    converse_format = IMAGE_FORMATS.get(ext.lower())
    if converse_format is None:
        raise ExtractionFailed("unsupported_file")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(BytesIO(content))  # reads the header only
            image_format = img.format
            largest_side = max(img.size)
    except Exception:
        raise ExtractionFailed("unsupported_file") from None

    if image_format != PIL_FORMATS[converse_format]:
        raise ExtractionFailed("unsupported_file")
    if largest_side > MAX_IMAGE_DIMENSION:
        raise ExtractionFailed("input_too_large")

    try:
        img.verify()
    except Exception:
        raise ExtractionFailed("unsupported_file") from None

    return converse_format
