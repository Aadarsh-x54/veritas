"""Text extraction from screenshots (Tesseract) and PDFs (text layer first, OCR for scanned pages)."""
from __future__ import annotations

import io

from PIL import Image, ImageOps

MAX_PDF_PAGES = 10
IMAGE_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/bmp", "image/tiff", "image/gif"}
PDF_TYPES = {"application/pdf"}


class UnsupportedFile(ValueError):
    pass


def _prep(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("L")
    if img.width < 1400:  # phone screenshots OCR better when upscaled
        scale = 1400 / img.width
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    # dark-mode screenshots: invert so text is dark on light
    hist = img.histogram()
    if sum(hist[:96]) > sum(hist[160:]):
        img = ImageOps.invert(img)
    return ImageOps.autocontrast(img)


def ocr_image(data: bytes) -> str:
    import pytesseract

    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as e:  # noqa: BLE001
        raise UnsupportedFile("The image could not be read.") from e
    return pytesseract.image_to_string(_prep(img), config="--oem 1 --psm 6").strip()


def pdf_text(data: bytes) -> str:
    import pymupdf

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:  # noqa: BLE001
        raise UnsupportedFile("The PDF could not be read.") from e
    pages = []
    for page in list(doc)[:MAX_PDF_PAGES]:
        text = page.get_text("text").strip()
        if len(text) < 30:  # scanned page: render and OCR
            pix = page.get_pixmap(dpi=300)
            text = ocr_image(pix.tobytes("png"))
        pages.append(text)
    return "\n\n".join(p for p in pages if p).strip()


def extract_text(data: bytes, content_type: str | None, filename: str = "") -> str:
    ctype = (content_type or "").lower()
    name = filename.lower()
    if ctype in PDF_TYPES or name.endswith(".pdf") or data[:5] == b"%PDF-":
        return pdf_text(data)
    if ctype in IMAGE_TYPES or name.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif")):
        return ocr_image(data)
    raise UnsupportedFile("Upload a PNG, JPG or WEBP screenshot, or a PDF.")
