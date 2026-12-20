"""Optional OCR path.

The project works without any system dependency: the default extractor reads
the PDF text layer.  If the user also wants to try a scanned invoice, this
module rasterises the page and sends it to Tesseract, but only when both
``pytesseract`` and the Arabic traineddata are installed.  Every entry point
here fails soft so the caller can report "OCR not available" instead of
crashing.
"""

from __future__ import annotations

from pathlib import Path

import pdfplumber

from .normalize import clean
from .pdf_layer import TextLine

DEFAULT_LANG = "ara"


def tesseract_status(lang: str = DEFAULT_LANG) -> dict[str, object]:
    """Report whether the optional OCR stack is usable."""
    try:
        import pytesseract
    except ImportError:
        return {
            "available": False,
            "reason": "pytesseract is not installed (pip install pytesseract)",
            "langs": [],
        }
    try:
        version = str(pytesseract.get_tesseract_version())
        langs = list(pytesseract.get_languages(config=""))
    except Exception as error:  # pragma: no cover - depends on the machine
        return {"available": False, "reason": f"tesseract binary not usable: {error}", "langs": []}
    if lang not in langs:
        return {
            "available": False,
            "reason": f"tesseract is installed but the '{lang}' language data is missing",
            "langs": langs,
            "version": version,
        }
    return {"available": True, "reason": "ok", "langs": langs, "version": version}


def render_page_png(pdf_path: str, out_path: str | Path, dpi: int = 200, page_index: int = 0) -> Path:
    """Rasterise one PDF page to PNG (used by the OCR path and by the docs)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with pdfplumber.open(pdf_path) as pdf:
        image = pdf.pages[page_index].to_image(resolution=dpi).original
    image.save(out_path)
    return out_path


def ocr_lines(
    pdf_path: str, dpi: int = 300, lang: str = DEFAULT_LANG, page_index: int = 0
) -> list[TextLine]:
    """Run Tesseract on a rendered page and return the recognised lines."""
    status = tesseract_status(lang)
    if not status["available"]:
        raise RuntimeError(f"OCR unavailable: {status['reason']}")

    import pytesseract  # imported here so the module stays optional

    with pdfplumber.open(pdf_path) as pdf:
        image = pdf.pages[page_index].to_image(resolution=dpi).original
    raw_text = pytesseract.image_to_string(image, lang=lang, config="--psm 6")
    lines: list[TextLine] = []
    for index, raw_line in enumerate(raw_text.splitlines()):
        text = clean(raw_line)
        if text:
            lines.append(TextLine(top=float(index), segments=[text]))
    return lines
