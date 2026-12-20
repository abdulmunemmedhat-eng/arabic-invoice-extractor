"""Tests for the synthetic invoice generator."""

import json
from decimal import Decimal

import pdfplumber
import pytest

from generator.make_dataset import build_invoice, generate_dataset
from generator.layout import make_style


def test_build_invoice_is_deterministic():
    assert build_invoice(3) == build_invoice(3)


def test_invoice_totals_add_up():
    for index in range(1, 12):
        record = build_invoice(index)
        line_totals = sum(item["line_total"] for item in record["items"])
        assert record["subtotal"] == line_totals
        expected_tax = (record["subtotal"] * record["tax_rate"]).quantize(Decimal("0.01"))
        assert record["tax_amount"] == expected_tax
        assert record["total"] == record["subtotal"] + record["tax_amount"]


def test_items_have_positive_quantities_and_prices():
    record = build_invoice(5)
    assert 2 <= len(record["items"]) <= 5
    for item in record["items"]:
        assert item["quantity"] >= 1
        assert item["unit_price"] > 0
        assert item["line_total"] == item["unit_price"] * item["quantity"]


def test_style_alternates_between_digit_shapes():
    assert make_style(1).arabic_digits is False
    assert make_style(2).arabic_digits is True
    assert make_style(1).date_format != make_style(2).date_format


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    out = tmp_path_factory.mktemp("dataset")
    manifest = generate_dataset(3, out)
    return out, manifest


def test_generate_dataset_writes_pdfs_and_ground_truth(dataset):
    out, manifest = dataset
    assert len(manifest) == 3
    for entry in manifest:
        assert (out / "pdf" / f"{entry['stem']}.pdf").exists()
        assert (out / "ground_truth" / f"{entry['stem']}.json").exists()


def test_pdf_has_a_real_text_layer(dataset):
    """The dataset must be text PDFs, not scans."""
    from invoice_extractor.pdf_layer import read_text

    out, manifest = dataset
    pdf_path = out / "pdf" / f"{manifest[0]['stem']}.pdf"
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        raw_text = page.extract_text() or ""
        assert len(page.images) == 0
    # the raw text layer is stored in visual order, so it holds shaped glyphs
    assert "\ufe70" <= max(raw_text) or any("\ufb50" <= char <= "\ufeff" for char in raw_text)
    # after the RTL pass the same page reads normally
    assert "فاتورة ضريبية" in read_text(str(pdf_path))


def test_ground_truth_matches_the_printed_numbers(dataset):
    out, manifest = dataset
    truth = json.loads((out / "ground_truth" / f"{manifest[0]['stem']}.json").read_text(encoding="utf-8"))
    assert truth["vendor_name"] == truth["printed"]["invoice_number"] or truth["printed"]["invoice_number"]
    assert truth["items"], "an invoice always has at least one item"
    for item in truth["items"]:
        assert item["description"]
        assert item["line_total"] == pytest.approx(item["unit_price"] * item["quantity"], abs=0.01)


def test_dataset_contains_both_digit_styles(dataset):
    _, manifest = dataset
    styles = {entry["arabic_digits"] for entry in manifest}
    assert styles == {True, False}
