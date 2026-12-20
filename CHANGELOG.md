# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-12-20

### Added

- Optional OCR path (`invoice_extractor/ocr.py`), off by default: rasterises a
  page with pdfplumber, sends it to Tesseract, and fails soft with a reason
  string when Tesseract or the Arabic data is missing.
- Six image preprocessing modes for the OCR path (`none`, `gray`, `otsu`,
  `lines`, `band`, `band+lines`), selectable with `--ocr-preprocess`.
- `--ocr-lang` and `--ocr-limit` on `run.py`, and `results/accuracy_ocr.md` /
  `results/accuracy_ocr.json` for the OCR run.
- `tests/test_ocr_preprocess.py`, which pins the segment split and the
  preprocessing modes.

### Changed

- The OCR line is split into segments at the field labels before parsing, so a
  value no longer swallows the next block on the row. The split is
  unconditional and applies to every OCR run.
- OCR accuracy on the committed 30 invoices at 300 dpi (Tesseract 4.1.1), best
  value per field across the settings tested: `customer_name` 0.0% -> 90.0%
  (86.7% with the Otsu threshold), `subtotal` 3.3% -> 50.0%, `tax_amount` 0.0%
  -> 43.3%, `total` 3.3% -> 33.3%.
- The gains are a trade, not a ladder: `ara+eng` buys the header money fields
  and the currency (76.7% -> 86.7%) and costs the date (50.0% -> 36.7%); the
  Otsu threshold buys the items table and costs the vendor name (36.7% ->
  26.7%) and the currency (86.7% -> 80.0%). The README documents each column
  and what each setting is good for.

The text-layer path is unchanged: same parsers, same defaults, 100% on the
committed dataset before and after this work, and no OCR code is reachable from
it.
