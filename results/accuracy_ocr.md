# Extraction accuracy

Evaluated on 30 synthetic invoices. 2 invoices had all nine header fields correct; 0 of 111 item rows were fully correct.

`Exact match` below is normalization-aware: both values pass through `invoice_extractor.normalize.fold` before they are compared, which unifies the alef/hamza shapes (`أ إ آ` -> `ا`), `ة`/`ه` and `ى`/`ي`, maps Arabic-Indic digits to ASCII, and drops diacritics, punctuation and extra spaces. It is not a byte-for-byte comparison.

OCR configuration: tesseract 4.1.1, language `ara+eng`, preprocessing `otsu`, 300 dpi, `--psm 6`.
The OCR line is split into segments at the field labels before parsing, which is what keeps a value from swallowing the next block on the row.

## Invoice fields

| Field | Type | Normalization-aware exact match | F1 |
| --- | --- | --- | --- |
| `invoice_number` | text | 5/30 (16.7%) | 0.250 |
| `invoice_date` | text | 12/30 (40.0%) | 0.574 |
| `vendor_name` | text | 8/30 (26.7%) | 0.386 |
| `vendor_tax_id` | tax id | 13/30 (43.3%) | 0.557 |
| `customer_name` | text | 26/30 (86.7%) | 0.953 |
| `currency` | text | 24/30 (80.0%) | 0.889 |
| `subtotal` | money | 15/30 (50.0%) | 0.612 |
| `tax_amount` | money | 13/30 (43.3%) | 0.448 |
| `total` | money | 10/30 (33.3%) | 0.364 |

## Line items

111 item rows, 0 of them fully correct (0.0%).

| Field | Type | Normalization-aware exact match | F1 |
| --- | --- | --- | --- |
| `description` | text | 0/111 (0.0%) | 0.172 |
| `quantity` | number | 29/111 (26.1%) | 0.510 |
| `unit_price` | money | 28/111 (25.2%) | 0.510 |
| `line_total` | money | 28/111 (25.2%) | 0.510 |
