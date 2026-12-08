"""Builders for fictional PDF and image test files, made in memory with pypdf and Pillow."""

from io import BytesIO

from PIL import Image
from pypdf import PdfWriter


def make_pdf(pages: int, encrypted: bool = False) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=72, height=72)
    if encrypted:
        writer.encrypt("fictional-password")
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def make_image(fmt: str, width: int, height: int) -> bytes:
    """Return a small image saved as 'PNG' or 'JPEG'."""
    buf = BytesIO()
    Image.new("RGB", (width, height), (200, 200, 200)).save(buf, fmt)
    return buf.getvalue()
