"""End to end tests for the extractor, run against freshly generated invoices."""

import csv
import json
from decimal import Decimal
from pathlib import Path

import pytest

from generator.make_dataset import generate_dataset
from invoice_extractor import extract_invoice, write_invoices_csv, write_items_csv
from invoice_extractor.fields import find_totals
from invoice_extractor.normalize import fold
from invoice_extractor.pdf_layer import read_lines, read_table


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    out = tmp_path_factory.mktemp("extract")
    return out, generate_dataset(4, out)


def _truth(out: Path, stem: str) -> dict:
    return json.loads((out / "ground_truth" / f"{stem}.json").read_text(encoding="utf-8"))


def test_header_fields_are_extracted(dataset):
    out, manifest = dataset
    for entry in manifest:
        invoice = extract_invoice(entry["pdf"])
        truth = _truth(out, entry["stem"])
        assert invoice.invoice_number == truth["invoice_number"]
        assert invoice.invoice_date == truth["invoice_date"]
        assert invoice.vendor_name == truth["vendor_name"]
        assert invoice.vendor_tax_id == truth["vendor_tax_id"]
        assert invoice.customer_name == truth["customer_name"]
        assert invoice.currency == "EGP"


def test_money_fields_are_extracted(dataset):
    out, manifest = dataset
    for entry in manifest:
        invoice = extract_invoice(entry["pdf"])
        truth = _truth(out, entry["stem"])
        assert float(invoice.subtotal) == pytest.approx(truth["subtotal"], abs=0.01)
        assert float(invoice.tax_amount) == pytest.approx(truth["tax_amount"], abs=0.01)
        assert float(invoice.total) == pytest.approx(truth["total"], abs=0.01)
        assert float(invoice.tax_rate) == pytest.approx(truth["tax_rate"], abs=0.001)


def test_line_items_are_extracted(dataset):
    out, manifest = dataset
    for entry in manifest:
        invoice = extract_invoice(entry["pdf"])
        truth = _truth(out, entry["stem"])
        assert len(invoice.items) == len(truth["items"])
        for extracted, expected in zip(invoice.items, truth["items"]):
            assert fold(extracted.description) == fold(expected["description"])
            assert float(extracted.quantity) == expected["quantity"]
            assert float(extracted.unit_price) == pytest.approx(expected["unit_price"], abs=0.01)
            assert float(extracted.line_total) == pytest.approx(expected["line_total"], abs=0.01)


def test_text_layer_is_rebuilt_in_reading_order(dataset):
    """The PDF stores Arabic in visual order; the reader must undo that."""
    _, manifest = dataset
    lines = [line.text for line in read_lines(manifest[0]["pdf"])]
    assert any("بيانات البائع" in line for line in lines)
    assert any("الإجمالي المستحق" in line for line in lines)


def test_table_rows_keep_multiline_descriptions(dataset):
    _, manifest = dataset
    rows = read_table(manifest[0]["pdf"])
    assert rows, "the items table should be detected"
    header = rows[0]
    assert any("الوصف" in fold(cell) for cell in header)
    data_rows = rows[1:]
    assert all(row[3] for row in data_rows), "every item row has a description"


def test_csv_exports(dataset, tmp_path):
    out, manifest = dataset
    invoices = [(Path(entry["pdf"]).name, extract_invoice(entry["pdf"])) for entry in manifest]

    invoices_csv = write_invoices_csv(invoices, tmp_path / "invoices.csv")
    items_csv = write_items_csv(invoices, tmp_path / "items.csv")

    with invoices_csv.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(manifest)
    assert rows[0]["invoice_number"]
    assert rows[0]["total"]

    with items_csv.open(encoding="utf-8-sig") as handle:
        item_rows = list(csv.DictReader(handle))
    assert len(item_rows) == sum(len(invoice.items) for _, invoice in invoices)
    assert item_rows[0]["description"]


def test_arabic_and_ascii_digit_invoices_agree(dataset):
    """The same extractor handles both digit shapes."""
    out, manifest = dataset
    by_style = {}
    for entry in manifest:
        invoice = extract_invoice(entry["pdf"])
        by_style[entry["arabic_digits"]] = invoice
    assert set(by_style) == {True, False}
    for invoice in by_style.values():
        assert invoice.invoice_number.isdigit()
        assert invoice.vendor_tax_id.count("-") == 2


def test_extracted_json_roundtrip(dataset, tmp_path):
    from invoice_extractor import invoice_to_json

    _, manifest = dataset
    invoice = extract_invoice(manifest[0]["pdf"])
    path = invoice_to_json(invoice, tmp_path / "one.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["invoice_number"] == invoice.invoice_number
    assert len(payload["items"]) == len(invoice.items)


def test_pre_tax_total_is_not_read_as_the_tax_amount():
    """``الإجمالي قبل الضريبة`` contains ``الضريبة``: it is still the subtotal.

    Without the subtotal-first check in ``find_totals`` this block came back as
    subtotal=None, tax_amount=1000.00 - the pre-tax total booked as tax.
    """
    lines = [
        "الإجمالي قبل الضريبة: 1,000.00",
        "ضريبة القيمة المضافة (14%): 140.00",
        "الإجمالي المستحق: 1,140.00",
    ]
    totals = find_totals(lines)
    assert totals["subtotal"] == Decimal("1000.00")
    assert totals["tax_amount"] == Decimal("140.00")
    assert totals["total"] == Decimal("1140.00")
    assert totals["tax_rate"] == Decimal("0.14")


def test_subtotal_phrases_beat_the_tax_branch_in_any_spelling():
    for label in ("المجموع الفرعي", "الصافي", "الاجمالي قبل الضريبة", "المجموع قبل الضريبة"):
        totals = find_totals([f"{label} 2,500.00", "ضريبة القيمة المضافة (5%): 125.00"])
        assert totals["subtotal"] == Decimal("2500.00"), label
        assert totals["tax_amount"] == Decimal("125.00"), label


def test_after_tax_total_is_not_read_as_the_tax_amount():
    """``الإجمالي بعد الضريبة`` contains ``الضريبة``: it is the total, not the tax.

    The mirror image of the pre-tax bug above: with the tax branch reached
    first, the after-tax total was booked as ``tax_amount`` and ``total``
    stayed ``None``.  All three after-tax spellings must land on ``total``.
    """
    for label in ("الإجمالي بعد الضريبة", "الإجمالي شامل الضريبة", "الإجمالي شاملة الضريبة"):
        totals = find_totals(
            [
                "المجموع الفرعي: 1,000.00",
                "ضريبة القيمة المضافة (14%): 140.00",
                f"{label}: 1,140.00",
            ]
        )
        assert totals["total"] == Decimal("1140.00"), label
        assert totals["tax_amount"] == Decimal("140.00"), label
        assert totals["subtotal"] == Decimal("1000.00"), label


def test_after_tax_total_without_a_separate_tax_line():
    for label in ("بعد الضريبة", "شامل الضريبة", "شاملة الضريبة"):
        totals = find_totals([f"الإجمالي {label} 2,100.00"])
        assert totals["total"] == Decimal("2100.00"), label
        assert totals["tax_amount"] is None, label
        assert totals["subtotal"] is None, label


def test_pre_tax_and_after_tax_labels_do_not_cross_over():
    """Both directions in one totals block: pre-tax is the subtotal, after-tax the total."""
    totals = find_totals(
        [
            "الإجمالي قبل الضريبة: 2,000.00",
            "ضريبة القيمة المضافة (5%): 100.00",
            "الإجمالي شامل الضريبة: 2,100.00",
        ]
    )
    assert totals["subtotal"] == Decimal("2000.00")
    assert totals["tax_amount"] == Decimal("100.00")
    assert totals["total"] == Decimal("2100.00")
    assert totals["tax_rate"] == Decimal("0.05")
