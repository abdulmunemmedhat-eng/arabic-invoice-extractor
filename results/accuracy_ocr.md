# Extraction accuracy

Evaluated on 30 synthetic invoices. 0 invoices were extracted with every field correct.

`Exact match` below is normalization-aware: both values pass through `invoice_extractor.normalize.fold` before they are compared, which unifies the alef/hamza shapes (`أ إ آ` -> `ا`), `ة`/`ه` and `ى`/`ي`, maps Arabic-Indic digits to ASCII, and drops diacritics, punctuation and extra spaces. It is not a byte-for-byte comparison.

## Invoice fields

| Field | Type | Normalization-aware exact match | F1 |
| --- | --- | --- | --- |
| `invoice_number` | text | 5/30 (16.7%) | 0.244 |
| `invoice_date` | text | 15/30 (50.0%) | 0.667 |
| `vendor_name` | text | 0/30 (0.0%) | 0.424 |
| `vendor_tax_id` | tax id | 13/30 (43.3%) | 0.537 |
| `customer_name` | text | 0/30 (0.0%) | 0.620 |
| `currency` | text | 23/30 (76.7%) | 0.868 |
| `subtotal` | money | 1/30 (3.3%) | 0.041 |
| `tax_amount` | money | 0/30 (0.0%) | 0.000 |
| `total` | money | 1/30 (3.3%) | 0.036 |

## Line items

111 item rows, 0 of them fully correct (0.0%).

| Field | Type | Normalization-aware exact match | F1 |
| --- | --- | --- | --- |
| `description` | text | 0/111 (0.0%) | 0.151 |
| `quantity` | number | 19/111 (17.1%) | 0.434 |
| `unit_price` | money | 4/111 (3.6%) | 0.126 |
| `line_total` | money | 2/111 (1.8%) | 0.070 |
