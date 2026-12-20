"""Write extracted invoices to JSON and CSV."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from decimal import Decimal

from .models import Invoice

INVOICE_COLUMNS = [
    "file",
    "invoice_number",
    "invoice_date",
    "vendor_name",
    "vendor_tax_id",
    "customer_name",
    "currency",
    "items_count",
    "subtotal",
    "tax_rate",
    "tax_amount",
    "total",
]

ITEM_COLUMNS = [
    "file",
    "invoice_number",
    "line",
    "description",
    "quantity",
    "unit_price",
    "line_total",
]


def _money_text(value) -> str:
    """Two decimals in the CSV, so the column reads like the printed invoice."""
    if value is None:
        return ""
    return f"{Decimal(str(value)).quantize(Decimal('0.01')):.2f}"


def _quantity_text(value) -> str:
    if value is None:
        return ""
    number = Decimal(str(value))
    return str(int(number)) if number == number.to_integral_value() else str(number)


def invoice_to_json(invoice: Invoice, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(invoice.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return path


def write_invoices_csv(invoices: list[tuple[str, Invoice]], path: str | Path) -> Path:
    """One row per invoice. ``invoices`` is a list of ``(file_name, invoice)``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=INVOICE_COLUMNS)
        writer.writeheader()
        for file_name, invoice in invoices:
            writer.writerow(
                {
                    "file": file_name,
                    "invoice_number": invoice.invoice_number,
                    "invoice_date": invoice.invoice_date,
                    "vendor_name": invoice.vendor_name,
                    "vendor_tax_id": invoice.vendor_tax_id,
                    "customer_name": invoice.customer_name,
                    "currency": invoice.currency,
                    "items_count": len(invoice.items),
                    "subtotal": _money_text(invoice.subtotal),
                    "tax_rate": None if invoice.tax_rate is None else float(invoice.tax_rate),
                    "tax_amount": _money_text(invoice.tax_amount),
                    "total": _money_text(invoice.total),
                }
            )
    return path


def write_items_csv(invoices: list[tuple[str, Invoice]], path: str | Path) -> Path:
    """One row per line item, with the parent invoice number repeated."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ITEM_COLUMNS)
        writer.writeheader()
        for file_name, invoice in invoices:
            for position, item in enumerate(invoice.items, start=1):
                writer.writerow(
                    {
                        "file": file_name,
                        "invoice_number": invoice.invoice_number,
                        "line": position,
                        "description": item.description,
                        "quantity": _quantity_text(item.quantity),
                        "unit_price": _money_text(item.unit_price),
                        "line_total": _money_text(item.line_total),
                    }
                )
    return path
