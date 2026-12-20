# Extraction accuracy

Evaluated on 30 synthetic invoices. 30 invoices had all nine header fields correct; 111 of 111 item rows were fully correct.

`Exact match` below is normalization-aware: both values pass through `invoice_extractor.normalize.fold` before they are compared, which unifies the alef/hamza shapes (`أ إ آ` -> `ا`), `ة`/`ه` and `ى`/`ي`, maps Arabic-Indic digits to ASCII, and drops diacritics, punctuation and extra spaces. It is not a byte-for-byte comparison.

## Invoice fields

| Field | Type | Normalization-aware exact match | F1 |
| --- | --- | --- | --- |
| `invoice_number` | text | 30/30 (100.0%) | 1.000 |
| `invoice_date` | text | 30/30 (100.0%) | 1.000 |
| `vendor_name` | text | 30/30 (100.0%) | 1.000 |
| `vendor_tax_id` | tax id | 30/30 (100.0%) | 1.000 |
| `customer_name` | text | 30/30 (100.0%) | 1.000 |
| `currency` | text | 30/30 (100.0%) | 1.000 |
| `subtotal` | money | 30/30 (100.0%) | 1.000 |
| `tax_amount` | money | 30/30 (100.0%) | 1.000 |
| `total` | money | 30/30 (100.0%) | 1.000 |

## Line items

111 item rows, 111 of them fully correct (100.0%).

| Field | Type | Normalization-aware exact match | F1 |
| --- | --- | --- | --- |
| `description` | text | 111/111 (100.0%) | 1.000 |
| `quantity` | number | 111/111 (100.0%) | 1.000 |
| `unit_price` | money | 111/111 (100.0%) | 1.000 |
| `line_total` | money | 111/111 (100.0%) | 1.000 |

## Baseline comparison

The same fields, extracted by the naive approach in `evaluation/baseline.py` (raw `pdfplumber` text, ASCII regexes, no RTL reconstruction, no digit normalisation, no table detection):

| Field | Naive baseline | This pipeline |
| --- | --- | --- |
| `invoice_number` | 100.0% | 100.0% |
| `invoice_date` | 50.0% | 100.0% |
| `vendor_name` | 0.0% | 100.0% |
| `vendor_tax_id` | 50.0% | 100.0% |
| `customer_name` | 0.0% | 100.0% |
| `currency` | 33.3% | 100.0% |
| `subtotal` | 0.0% | 100.0% |
| `tax_amount` | 0.0% | 100.0% |
| `total` | 0.0% | 100.0% |
| items `description` | 0.0% | 100.0% |
| items `quantity` | 0.0% | 100.0% |
| items `unit_price` | 0.0% | 100.0% |
| items `line_total` | 0.0% | 100.0% |
