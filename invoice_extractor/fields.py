"""Field level parsers: turn readable lines and table cells into invoice fields.

The parsers are label driven, which is how a human reads an Arabic invoice:
look for ``رقم الفاتورة``, ``التاريخ``, ``اسم البائع`` … and take what follows.
Every comparison against a label goes through :func:`normalize.fold`, so the
common spelling variants (الإجمالي / الاجمالي, ة / ه) do not matter.
"""

from __future__ import annotations

import re
from decimal import Decimal

from .models import LineItem
from .normalize import fold, parse_date, parse_number

_NUMBER_TOKEN = re.compile(r"\d[\d.,\u066b\u066c]*")

INVOICE_NUMBER_LABELS = ("رقم الفاتورة", "رقم فاتورة", "فاتورة رقم", "رقم المستند", "invoice no")
DATE_LABELS = ("تاريخ الاصدار", "تاريخ الفاتورة", "التاريخ", "date")
VENDOR_LABELS = ("اسم البائع", "البائع", "اسم الشركة", "المورد", "seller")
TAX_ID_LABELS = ("الرقم الضريبي", "رقم التسجيل الضريبي", "tax id", "vat no")
CUSTOMER_LABELS = ("اسم العميل", "العميل", "المشتري", "customer")
#: Words that name the amount *before* tax.  They are checked before
#: ``TAX_LABELS`` because a line such as ``الإجمالي قبل الضريبة`` also contains
#: ``الضريبة``: a tax-first check would read the subtotal as the tax amount.
#: ``الصافي`` is the pre-tax net on the invoices this project targets; a page
#: that prints ``الإجمالي الصافي`` *after* tax is read as a subtotal line, which
#: is listed under the known limitations in the README.
#: Spelled the way :func:`normalize.fold` leaves a line, because the check
#: below runs against the folded text (``ة`` has already become ``ه`` there).
SUBTOTAL_PHRASES = ("قبل الضريبه", "المجموع الفرعي", "الاجمالي الفرعي", "الصافي")
SUBTOTAL_LABELS = SUBTOTAL_PHRASES + ("المجموع الخاضع",)
#: Words that name the amount *after* tax: ``الإجمالي بعد الضريبة``,
#: ``الإجمالي شامل الضريبة``, ``الإجمالي شاملة الضريبة``.  These lines carry
#: ``الضريبة`` too, so the tax branch would otherwise book the after-tax total
#: as the tax amount and leave ``total`` empty.  Checked before the tax branch,
#: for the same reason ``SUBTOTAL_PHRASES`` is.
TOTAL_AFTER_TAX_PHRASES = ("بعد الضريبه", "شامل الضريبه", "شامله الضريبه")
TAX_LABELS = ("ضريبة القيمة المضافة", "ضريبة القيمه المضافه", "الضريبة", "ضريبه")
TOTAL_LABELS = ("الاجمالي المستحق", "الاجمالي النهائي", "اجمالي الفاتورة", "الاجمالي", "المجموع الكلي")


def _value_after_label(line: str, labels: tuple[str, ...]) -> str:
    """Return the text that follows the first matching label on ``line``."""
    folded = fold(line)
    for label in labels:
        label_folded = fold(label)
        position = folded.find(label_folded)
        if position < 0:
            continue
        # ``fold`` keeps a 1:1 character count for the characters it rewrites,
        # but drops punctuation, so cut the original line at the label length
        # measured on the raw text instead of the folded one.
        raw_match = re.search(re.escape(label).replace(r"\ ", r"\s+"), line)
        if raw_match:
            return line[raw_match.end():].lstrip(" :#-،\t").strip()
        return folded[position + len(label_folded):].lstrip(" :#-،\t").strip()
    return ""


def _last_number(line: str) -> Decimal | None:
    """Amounts sit at the left end of an RTL line, i.e. they are the last number."""
    matches = _NUMBER_TOKEN.findall(line)
    for token in reversed(matches):
        value = parse_number(token)
        if value is not None:
            return value
    return None


def find_invoice_number(lines: list[str]) -> str:
    for line in lines:
        if not any(fold(label) in fold(line) for label in INVOICE_NUMBER_LABELS):
            continue
        value = _value_after_label(line, INVOICE_NUMBER_LABELS)
        token = re.search(r"[A-Za-z0-9][A-Za-z0-9\-/]*", value)
        if token:
            return token.group(0)
    return ""


def find_invoice_date(lines: list[str]) -> str:
    for line in lines:
        if not any(fold(label) in fold(line) for label in DATE_LABELS):
            continue
        value = _value_after_label(line, DATE_LABELS)
        parsed = parse_date(value) or parse_date(line)
        if parsed:
            return parsed.isoformat()
    for line in lines:  # last resort: any date looking line
        parsed = parse_date(line)
        if parsed:
            return parsed.isoformat()
    return ""


def find_vendor_name(lines: list[str]) -> str:
    for line in lines:
        if not any(fold(label) in fold(line) for label in VENDOR_LABELS):
            continue
        value = _value_after_label(line, VENDOR_LABELS)
        value = re.sub(r"^[^\w\u0600-\u06ff]+", "", value).strip()
        if len(value) >= 3:
            return value
    return lines[0].strip() if lines else ""


def find_tax_id(lines: list[str]) -> str:
    for line in lines:
        folded = fold(line)
        if "الرقم الضريبي" not in folded and "رقم التسجيل" not in folded:
            continue
        if "للعميل" in folded or "المشتري" in folded:
            continue
        value = _value_after_label(line, TAX_ID_LABELS)
        digits = re.search(r"[\d][\d\s\-]*\d", value)
        if digits:
            return digits.group(0).strip()
    return ""


def find_customer_name(lines: list[str]) -> str:
    for line in lines:
        if not any(fold(label) in fold(line) for label in CUSTOMER_LABELS):
            continue
        value = _value_after_label(line, CUSTOMER_LABELS)
        value = re.sub(r"^[^\w\u0600-\u06ff]+", "", value).strip()
        if len(value) >= 3:
            return value
    return ""


def find_currency(text: str) -> str:
    folded = fold(text)
    if "egp" in folded or "ج.م" in text or "جم" in folded.split() or "جنيه" in folded:
        return "EGP"
    if "usd" in folded or "دولار" in folded:
        return "USD"
    return ""


def find_totals(lines: list[str]) -> dict[str, object]:
    """Pull subtotal / tax / total off the totals block."""
    result: dict[str, object] = {"subtotal": None, "tax_amount": None, "total": None, "tax_rate": None}
    for line in lines:
        folded = fold(line)
        # The after-tax total comes first: "الإجمالي بعد الضريبة" and
        # "الإجمالي شامل الضريبة" contain "الضريبة" as well, so a tax-first
        # check would read them as the tax amount and never set ``total``.
        if any(phrase in folded for phrase in TOTAL_AFTER_TAX_PHRASES):
            if result["total"] is None:
                result["total"] = _last_number(line)
        # Subtotal next: "الإجمالي قبل الضريبة" contains "الضريبة" too, so the
        # tax branch must never see that line first.
        elif any(phrase in folded for phrase in SUBTOTAL_LABELS):
            if result["subtotal"] is None:
                result["subtotal"] = _last_number(line)
        elif any(label in folded for label in TAX_LABELS):
            if result["tax_amount"] is None:
                result["tax_amount"] = _last_number(line)
            rate = re.search(r"(\d{1,2})\s*%", line)
            if rate and result["tax_rate"] is None:
                result["tax_rate"] = Decimal(rate.group(1)) / Decimal(100)
        elif any(label in folded for label in TOTAL_LABELS):
            if result["total"] is None:
                result["total"] = _last_number(line)
    if result["tax_rate"] is None and result["subtotal"] and result["tax_amount"]:
        rate = Decimal(result["tax_amount"]) / Decimal(result["subtotal"])
        result["tax_rate"] = rate.quantize(Decimal("0.01"))
    return result


def parse_items(rows: list[list[str]]) -> list[LineItem]:
    """Read the items table: locate the header row, then map its columns."""
    header_index = -1
    columns: dict[str, int] = {}
    for index, row in enumerate(rows):
        folded = [fold(cell) for cell in row]
        if any("وصف" in cell for cell in folded) and any(
            "كمي" in cell or "عدد" in cell for cell in folded
        ):
            header_index = index
            for position, cell in enumerate(folded):
                if "وصف" in cell and "description" not in columns:
                    columns["description"] = position
                elif ("كمي" in cell or "عدد" in cell) and "quantity" not in columns:
                    columns["quantity"] = position
                elif "سعر" in cell and "unit_price" not in columns:
                    columns["unit_price"] = position
                elif "اجمالي" in cell and "line_total" not in columns:
                    columns["line_total"] = position
            break
    if header_index < 0:
        return []

    items: list[LineItem] = []
    for row in rows[header_index + 1:]:
        cells = [cell.replace("\n", " ").strip() for cell in row]
        if not any(cells):
            continue
        joined = fold(" ".join(cells))
        if "المجموع" in joined or "الاجمالي" in joined:
            break
        description = cells[columns["description"]] if "description" in columns else ""
        quantity = parse_number(cells[columns["quantity"]]) if "quantity" in columns else None
        unit_price = parse_number(cells[columns["unit_price"]]) if "unit_price" in columns else None
        line_total = parse_number(cells[columns["line_total"]]) if "line_total" in columns else None
        if line_total is None and quantity is not None and unit_price is not None:
            line_total = (quantity * unit_price).quantize(Decimal("0.01"))
        if not description and quantity is None and line_total is None:
            continue
        items.append(
            LineItem(
                description=description,
                quantity=quantity,
                unit_price=unit_price,
                line_total=line_total,
            )
        )
    return items
