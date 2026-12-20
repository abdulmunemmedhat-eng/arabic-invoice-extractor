"""Optional OCR path.

The project works without any system dependency: the default extractor reads
the PDF text layer.  If the user also wants to try a scanned invoice, this
module rasterises the page and sends it to Tesseract, but only when both
``pytesseract`` and the Arabic traineddata are installed.  Every entry point
here fails soft so the caller can report "OCR not available" instead of
crashing.

Two things happen to the rasterised page before Tesseract sees it:

* ``preprocess="none"`` sends the page as rendered.  ``"otsu"``,
  ``"lines"``, ``"band"`` and ``"band+lines"`` binarise it first (see
  :func:`preprocess_image`); they need ``opencv-python-headless`` and are off
  by default because the text-layer path is the supported one.
* the recognised line is split back into *segments* at the field labels
  (:func:`split_ocr_segments`).  Tesseract reads a whole row of the page as one
  line, so ``اسم العميل: مؤسسة السلام للمقاولات طريقة السداد: شيك بنكي`` arrives
  as a single string and the value parser would swallow the next block.  The
  text-layer path gets this from the word coordinates; here the labels are used
  instead.
"""

from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

from .fields import (
    CUSTOMER_LABELS,
    DATE_LABELS,
    INVOICE_NUMBER_LABELS,
    TAX_ID_LABELS,
    VENDOR_LABELS,
)
from .normalize import clean
from .pdf_layer import TextLine

DEFAULT_LANG = "ara"

#: Labels that start a new visual block on a row of the page.
SEGMENT_LABELS = (
    INVOICE_NUMBER_LABELS
    + DATE_LABELS
    + VENDOR_LABELS
    + TAX_ID_LABELS
    + CUSTOMER_LABELS
    + ("الهاتف", "العملة", "طريقة السداد", "شروط السداد", "تاريخ الاستحقاق")
)

_SEGMENT_RE = re.compile(
    "|".join(re.escape(label).replace(r"\ ", r"\s*") for label in sorted(SEGMENT_LABELS, key=len, reverse=True))
)

#: Named preprocessing pipelines for :func:`preprocess_image`.
PREPROCESS_MODES = ("none", "gray", "otsu", "lines", "band", "band+lines")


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
    missing = [part for part in lang.split("+") if part not in langs]
    if missing:
        return {
            "available": False,
            "reason": f"tesseract is installed but the language data is missing: {', '.join(missing)}",
            "langs": langs,
            "version": version,
        }
    return {"available": True, "reason": "ok", "langs": langs, "version": version}


# --------------------------------------------------------------------------- #
# image preprocessing
# --------------------------------------------------------------------------- #
def _cv2():
    try:
        import cv2
    except ImportError as error:  # pragma: no cover - depends on the machine
        raise RuntimeError(
            "image preprocessing needs opencv-python-headless (pip install opencv-python-headless)"
        ) from error
    return cv2


def _invert_dark_bands(gray, cv2):
    """Flip regions painted light-on-dark (a coloured header or total band).

    Tesseract expects dark text on a light background.  A page that prints the
    invoice total as white on a dark green bar therefore reads as noise.  The
    local background is estimated with a median filter; wherever it is dark the
    pixels are inverted, so every region ends up dark-on-light.
    """
    import numpy as np

    height, width = gray.shape
    kernel = max(31, (width // 40) | 1)
    background = cv2.medianBlur(gray, min(kernel, 199))
    return np.where(background < 110, 255 - gray, gray).astype("uint8")


def _remove_rules(gray, cv2):
    """Erase long horizontal and vertical rules (table grid, band edges)."""
    import numpy as np

    binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    height, width = binary.shape
    horizontal = cv2.getStructuringElement(cv2.MORPH_RECT, (max(20, width // 25), 1))
    vertical = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, height // 25)))
    mask = cv2.add(
        cv2.morphologyEx(binary, cv2.MORPH_OPEN, horizontal),
        cv2.morphologyEx(binary, cv2.MORPH_OPEN, vertical),
    )
    mask = cv2.dilate(mask, np.ones((3, 3), "uint8"), 1)
    out = gray.copy()
    out[mask > 0] = 255
    return out


def preprocess_image(image, mode: str = "none"):
    """Return ``image`` prepared for Tesseract according to ``mode``."""
    if mode not in PREPROCESS_MODES:
        raise ValueError(f"unknown preprocessing mode {mode!r}; choose from {', '.join(PREPROCESS_MODES)}")
    if mode == "none":
        return image
    cv2 = _cv2()
    import numpy as np

    gray = np.array(image.convert("L"))
    if mode == "gray":
        return image.convert("L")
    if mode in ("band", "band+lines"):
        gray = _invert_dark_bands(gray, cv2)
    if mode in ("lines", "band+lines"):
        gray = _remove_rules(gray, cv2)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    from PIL import Image

    return Image.fromarray(binary)


# --------------------------------------------------------------------------- #
# text repair and segment split
# --------------------------------------------------------------------------- #
def split_ocr_segments(line: str) -> list[str]:
    """Split one OCR line into visual blocks at the field labels.

    ``اسم البائع: مؤسسة وادي النيل للطباعة رقم الفاتورة: 1001`` becomes two
    segments, so the vendor parser does not take the invoice number as part of
    the vendor's name.
    """
    line = clean(line)
    if not line:
        return []
    starts = [match.start() for match in _SEGMENT_RE.finditer(line)]
    if len(starts) < 2:
        return [line]
    bounds = starts + [len(line)]
    segments = []
    for start, end in zip(bounds, bounds[1:]):
        piece = line[start:end].strip(" :-،|\t")
        if piece:
            segments.append(piece)
    return segments or [line]


def render_page_png(pdf_path: str, out_path: str | Path, dpi: int = 200, page_index: int = 0) -> Path:
    """Rasterise one PDF page to PNG (used by the OCR path and by the docs)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with pdfplumber.open(pdf_path) as pdf:
        image = pdf.pages[page_index].to_image(resolution=dpi).original
    image.save(out_path)
    return out_path


def ocr_lines(
    pdf_path: str,
    dpi: int = 300,
    lang: str = DEFAULT_LANG,
    page_index: int = 0,
    preprocess: str = "none",
) -> list[TextLine]:
    """Run Tesseract on a rendered page and return the recognised lines."""
    status = tesseract_status(lang)
    if not status["available"]:
        raise RuntimeError(f"OCR unavailable: {status['reason']}")

    import pytesseract  # imported here so the module stays optional

    with pdfplumber.open(pdf_path) as pdf:
        image = pdf.pages[page_index].to_image(resolution=dpi).original
    image = preprocess_image(image, preprocess)
    raw_text = pytesseract.image_to_string(image, lang=lang, config="--psm 6")
    lines: list[TextLine] = []
    for index, raw_line in enumerate(raw_text.splitlines()):
        segments = split_ocr_segments(raw_line)
        if segments:
            lines.append(TextLine(top=float(index), segments=segments))
    return lines
