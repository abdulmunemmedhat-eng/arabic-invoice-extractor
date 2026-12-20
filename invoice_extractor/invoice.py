"""Invoice extraction entry points.

``extract_invoice``     works on the PDF text layer (default, fully offline).
``extract_invoice_ocr`` works on a rasterised page through Tesseract, and is
                        only used when the caller asks for it.
"""

from __future__ import annotations

import re
from decimal import Decimal

from . import fields
from .models import Invoice, LineItem
from .normalize import fold, parse_number
from .pdf_layer import read_lines, read_table

_ITEM_LINE = re.compile(
    r"^(?P<description>.*?[^\d.,])\s+(?P<quantity>\d{1,3})\s+"
    r"(?P<unit_price>\d[\d.,]*)\s+(?P<line_total>\d[\d.,]*)$"
)


def _items_from_lines(lines: list[str]) -> list[LineItem]:
    """Fallback item reader for pages without a detectable table (e.g. OCR)."""
    items: list[LineItem] = []
    for line in lines:
        match = _ITEM_LINE.match(line.strip())
        if not match:
            continue
        description = match.group("description").strip(" -:،")
        if len(description) < 3 or "الاجمالي" in fold(description) or "المجموع" in fold(description):
            continue
        items.append(
            LineItem(
                description=description,
                quantity=parse_number(match.group("quantity")),
                unit_price=parse_number(match.group("unit_price")),
                line_total=parse_number(match.group("line_total")),
            )
        )
    return items


def _assemble(
    lines: list[str], segments: list[str], rows: list[list[str]], source: str
) -> Invoice:
    """Build an :class:`Invoice` from already readable text.

    ``segments`` are the visual blocks of the page (a label and its value, or a
    lone paragraph).  They are the right unit for "label: value" fields, while
    ``lines`` (whole rows) are the right unit for the totals block, where the
    label and the amount sit in two separate blocks.
    """
    invoice = Invoice(source=source)
    invoice.invoice_number = fields.find_invoice_number(segments)
    invoice.invoice_date = fields.find_invoice_date(segments)
    invoice.vendor_name = fields.find_vendor_name(segments)
    invoice.vendor_tax_id = fields.find_tax_id(segments)
    invoice.customer_name = fields.find_customer_name(segments)
    invoice.currency = fields.find_currency("\n".join(lines))

    items = fields.parse_items(rows) if rows else []
    if not items:
        items = _items_from_lines(lines)
    invoice.items = items

    totals = fields.find_totals(lines)
    invoice.subtotal = totals["subtotal"]  # type: ignore[assignment]
    invoice.tax_amount = totals["tax_amount"]  # type: ignore[assignment]
    invoice.total = totals["total"]  # type: ignore[assignment]
    invoice.tax_rate = totals["tax_rate"]  # type: ignore[assignment]

    # Reconstruct what the page did not state explicitly, so a partially
    # readable invoice still reports consistent money fields.
    if invoice.subtotal is None and items:
        computed = sum(
            (item.line_total for item in items if item.line_total is not None), Decimal("0")
        )
        invoice.subtotal = computed if items else None
    if invoice.tax_amount is None and invoice.subtotal is not None and invoice.tax_rate is not None:
        invoice.tax_amount = (Decimal(invoice.subtotal) * Decimal(invoice.tax_rate)).quantize(
            Decimal("0.01")
        )
    if invoice.total is None and invoice.subtotal is not None:
        invoice.total = Decimal(invoice.subtotal) + (invoice.tax_amount or Decimal("0"))
    return invoice


def extract_invoice(pdf_path: str, text_order: str = "visual", page_index: int = 0) -> Invoice:
    """Extract one invoice from the text layer of a PDF."""
    page_lines = read_lines(pdf_path, page_index=page_index, text_order=text_order)
    text_lines = [line.text for line in page_lines]
    segments = [segment for line in page_lines for segment in line.segments]
    rows = read_table(pdf_path, page_index=page_index, text_order=text_order)
    return _assemble(text_lines, segments, rows, source=pdf_path)


def extract_invoice_ocr(
    pdf_path: str,
    dpi: int = 300,
    lang: str = "ara",
    page_index: int = 0,
    preprocess: str = "none",
) -> Invoice:
    """Extract one invoice from a rasterised page (optional Tesseract path).

    ``preprocess`` selects an image pipeline from :data:`invoice_extractor.ocr.PREPROCESS_MODES`;
    the default ``"none"`` sends the page to Tesseract exactly as rendered.
    """
    from .ocr import ocr_lines  # imported lazily: pytesseract is optional

    lines = ocr_lines(pdf_path, dpi=dpi, lang=lang, page_index=page_index, preprocess=preprocess)
    text_lines = [line.text for line in lines]
    segments = [segment for line in lines for segment in line.segments]
    return _assemble(text_lines, segments, [], source=f"{pdf_path} (ocr)")
