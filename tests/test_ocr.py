"""Tests for the optional OCR path.

These tests skip themselves when ``pytesseract`` or the Arabic traineddata are
missing, which is the normal state on a machine that only wants the default
text layer pipeline.
"""

import pytest

from generator.make_dataset import generate_dataset
from invoice_extractor.ocr import tesseract_status


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    out = tmp_path_factory.mktemp("ocr")
    return out, generate_dataset(1, out)


def test_status_reports_a_reason_when_ocr_is_missing():
    status = tesseract_status()
    assert set(status) >= {"available", "reason"}
    if not status["available"]:
        assert status["reason"]


def test_ocr_path_runs_or_explains_itself(dataset):
    out, manifest = dataset
    status = tesseract_status()
    if not status["available"]:
        pytest.skip(f"OCR not available here: {status['reason']}")

    from invoice_extractor import extract_invoice_ocr

    invoice = extract_invoice_ocr(manifest[0]["pdf"], dpi=200)
    # OCR is best effort: assert only that something usable came back.
    assert invoice.source.endswith("(ocr)")
    assert invoice.invoice_number or invoice.items
