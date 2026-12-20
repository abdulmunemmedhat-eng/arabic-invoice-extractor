"""Build the synthetic dataset: PDFs plus one ground-truth JSON per invoice.

Everything is derived from a seed, so the same seed always produces byte
identical numbers, names and layouts.  No real invoice, company or person is
involved: names come from :mod:`generator.vocab`, which is entirely invented.
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from .layout import Style, make_style, render_invoice
from .vocab import CUSTOMERS, ITEMS, NOTES, SELLERS

CURRENCY_LABELS = ("ج.م", "EGP", "جنيه مصري")
PAYMENT_METHODS = ("تحويل بنكي", "شيك بنكي", "نقدًا")
TAX_RATES = (Decimal("0.14"), Decimal("0.05"))


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def build_invoice(index: int, seed: int = 2026) -> dict[str, Any]:
    """Deterministically describe one invoice (numbers, parties, line items)."""
    rng = random.Random(seed + index)
    number = 1000 + index
    issue = date(2026, 1, 5) + timedelta(days=index * 9 + rng.randint(0, 4))
    due = issue + timedelta(days=15)

    vendor = SELLERS[(index + rng.randint(0, 3)) % len(SELLERS)]
    customer = CUSTOMERS[(index * 3 + rng.randint(1, 4)) % len(CUSTOMERS)]

    item_count = rng.randint(2, 5)
    chosen = rng.sample(ITEMS, item_count)
    items: list[dict[str, Any]] = []
    subtotal = Decimal("0.00")
    for item in chosen:
        quantity = rng.randint(1, 12)
        unit_price = _money(Decimal(str(item.unit_price)))
        line_total = _money(unit_price * quantity)
        subtotal += line_total
        items.append(
            {
                "name": item.name,
                "detail": item.detail,
                "quantity": quantity,
                "unit_price": unit_price,
                "line_total": line_total,
            }
        )

    tax_rate = TAX_RATES[index % len(TAX_RATES)]
    tax_amount = _money(subtotal * tax_rate)
    total = _money(subtotal + tax_amount)

    return {
        "invoice_number": str(number),
        "issue_date": issue,
        "due_date": due,
        "vendor": vendor,
        "customer": customer,
        "items": items,
        "subtotal": _money(subtotal),
        "tax_rate": tax_rate,
        "tax_amount": tax_amount,
        "total": total,
        "currency": CURRENCY_LABELS[index % len(CURRENCY_LABELS)],
        "payment_method": PAYMENT_METHODS[index % len(PAYMENT_METHODS)],
        "account": "".join(str(rng.randint(0, 9)) for _ in range(12)),
        "notes": NOTES[index % len(NOTES)],
    }


def ground_truth(record: dict[str, Any], printed: dict[str, str], style: Style) -> dict[str, Any]:
    """The canonical answer for one invoice, as it will be scored."""
    return {
        "invoice_number": record["invoice_number"],
        "invoice_date": record["issue_date"].isoformat(),
        "vendor_name": record["vendor"].name,
        "vendor_tax_id": record["vendor"].tax_id,
        "customer_name": record["customer"].name,
        "currency": "EGP",
        "items": [
            {
                "description": f"{item['name']} {item['detail']}".strip(),
                "quantity": item["quantity"],
                "unit_price": float(item["unit_price"]),
                "line_total": float(item["line_total"]),
            }
            for item in record["items"]
        ],
        "subtotal": float(record["subtotal"]),
        "tax_rate": float(record["tax_rate"]),
        "tax_amount": float(record["tax_amount"]),
        "total": float(record["total"]),
        "printed": printed,
        "style": {
            "arabic_digits": style.arabic_digits,
            "date_format": style.date_format,
            "currency_label": record["currency"],
            "tax_rate": float(record["tax_rate"]),
        },
    }


def generate_dataset(count: int, out_dir: str | Path, seed: int = 2026) -> list[dict[str, Any]]:
    """Write ``count`` PDFs and their ground truth; return a manifest."""
    out_dir = Path(out_dir)
    pdf_dir = out_dir / "pdf"
    truth_dir = out_dir / "ground_truth"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict[str, Any]] = []
    for index in range(1, count + 1):
        record = build_invoice(index, seed=seed)
        style = make_style(index)
        stem = f"invoice_{index:03d}"
        render_data = dict(record)
        render_data["date_text"] = _date_text(record["issue_date"], style)
        render_data["due_text"] = _date_text(record["due_date"], style)

        pdf_path = pdf_dir / f"{stem}.pdf"
        printed = render_invoice(render_data, pdf_path, style)

        truth = ground_truth(record, printed, style)
        truth_path = truth_dir / f"{stem}.json"
        truth_path.write_text(
            json.dumps(truth, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        manifest.append(
            {
                "stem": stem,
                "pdf": str(pdf_path),
                "ground_truth": str(truth_path),
                "invoice_number": record["invoice_number"],
                "arabic_digits": style.arabic_digits,
                "date_format": style.date_format,
            }
        )
    return manifest


def _date_text(value: date, style: Style) -> str:
    from .layout import fmt_date

    return fmt_date(value, style)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic Arabic invoices.")
    parser.add_argument("--count", type=int, default=30, help="number of invoices (default: 30)")
    parser.add_argument("--out", default="data", help="output directory (default: data)")
    parser.add_argument("--seed", type=int, default=2026, help="random seed (default: 2026)")
    args = parser.parse_args()

    manifest = generate_dataset(args.count, args.out, seed=args.seed)
    print(f"generated {len(manifest)} invoices in {Path(args.out).resolve()}")


if __name__ == "__main__":
    main()
