"""Generate the fictional TRN-0003 and TRN-0004 training samples.

Usage: python -m app.tools.generate_trn_samples <output-dir>

Uses Pillow only, Pillow's built-in font and fixed fictional text. It reads
no file and uses no photo, scan or template of a real document.
"""

import argparse
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

MARKER = "FICTIONAL - TRAINING ONLY"

TRN_0003_FILE = "trn-0003-death-certificate-scan.pdf"
TRN_0004_FILE = "trn-0004-ic-copy-photo.png"

TRN_0003_SIZE = (1240, 1754)
TRN_0004_SIZE = (1012, 638)

SMUDGE_SEED = 3
PDF_RESOLUTION = 150

# (text, is_smudged_value_line) for TRN-0003. The place-of-death line is split
# into a label and a value; only the value is covered.
TRN_0003_TITLE = "CERTIFICATE OF DEATH"
TRN_0003_LINES = [
    "Name of deceased: ABDUL RAHMAN BIN YUSOF",
    "IC No: 500101-14-1234",
    "Date of death: 14 March 2026",
]
TRN_0003_PLACE_LABEL = "Place of death:"
TRN_0003_PLACE_VALUE = "Hospital Fiktif Shah Alam"

TRN_0004_TITLE = "IDENTITY CARD (SPECIMEN)"
TRN_0004_LINES = [
    "Name: ABDUL RAHMAN BIN YUSOF",
    "IC No: 500101-14-1234",
]

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
BORDER = (200, 200, 200)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=size)


def _canvas(size: tuple[int, int]) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", size, WHITE)
    draw = ImageDraw.Draw(img)
    draw.rectangle((10, 10, size[0] - 11, size[1] - 11), outline=BORDER, width=3)
    return img, draw


def make_trn_0003() -> Image.Image:
    """Death certificate page with a smudged place-of-death value."""
    img, draw = _canvas(TRN_0003_SIZE)
    left = 100
    draw.text((left, 80), MARKER, fill=BLACK, font=_font(40))
    draw.text((left, 220), TRN_0003_TITLE, fill=BLACK, font=_font(64))

    body = _font(44)
    y = 420
    for line in TRN_0003_LINES:
        draw.text((left, y), line, fill=BLACK, font=body)
        y += 120

    # Place of death: label first, value after it, then the smudge over the value.
    draw.text((left, y), TRN_0003_PLACE_LABEL, fill=BLACK, font=body)
    label_right = left + int(draw.textlength(TRN_0003_PLACE_LABEL + " ", font=body)) + 24  # gap keeps the label clear of the smudge
    draw.text((label_right, y), TRN_0003_PLACE_VALUE, fill=BLACK, font=body)
    value_box = draw.textbbox((label_right, y), TRN_0003_PLACE_VALUE, font=body)
    _smudge(draw, value_box)
    return img


def _smudge(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int]) -> None:
    """Cover box with overlapping dark-grey ellipses (fixed seed, repeatable)."""
    rng = random.Random(SMUDGE_SEED)
    x0, y0, x1, y1 = box
    pad = 12
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    width, height = x1 - x0, y1 - y0
    # Full-box ellipse first, so no glyph edge survives, then random blobs.
    draw.rounded_rectangle((x0, y0, x1, y1), radius=height // 2, fill=(70, 70, 70))
    for _ in range(40):
        ew = rng.randint(width // 6, width // 3)
        eh = rng.randint(height // 2, height)
        cx = rng.randint(x0 + ew // 2, x1 - ew // 2)
        cy = rng.randint(y0 + eh // 2, y1 - eh // 2)
        shade = rng.randint(50, 100)
        draw.ellipse(
            (cx - ew // 2, cy - eh // 2, cx + ew // 2, cy + eh // 2),
            fill=(shade, shade, shade),
        )
    # Rectangle strips close the box corners the ellipses leave open.
    mid = (y0 + y1) // 2
    draw.rectangle((x0 + width // 8, mid - height // 4, x1 - width // 8, mid + height // 4), fill=(75, 75, 75))


def make_trn_0004() -> Image.Image:
    """IC copy card with a clear name and IC number."""
    img, draw = _canvas(TRN_0004_SIZE)
    left = 60
    draw.text((left, 40), MARKER, fill=BLACK, font=_font(30))
    draw.text((left, 130), TRN_0004_TITLE, fill=BLACK, font=_font(44))
    body = _font(36)
    y = 270
    for line in TRN_0004_LINES:
        draw.text((left, y), line, fill=BLACK, font=body)
        y += 90
    return img


def generate(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / TRN_0003_FILE
    png_path = out_dir / TRN_0004_FILE
    # Saving a plain image as PDF embeds it as a page image: no text layer.
    make_trn_0003().save(pdf_path, "PDF", resolution=PDF_RESOLUTION)
    make_trn_0004().save(png_path, "PNG")
    return [pdf_path, png_path]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate fictional TRN-0003 and TRN-0004 samples.")
    parser.add_argument("output_dir", type=Path, help="directory to write the two sample files into")
    args = parser.parse_args(argv)
    for path in generate(args.output_dir):
        print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
