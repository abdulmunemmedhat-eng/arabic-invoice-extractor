"""Score the extractor on the hand-written fixture invoice (developer helper).

    python tools/score_outside_invoice.py

Prints the field-by-field comparison behind the "one invoice written by hand"
table in the README.  The invoice itself lives in ``tests/fixtures/`` and is
drawn by ``tests/fixtures/make_handwritten_invoice.py``; nothing here uses the
generator.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from invoice_extractor import extract_invoice  # noqa: E402
from invoice_extractor.normalize import fold  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
PDF = FIXTURES / "handwritten_invoice.pdf"
TRUTH = json.loads((FIXTURES / "handwritten_invoice.json").read_text(encoding="utf-8"))

HEADER_FIELDS = (
    "invoice_number",
    "invoice_date",
    "vendor_name",
    "vendor_tax_id",
    "customer_name",
    "currency",
    "subtotal",
    "tax_amount",
    "total",
)


def _same(field: str, expected, actual) -> bool:
    if field in ("subtotal", "tax_amount", "total"):
        return expected is not None and actual is not None and round(float(expected), 2) == round(float(actual), 2)
    return fold(str(expected)) == fold(str(actual))


def main() -> int:
    invoice = extract_invoice(str(PDF))
    found = invoice.to_dict()

    print(f"{PDF.relative_to(ROOT)}")
    print()
    print(f"  {'field':<18}{'expected':<26}{'extracted':<26}ok")
    for field in HEADER_FIELDS:
        expected, actual = TRUTH[field], found[field]
        mark = "yes" if _same(field, expected, actual) else "no"
        print(f"  {field:<18}{str(expected):<26}{str(actual):<26}{mark}")

    print()
    truth_items = TRUTH["items"]
    print(f"  items: {len(found['items'])} of {len(truth_items)} rows extracted")
    for item in found["items"]:
        print(f"    {item['description']} | {item['quantity']} | {item['unit_price']} | {item['line_total']}")
    missing = [item["description"] for item in truth_items if item["description"] not in {i["description"] for i in found["items"]}]
    if missing:
        print(f"    missing: {', '.join(missing)}")

    correct = sum(1 for field in HEADER_FIELDS if _same(field, TRUTH[field], found[field]))
    print()
    print(f"  header fields correct: {correct}/{len(HEADER_FIELDS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
