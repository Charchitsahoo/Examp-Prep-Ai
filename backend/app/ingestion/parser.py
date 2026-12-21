"""Page-by-page text extraction with OCR fallback."""

import logging
from dataclasses import dataclass, field

import numpy as np
import pymupdf

from ..config import get_settings
from .layout import Block, reading_order
from .ocr import ocr_blocks, release, trim
from .pdf_lock import PDF_LOCK

log = logging.getLogger(__name__)

MIN_TEXT_CHARS = 30
OCR_DPI = 150
LOW_MEMORY_OCR_DPI = 130
MAX_OCR_PIXELS = 3000  # longest side; bounds memory for oversized pages


@dataclass
class ParsedPage:
    number: int
    text: str
    ocr_used: bool = False


@dataclass
class ParsedDocument:
    pages: list[ParsedPage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _needs_ocr(text: str, has_graphics: bool) -> bool:
    visible = "".join(text.split())
    garbled = bool(visible) and visible.count("\ufffd") / len(visible) > 0.1
    return garbled or (len(visible) < MIN_TEXT_CHARS and has_graphics)


def _render(page: pymupdf.Page) -> np.ndarray:
    longest = max(page.rect.width, page.rect.height)
    dpi = LOW_MEMORY_OCR_DPI if get_settings().low_memory else OCR_DPI
    zoom = min(dpi / 72, MAX_OCR_PIXELS / longest)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csRGB, alpha=False)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3).copy()


def _read_page(pdf: pymupdf.Document, index: int) -> tuple[str, np.ndarray | None]:
    """Return the page's text layer and, if that is inadequate, an image to OCR."""
    page = pdf[index]
    blocks = [Block(*b[:5]) for b in page.get_text("blocks") if b[6] == 0]
    if page.rotation:
        blocks = [Block(*(pymupdf.Rect(b[:4]) * page.rotation_matrix), b.text) for b in blocks]
    text = reading_order(blocks, page.rect.width)
    has_graphics = bool(page.get_images()) or bool(page.get_drawings())
    return text, _render(page) if _needs_ocr(text, has_graphics) else None


def parse_pdf(content: bytes, max_ocr_pages: int) -> ParsedDocument:
    """Parse a whole PDF. A page that fails is reported in warnings, not dropped."""
    result = ParsedDocument()
    with PDF_LOCK:
        pdf = pymupdf.open(stream=content, filetype="pdf")
        page_count = pdf.page_count
    ocr_count, skipped, failed = 0, [], []
    try:
        for index in range(page_count):
            number = index + 1
            parsed = ParsedPage(number, "")
            try:
                with PDF_LOCK:
                    parsed.text, image = _read_page(pdf, index)
                if image is not None:
                    if ocr_count >= max_ocr_pages:
                        skipped.append(number)
                    else:
                        ocr_count += 1
                        # OCR runs outside the lock so uploads are not blocked by it.
                        blocks = ocr_blocks(image)
                        recognised = reading_order(blocks, image.shape[1])
                        image = None
                        trim()
                        if len(recognised) > len(parsed.text):
                            parsed.text, parsed.ocr_used = recognised, True
            except Exception:
                log.exception("page %d could not be read", number)
                failed.append(number)
            result.pages.append(parsed)
    finally:
        with PDF_LOCK:
            pdf.close()
        if ocr_count:
            release()

    if failed:
        result.warnings.append(f"Could not read page(s) {', '.join(map(str, failed))}.")
    if skipped and max_ocr_pages == 0:
        result.warnings.append(
            f"Scanned pages are not read on this server; {len(skipped)} page(s) were skipped."
        )
    elif skipped:
        result.warnings.append(
            f"OCR limit of {max_ocr_pages} pages reached; {len(skipped)} page(s) were skipped."
        )
    return result
