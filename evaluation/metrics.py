"""Score extracted invoices against the generated ground truth.

Two numbers are reported per field:

``normalization-aware exact match``
    the share of invoices (or item rows) where the field is right.  "Exact"
    is not a byte comparison: both sides go through
    :func:`invoice_extractor.normalize.fold` first, so hamza/alef shapes,
    ``ة``/``ه``, ``ى``/``ي`` and Arabic-Indic digits do not count as a
    difference, and neither does punctuation or spacing.  The field is still
    compared as a whole: one wrong word is a miss.

``F1``
    for text fields, a token level F1 (how many of the words are right, in
    order-free terms); for numeric fields, a multiset F1 over all values of
    that field in the dataset.  F1 gives partial credit that plain exact match
    cannot: an invoice whose only mistake is one item price still contributes
    the rest of its numbers.
"""

from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal, InvalidOperation

from invoice_extractor.normalize import fold

HEADER_FIELDS = (
    ("invoice_number", "text"),
    ("invoice_date", "text"),
    ("vendor_name", "text"),
    ("vendor_tax_id", "tax id"),
    ("customer_name", "text"),
    ("currency", "text"),
    ("subtotal", "money"),
    ("tax_amount", "money"),
    ("total", "money"),
)

ITEM_FIELDS = (
    ("description", "text"),
    ("quantity", "number"),
    ("unit_price", "money"),
    ("line_total", "money"),
)


def _as_text(value) -> str:
    return fold("" if value is None else str(value))


def _as_id(value) -> str:
    return re.sub(r"\D", "", "" if value is None else str(value))


def _as_money(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _normalise(field: str, value):
    if field == "vendor_tax_id":
        return _as_id(value)
    if field in ("subtotal", "tax_amount", "total", "unit_price", "line_total"):
        return _as_money(value)
    if field == "quantity":
        number = _as_money(value)
        return None if number is None else number.normalize()
    return _as_text(value)


def _token_f1(gold_texts: list[str], predicted_texts: list[str]) -> float:
    gold: Counter[str] = Counter()
    predicted: Counter[str] = Counter()
    for text in gold_texts:
        gold.update(_as_text(text).split())
    for text in predicted_texts:
        predicted.update(_as_text(text).split())
    if not gold and not predicted:
        return 1.0
    matched = sum((gold & predicted).values())
    if not matched:
        return 0.0
    precision = matched / sum(predicted.values())
    recall = matched / sum(gold.values())
    return 2 * precision * recall / (precision + recall)


def _multiset_f1(gold_values: list, predicted_values: list) -> float:
    gold = Counter(v for v in gold_values if v is not None)
    predicted = Counter(v for v in predicted_values if v is not None)
    if not gold and not predicted:
        return 1.0
    matched = sum((gold & predicted).values())
    if not matched:
        return 0.0
    precision = matched / max(sum(predicted.values()), 1)
    recall = matched / max(sum(gold.values()), 1)
    return 2 * precision * recall / (precision + recall)


def _score_field(field: str, gold: list, predicted: list) -> dict[str, float]:
    normalised_gold = [_normalise(field, value) for value in gold]
    normalised_pred = [_normalise(field, value) for value in predicted]
    correct = sum(1 for g, p in zip(normalised_gold, normalised_pred) if g == p and g is not None)
    total = len(gold)
    if field in ("subtotal", "tax_amount", "total", "unit_price", "line_total", "quantity"):
        f1 = _multiset_f1(normalised_gold, normalised_pred)
    else:
        f1 = _token_f1([str(v) for v in gold], [str(v) for v in predicted])
    return {
        "correct": correct,
        "total": total,
        "accuracy": correct / total if total else 0.0,
        "f1": f1,
    }


def evaluate(pairs: list[tuple[dict, dict]]) -> dict:
    """Score ``(ground_truth, prediction)`` pairs."""
    header_gold = {field: [] for field, _ in HEADER_FIELDS}
    header_pred = {field: [] for field, _ in HEADER_FIELDS}
    item_gold = {field: [] for field, _ in ITEM_FIELDS}
    item_pred = {field: [] for field, _ in ITEM_FIELDS}

    fully_correct = 0
    item_rows = 0
    item_rows_exact = 0
    per_invoice: list[dict] = []

    for gold, predicted in pairs:
        invoice_ok = True
        for field, _ in HEADER_FIELDS:
            header_gold[field].append(gold.get(field))
            header_pred[field].append(predicted.get(field))
            if _normalise(field, gold.get(field)) != _normalise(field, predicted.get(field)):
                invoice_ok = False

        gold_items = gold.get("items") or []
        pred_items = predicted.get("items") or []
        for position in range(max(len(gold_items), len(pred_items))):
            gold_item = gold_items[position] if position < len(gold_items) else {}
            pred_item = pred_items[position] if position < len(pred_items) else {}
            row_ok = True
            for field, _ in ITEM_FIELDS:
                item_gold[field].append(gold_item.get(field))
                item_pred[field].append(pred_item.get(field))
                if _normalise(field, gold_item.get(field)) != _normalise(field, pred_item.get(field)):
                    row_ok = False
            item_rows += 1
            item_rows_exact += 1 if row_ok else 0

        if invoice_ok:
            fully_correct += 1
        per_invoice.append(
            {
                "file": gold.get("file") or predicted.get("source", ""),
                "all_fields_correct": invoice_ok,
            }
        )

    return {
        "invoices": len(pairs),
        "invoices_fully_correct": fully_correct,
        "fields": {field: _score_field(field, header_gold[field], header_pred[field]) for field, _ in HEADER_FIELDS},
        "items": {
            "rows": item_rows,
            "rows_exact": item_rows_exact,
            "fields": {field: _score_field(field, item_gold[field], item_pred[field]) for field, _ in ITEM_FIELDS},
        },
        "per_invoice": per_invoice,
    }


def render_markdown(report: dict, extra_lines: list[str] | None = None) -> str:
    """Render the report as the table that ships in ``results/accuracy.md``."""
    lines: list[str] = []
    lines.append("# Extraction accuracy")
    lines.append("")
    lines.append(
        f"Evaluated on {report['invoices']} synthetic invoices. "
        f"{report['invoices_fully_correct']} invoices had all nine header fields correct; "
        f"{report['items']['rows_exact']} of {report['items']['rows']} item rows were fully correct."
    )
    lines.append("")
    lines.append(
        "`Exact match` below is normalization-aware: both values pass through "
        "`invoice_extractor.normalize.fold` before they are compared, which unifies the "
        "alef/hamza shapes (`أ إ آ` -> `ا`), `ة`/`ه` and `ى`/`ي`, maps Arabic-Indic digits "
        "to ASCII, and drops diacritics, punctuation and extra spaces. It is not a "
        "byte-for-byte comparison."
    )
    lines.append("")
    if extra_lines:
        lines.extend(extra_lines)
        lines.append("")

    lines.append("## Invoice fields")
    lines.append("")
    lines.append("| Field | Type | Normalization-aware exact match | F1 |")
    lines.append("| --- | --- | --- | --- |")
    for field, kind in HEADER_FIELDS:
        score = report["fields"][field]
        lines.append(
            f"| `{field}` | {kind} | {score['correct']}/{score['total']} "
            f"({score['accuracy'] * 100:.1f}%) | {score['f1']:.3f} |"
        )

    lines.append("")
    lines.append("## Line items")
    lines.append("")
    lines.append(
        f"{report['items']['rows']} item rows, "
        f"{report['items']['rows_exact']} of them fully correct "
        f"({report['items']['rows_exact'] / max(report['items']['rows'], 1) * 100:.1f}%)."
    )
    lines.append("")
    lines.append("| Field | Type | Normalization-aware exact match | F1 |")
    lines.append("| --- | --- | --- | --- |")
    for field, kind in ITEM_FIELDS:
        score = report["items"]["fields"][field]
        lines.append(
            f"| `{field}` | {kind} | {score['correct']}/{score['total']} "
            f"({score['accuracy'] * 100:.1f}%) | {score['f1']:.3f} |"
        )
    lines.append("")
    baseline = report.get("baseline")
    if baseline:
        lines.append("## Baseline comparison")
        lines.append("")
        lines.append(
            "The same fields, extracted by the naive approach in `evaluation/baseline.py` "
            "(raw `pdfplumber` text, ASCII regexes, no RTL reconstruction, no digit normalisation, "
            "no table detection):"
        )
        lines.append("")
        lines.append("| Field | Naive baseline | This pipeline |")
        lines.append("| --- | --- | --- |")
        for field, _ in HEADER_FIELDS:
            naive = baseline["fields"][field]["accuracy"] * 100
            ours = report["fields"][field]["accuracy"] * 100
            lines.append(f"| `{field}` | {naive:.1f}% | {ours:.1f}% |")
        for field, _ in ITEM_FIELDS:
            naive = baseline["items"]["fields"][field]["accuracy"] * 100
            ours = report["items"]["fields"][field]["accuracy"] * 100
            lines.append(f"| items `{field}` | {naive:.1f}% | {ours:.1f}% |")
        lines.append("")
    return "\n".join(lines)
