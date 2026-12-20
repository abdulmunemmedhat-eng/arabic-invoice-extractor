"""Draw one invoice by hand, outside the generator, as a fixed test fixture.

    python tests/fixtures/make_handwritten_invoice.py

This is not :mod:`generator.layout`.  It is a small, deliberately different
design written for the test suite, so the extractor is scored on at least one
document it was not built around:

* a plain black-and-white sheet with no coloured header band,
* a two-column header whose blocks sit on the opposite sides of the page,
* labels in a left-hand meta column, not under a right-hand title,
* an invoice number that mixes letters and digits (``INV-2026-0417``),
* an ASCII ``dd/mm/yyyy`` date,
* a table ruled with horizontal lines only (no vertical rules),
* totals in the middle of the page, in the order an Egyptian invoice uses.

Identifiers and amounts are painted as their own left-to-right blocks, exactly
because painting ``214-556-903`` inside an Arabic sentence reverses the groups
(see the known limitations in the README).  A document that gets that wrong is
a broken document, not a harder test.

The PDF and its ground truth JSON are committed next to this file; the script
is kept so the document can be rebuilt and reviewed instead of being an opaque
binary.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE / "handwritten_invoice.pdf"

PAGE_WIDTH, PAGE_HEIGHT = A4

#: What the document says, independent of how it is drawn.
TRUTH = {
    "invoice_number": "INV-2026-0417",
    "invoice_date": "2026-04-17",
    "vendor_name": "مؤسسة برديس للتجارة",
    "vendor_tax_id": "214-556-903",
    "customer_name": "شركة برديس للتوريدات",
    "currency": "EGP",
    "subtotal": 4250.00,
    "tax_amount": 595.00,
    "total": 4845.00,
    "items": [
        {"description": "ورق تصوير A4", "quantity": 6, "unit_price": 185.00, "line_total": 1110.00},
        {"description": "حبر طابعة ليزر", "quantity": 2, "unit_price": 640.00, "line_total": 1280.00},
        {"description": "ملفات أرشفة", "quantity": 5, "unit_price": 120.00, "line_total": 600.00},
        {"description": "خدمة تركيب", "quantity": 1, "unit_price": 1260.00, "line_total": 1260.00},
    ],
}

ITEMS = (
    ("ورق تصوير A4", "6", "185.00", "1,110.00"),
    ("حبر طابعة ليزر", "2", "640.00", "1,280.00"),
    ("ملفات أرشفة", "5", "120.00", "600.00"),
    ("خدمة تركيب", "1", "1,260.00", "1,260.00"),
)


def _register_font() -> None:
    pdfmetrics.registerFont(TTFont("Amiri", str(ROOT / "fonts" / "Amiri-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("Amiri-Bold", str(ROOT / "fonts" / "Amiri-Bold.ttf")))


_ARABIC_LETTER = re.compile(r"[\u0620-\u064a\u066e-\u06d3\u06fa-\u06ff\ufb50-\ufdff\ufe70-\ufeff]")


def _paint(text: str) -> str:
    """Shape and reorder one Arabic string, the way a real generator does.

    A string with no Arabic letter (``INV-2026-0417``, ``(14%)``) is painted
    as it is: running it through bidi would flip its punctuation.
    """
    reshaped = arabic_reshaper.reshape(text)
    if not _ARABIC_LETTER.search(reshaped):
        return reshaped
    return get_display(reshaped, base_dir="R")


def _width(text: str, size: float, bold: bool) -> float:
    return pdfmetrics.stringWidth(_paint(text), "Amiri-Bold" if bold else "Amiri", size)


def _rtl(c, x_right: float, y: float, text: str, size: float = 9.5, bold: bool = False) -> None:
    c.setFont("Amiri-Bold" if bold else "Amiri", size)
    c.drawString(x_right - _width(text, size, bold), y, _paint(text))


def _ltr(c, x: float, y: float, text: str, size: float = 9.5, bold: bool = False) -> None:
    """Paint a value that must keep its own left-to-right order."""
    c.setFont("Amiri-Bold" if bold else "Amiri", size)
    c.drawString(x, y, text)


def _ltr_right(c, x_right: float, y: float, text: str, size: float = 9.5, bold: bool = False) -> None:
    """Paint an LTR value whose right edge sits at ``x_right``."""
    font = "Amiri-Bold" if bold else "Amiri"
    c.setFont(font, size)
    c.drawString(x_right - pdfmetrics.stringWidth(text, font, size), y, text)


def _field(c, x_right: float, y: float, label: str, value: str, size: float = 9.5, middle: str = "") -> None:
    """Label on the right, then ``middle``, then the value, right to left."""
    painted_label = f"{label}:"
    _rtl(c, x_right, y, painted_label, size)
    cursor = x_right - _width(painted_label, size, False) - 4
    if middle:
        _ltr_right(c, cursor, y, middle, size - 0.5)
        cursor -= pdfmetrics.stringWidth(middle, "Amiri", size - 0.5) + 4
    _ltr_right(c, cursor, y, value, size)


def build(path: Path = OUT) -> Path:
    _register_font()
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Invoice INV-2026-0417")
    c.setAuthor(TRUTH["vendor_name"])
    c.setSubject("Hand written test invoice, outside the generator")

    # --- masthead: no colour, no band ------------------------------------- #
    _rtl(c, PAGE_WIDTH - 50, PAGE_HEIGHT - 60, TRUTH["vendor_name"], size=15, bold=True)
    _rtl(c, PAGE_WIDTH - 50, PAGE_HEIGHT - 78, "١٢ شارع الجلاء، المنصورة", size=9)
    _ltr(c, 50, PAGE_HEIGHT - 60, "INVOICE", size=13, bold=True)
    c.setLineWidth(1.2)
    c.line(50, PAGE_HEIGHT - 92, PAGE_WIDTH - 50, PAGE_HEIGHT - 92)

    # --- meta column, left side ------------------------------------------- #
    y = PAGE_HEIGHT - 118
    for label, value in (
        ("رقم الفاتورة", TRUTH["invoice_number"]),
        ("التاريخ", "17/04/2026"),
        ("الرقم الضريبي", TRUTH["vendor_tax_id"]),
        ("العملة", TRUTH["currency"]),
    ):
        _field(c, 50 + 120, y, label, value, size=9.5)
        y -= 16

    # --- customer block, right side --------------------------------------- #
    _rtl(c, PAGE_WIDTH - 50, PAGE_HEIGHT - 118, "إلى السيد", size=10, bold=True)
    _rtl(c, PAGE_WIDTH - 50, PAGE_HEIGHT - 134, f"اسم العميل: {TRUTH['customer_name']}", size=9.5)
    _rtl(c, PAGE_WIDTH - 50, PAGE_HEIGHT - 150, "القاهرة، مصر", size=9)

    # --- items table: horizontal rules only ------------------------------- #
    top = PAGE_HEIGHT - 210
    left, right = 50, PAGE_WIDTH - 50
    columns = (right - 4, right - 300, right - 370, right - 460)
    for x, header in zip(columns, ("الوصف", "الكمية", "السعر", "المبلغ")):
        _rtl(c, x, top - 14, header, size=9.5, bold=True)

    row_height = 22.0
    y = top - 20
    c.setLineWidth(0.7)
    c.line(left, y, right, y)
    for description, quantity, price, total in ITEMS:
        y -= row_height
        _rtl(c, columns[0], y + 6, description, size=9.5)
        _ltr_right(c, columns[1], y + 6, quantity, size=9.5)
        _ltr_right(c, columns[2], y + 6, price, size=9.5)
        _ltr_right(c, columns[3], y + 6, total, size=9.5)
        c.line(left, y, right, y)

    # --- totals, middle of the page --------------------------------------- #
    y = top - 20 - row_height * len(ITEMS) - 40
    _field(c, 360, y, "المجموع الفرعي", "4,250.00", size=9.5)
    y -= 18
    _field(c, 360, y, "ضريبة القيمة المضافة", "595.00", size=9.5, middle="(14%)")
    y -= 18
    _field(c, 360, y, "الإجمالي", "4,845.00 EGP", size=10.5)

    _rtl(c, PAGE_WIDTH - 50, 90, "شكرًا لتعاملكم معنا", size=9)
    c.showPage()
    c.save()
    return path


def write_truth(path: Path = OUT.with_suffix(".json")) -> Path:
    path.write_text(json.dumps(TRUTH, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(f"wrote {build()}")
    print(f"wrote {write_truth()}")
