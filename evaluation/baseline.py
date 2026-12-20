"""A deliberately naive baseline, kept for comparison in the report.

This is the obvious first attempt at the problem: take ``pdfplumber``'s raw
text, run ASCII regexes over it, and hope for the best.  It does not rebuild
reading order, does not touch Arabic-Indic digits, does not normalise the
Arabic letters and does not look for table lines.

The gap between this baseline and :mod:`invoice_extractor` is the reason the
Arabic specific work in this repository exists.  It is a naive first attempt,
not a crippled one: every field gets a real attempt, the customer name
included, and what it misses it misses because the Arabic specific work is
absent (the text layer is shaped and stored in visual order, and the digits are
Arabic-Indic), not because a field was left blank on purpose.
"""

from __future__ import annotations

import re

import pdfplumber

NUMBER = re.compile(r"\d[\d.,]*")
#: The label a naive attempt would look for to get the buyer's name.
CUSTOMER_LABEL = re.compile(r"(?:اسم\s+العميل|العميل|المشتري)\s*[:：\-]?\s*(.+)")


def _after_label(lines: list[str], pattern: re.Pattern[str]) -> str:
    """First non-empty value that follows ``pattern`` on any line."""
    for line in lines:
        match = pattern.search(line)
        if match:
            value = match.group(1).strip(" :：-\t")
            if value:
                return value
    return ""


def extract_naive(pdf_path: str) -> dict:
    """Extract the same fields as the real pipeline, the naive way."""
    with pdfplumber.open(pdf_path) as pdf:
        text = "\n".join((page.extract_text() or "") for page in pdf.pages)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    numbers = NUMBER.findall(text)

    # The last three amounts on the page are assumed to be subtotal, tax, total.
    tail = numbers[-3:] if len(numbers) >= 3 else []
    subtotal = _to_float(tail[0]) if len(tail) == 3 else None
    tax_amount = _to_float(tail[1]) if len(tail) == 3 else None
    total = _to_float(tail[2]) if len(tail) == 3 else None

    invoice_number = ""
    for line in lines:
        match = re.search(r"\b(\d{4})\b", line)
        if match:
            invoice_number = match.group(1)
            break

    invoice_date = ""
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text) or re.search(r"(\d{2})/(\d{2})/(\d{4})", text)
    if match:
        groups = match.groups()
        invoice_date = "-".join(groups) if len(groups[0]) == 4 else f"{groups[2]}-{groups[1]}-{groups[0]}"

    tax_id = ""
    match = re.search(r"\d{3}-\d{3}-\d{3}", text)
    if match:
        tax_id = match.group(0)

    items = []
    for line in lines:
        match = re.match(r"^(?P<description>.*\D)\s+(?P<quantity>\d{1,3})\s+(?P<price>\d[\d.,]*)\s+(?P<total>\d[\d.,]*)$", line)
        if match:
            items.append(
                {
                    "description": match.group("description").strip(),
                    "quantity": _to_float(match.group("quantity")),
                    "unit_price": _to_float(match.group("price")),
                    "line_total": _to_float(match.group("total")),
                }
            )

    return {
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "vendor_name": lines[0] if lines else "",
        "vendor_tax_id": tax_id,
        "customer_name": _after_label(lines, CUSTOMER_LABEL),
        "currency": "EGP" if "EGP" in text else "",
        "items": items,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "total": total,
        "source": pdf_path,
    }


def _to_float(value: str) -> float | None:
    try:
        return float(value.replace(",", ""))
    except (AttributeError, ValueError):
        return None
