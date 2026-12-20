"""Plain data containers shared by the generator, the extractor and the scorer."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


def money(value: Decimal | float | None) -> float | None:
    """Serialise a money amount as a JSON friendly float with 2 decimals."""
    if value is None:
        return None
    return float(Decimal(str(value)).quantize(Decimal("0.01")))


@dataclass
class LineItem:
    """One row of the items table."""

    description: str = ""
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    line_total: Decimal | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "quantity": None if self.quantity is None else float(self.quantity),
            "unit_price": money(self.unit_price),
            "line_total": money(self.line_total),
        }


@dataclass
class Invoice:
    """A single invoice, as ground truth or as extracted output."""

    invoice_number: str = ""
    invoice_date: str = ""  # ISO ``YYYY-MM-DD`` when it could be resolved
    vendor_name: str = ""
    vendor_tax_id: str = ""
    customer_name: str = ""
    currency: str = ""
    items: list[LineItem] = field(default_factory=list)
    subtotal: Decimal | None = None
    tax_rate: Decimal | None = None
    tax_amount: Decimal | None = None
    total: Decimal | None = None
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "invoice_number": self.invoice_number,
            "invoice_date": self.invoice_date,
            "vendor_name": self.vendor_name,
            "vendor_tax_id": self.vendor_tax_id,
            "customer_name": self.customer_name,
            "currency": self.currency,
            "items": [item.to_dict() for item in self.items],
            "subtotal": money(self.subtotal),
            "tax_rate": None if self.tax_rate is None else float(self.tax_rate),
            "tax_amount": money(self.tax_amount),
            "total": money(self.total),
        }

    def item_count(self) -> int:
        return len(self.items)
