"""Generate the dataset, extract every invoice, score the results, write reports.

    python run.py

That single command regenerates ``data/`` (30 PDFs + ground truth), extracts
them into ``results/extracted/``, writes the CSV exports and rewrites
``results/accuracy.md`` and ``results/accuracy.json``.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from evaluation.baseline import extract_naive
from evaluation.metrics import evaluate, render_markdown
from generator.make_dataset import generate_dataset
from invoice_extractor import (
    extract_invoice,
    invoice_to_json,
    write_invoices_csv,
    write_items_csv,
)
from invoice_extractor.ocr import PREPROCESS_MODES, tesseract_status


def _load_ground_truth(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=30, help="number of invoices to generate (default: 30)")
    parser.add_argument("--data", default="data", help="dataset directory (default: data)")
    parser.add_argument("--results", default="results", help="results directory (default: results)")
    parser.add_argument("--seed", type=int, default=2026, help="random seed (default: 2026)")
    parser.add_argument("--ocr", action="store_true", help="also score the optional OCR path")
    parser.add_argument("--ocr-limit", type=int, default=10, help="invoices to score with OCR (default: 10)")
    parser.add_argument(
        "--ocr-preprocess",
        default="none",
        choices=PREPROCESS_MODES,
        help="image pipeline for the OCR path (default: none, the page as rendered)",
    )
    parser.add_argument("--ocr-lang", default="ara", help="tesseract language(s), e.g. 'ara' or 'ara+eng' (default: ara)")
    args = parser.parse_args()

    data_dir = Path(args.data)
    results_dir = Path(args.results)
    started = time.time()

    print(f"[1/4] generating {args.count} synthetic invoices into {data_dir}/ ...")
    manifest = generate_dataset(args.count, data_dir, seed=args.seed)
    print(f"      {len(manifest)} PDFs and ground truth files written")

    print("[2/4] extracting the PDF text layer ...")
    extracted_dir = results_dir / "extracted"
    pairs: list[tuple[dict, dict]] = []
    exported: list[tuple[str, object]] = []
    for entry in manifest:
        pdf_path = Path(entry["pdf"])
        invoice = extract_invoice(str(pdf_path))
        invoice_to_json(invoice, extracted_dir / f"{entry['stem']}.json")
        gold = _load_ground_truth(Path(entry["ground_truth"]))
        gold["file"] = pdf_path.name
        pairs.append((gold, invoice.to_dict()))
        exported.append((pdf_path.name, invoice))
    print(f"      {len(pairs)} invoices extracted")

    print("[3/4] writing CSV exports ...")
    invoices_csv = write_invoices_csv(exported, results_dir / "invoices.csv")
    items_csv = write_items_csv(exported, results_dir / "items.csv")
    print(f"      {invoices_csv}  {items_csv}")

    print("[4/4] scoring ...")
    report = evaluate(pairs)
    baseline_pairs = [(gold, extract_naive(str(Path(entry["pdf"])))) for (gold, _), entry in zip(pairs, manifest)]
    report["baseline"] = evaluate(baseline_pairs)
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "accuracy.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (results_dir / "accuracy.md").write_text(render_markdown(report), encoding="utf-8")

    if args.ocr:
        _score_ocr(manifest, results_dir, args.ocr_limit, args.ocr_preprocess, args.ocr_lang)

    _print_summary(report)
    print(f"\ndone in {time.time() - started:.1f}s - see {results_dir}/accuracy.md")
    return 0


def _score_ocr(
    manifest: list[dict],
    results_dir: Path,
    limit: int,
    preprocess: str = "none",
    lang: str = "ara",
) -> None:
    status = tesseract_status(lang)
    if not status["available"]:
        print(f"      OCR skipped: {status['reason']}")
        return
    from invoice_extractor import extract_invoice_ocr

    print(
        f"      OCR path: scoring {min(limit, len(manifest))} invoices with tesseract "
        f"{status.get('version', '')} (lang={lang}, preprocess={preprocess}, dpi=300)"
    )
    pairs: list[tuple[dict, dict]] = []
    for entry in manifest[:limit]:
        gold = _load_ground_truth(Path(entry["ground_truth"]))
        gold["file"] = Path(entry["pdf"]).name
        try:
            invoice = extract_invoice_ocr(entry["pdf"], lang=lang, preprocess=preprocess)
        except RuntimeError as error:
            print(f"      OCR skipped: {error}")
            return
        pairs.append((gold, invoice.to_dict()))
    report = evaluate(pairs)
    (results_dir / "accuracy_ocr.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    config_note = [
        f"OCR configuration: tesseract {status.get('version', '')}, language `{lang}`, "
        f"preprocessing `{preprocess}`, 300 dpi, `--psm 6`.",
        "The OCR line is split into segments at the field labels before parsing, "
        "which is what keeps a value from swallowing the next block on the row.",
    ]
    (results_dir / "accuracy_ocr.md").write_text(render_markdown(report, config_note), encoding="utf-8")
    print(f"      OCR accuracy written to {results_dir}/accuracy_ocr.md")


def _print_summary(report: dict) -> None:
    print()
    print(f"  invoices            : {report['invoices']}")
    print(f"  fully correct       : {report['invoices_fully_correct']}")
    print(f"  {'field':<18}{'exact':>10}{'f1':>8}")
    for field, score in report["fields"].items():
        print(f"  {field:<18}{score['accuracy'] * 100:>9.1f}%{score['f1']:>8.3f}")
    print("  --- line items ---")
    for field, score in report["items"]["fields"].items():
        print(f"  {field:<18}{score['accuracy'] * 100:>9.1f}%{score['f1']:>8.3f}")


if __name__ == "__main__":
    raise SystemExit(main())
