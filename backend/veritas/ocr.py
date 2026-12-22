"""Text extraction from screenshots (Tesseract) and PDFs (text layer first, OCR for scanned pages)."""
from __future__ import annotations

import io

import os

from PIL import Image, ImageOps

MAX_PDF_PAGES = 10
MAX_PIXELS = 40_000_000          # ~ a 6300 x 6300 image; larger is refused (decompression bombs)
OCR_TIMEOUT = int(os.environ.get("VERITAS_OCR_TIMEOUT", "30"))
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
IMAGE_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/bmp", "image/tiff", "image/gif"}
PDF_TYPES = {"application/pdf"}


class UnsupportedFile(ValueError):
    pass


class OcrUnavailable(RuntimeError):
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
        if img.width * img.height > MAX_PIXELS:
            raise UnsupportedFile("That image is too large. Please send a normal screenshot.")
        img.load()
    except UnsupportedFile:
        raise
    except Image.DecompressionBombError as e:
        raise UnsupportedFile("That image is too large. Please send a normal screenshot.") from e
    except Exception as e:  # noqa: BLE001
        raise UnsupportedFile("The image could not be read.") from e
    if getattr(img, "n_frames", 1) > 1:
        img.seek(0)  # animated GIF / multi-page TIFF: read the first frame
    prepped = _prep(img)
    try:
        # psm 6 (a block of text) suits chat and email screenshots; fall back to automatic layout
        text = pytesseract.image_to_string(prepped, config="--oem 1 --psm 6", timeout=OCR_TIMEOUT).strip()
        if len(text) < 20:
            text = pytesseract.image_to_string(prepped, config="--oem 1 --psm 3", timeout=OCR_TIMEOUT).strip()
    except pytesseract.TesseractNotFoundError as e:
        raise OcrUnavailable("Reading screenshots needs Tesseract OCR, which is not installed on this server.") from e
    except RuntimeError as e:  # pytesseract raises RuntimeError on timeout
        raise UnsupportedFile("Reading that image took too long. Try a smaller screenshot or paste the text.") from e
    return text


def pdf_text(data: bytes) -> str:
    import pymupdf

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:  # noqa: BLE001
        raise UnsupportedFile("The PDF could not be read.") from e
    if doc.needs_pass:
        raise UnsupportedFile("This PDF is password-protected. Remove the password or paste the text instead.")
    pages = []
    for page in list(doc)[:MAX_PDF_PAGES]:
        text = page.get_text("text").strip()
        if len(text) < 30:  # scanned page: render and OCR
            pix = page.get_pixmap(dpi=200 if page.rect.width * page.rect.height > 1_000_000 else 300)
            text = ocr_image(pix.tobytes("png"))
        pages.append(text)
    return "\n\n".join(p for p in pages if p).strip()


def extract_text(data: bytes, content_type: str | None, filename: str = "") -> str:
    ctype = (content_type or "").lower()
    name = filename.lower()
    if ctype in PDF_TYPES or name.endswith(".pdf") or data[:5] == b"%PDF-":
        return pdf_text(data)
    if (ctype in IMAGE_TYPES or name.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"))
            or data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff" or data[8:12] == b"WEBP"):
        return ocr_image(data)
    raise UnsupportedFile("Upload a PNG, JPG or WEBP screenshot, or a PDF.")
