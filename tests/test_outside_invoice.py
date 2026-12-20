"""The extractor on one invoice that did not come out of the generator.

``fixtures/handwritten_invoice.pdf`` was drawn by hand (see
``fixtures/make_handwritten_invoice.py``) with a different design: black and
white, no ruled table, labels in a left-hand meta column, an ``INV-`` number, a
``dd/mm/yyyy`` date.  Its ground truth is ``fixtures/handwritten_invoice.json``.

The assertions pin what the extractor gets right *and* what it misses, so a
change in either direction shows up instead of quietly passing.
"""

import json
from pathlib import Path

import pytest

from invoice_extractor import extract_invoice

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
PDF = FIXTURE_DIR / "handwritten_invoice.pdf"
TRUTH = json.loads((FIXTURE_DIR / "handwritten_invoice.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def invoice():
    return extract_invoice(str(PDF))


def test_header_fields_survive_a_foreign_design(invoice):
    assert invoice.invoice_number == TRUTH["invoice_number"]
    assert invoice.invoice_date == TRUTH["invoice_date"]
    assert invoice.vendor_name == TRUTH["vendor_name"]
    assert invoice.vendor_tax_id == TRUTH["vendor_tax_id"]
    assert invoice.customer_name == TRUTH["customer_name"]
    assert invoice.currency == TRUTH["currency"]


def test_totals_block_without_a_ruled_box(invoice):
    assert float(invoice.subtotal) == pytest.approx(TRUTH["subtotal"])
    assert float(invoice.tax_amount) == pytest.approx(TRUTH["tax_amount"])
    assert float(invoice.total) == pytest.approx(TRUTH["total"])
    assert float(invoice.tax_rate) == pytest.approx(0.14)


def test_item_rows_fall_back_to_the_line_reader(invoice):
    """No ruling lines means no table: the fallback line reader takes over.

    It reads three of the four rows.  The row it drops is ``ورق تصوير A4``,
    whose description ends in a digit - the known weakness documented in the
    README.  This test exists to keep that loss visible.
    """
    expected = [item["description"] for item in TRUTH["items"]]
    found = [item.description for item in invoice.items]
    assert found == expected[1:]
    assert "ورق تصوير A4" not in found


def test_the_rows_it_does_read_keep_their_numbers(invoice):
    truth = {item["description"]: item for item in TRUTH["items"]}
    for item in invoice.items:
        expected = truth[item.description]
        assert float(item.quantity) == expected["quantity"]
        assert float(item.unit_price) == pytest.approx(expected["unit_price"])
        assert float(item.line_total) == pytest.approx(expected["line_total"])
