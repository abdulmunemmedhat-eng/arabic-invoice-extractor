"""Regenerate the images used by the README (developer helper).

    python tools/make_assets.py

Requires the optional extras ``matplotlib`` and ``pypdfium2`` (the latter comes
with pdfplumber).  The images are committed to ``assets/`` so a reader of the
repository never has to run this.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from invoice_extractor.ocr import render_page_png  # noqa: E402

ASSETS = ROOT / "assets"
RESULTS = ROOT / "results" / "accuracy.json"


def render_previews() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    for stem, name in (("invoice_001", "invoice_preview.png"), ("invoice_002", "invoice_preview_arabic_digits.png")):
        source = ROOT / "data" / "pdf" / f"{stem}.pdf"
        if not source.exists():
            print(f"skipping {stem}: run `python run.py` first")
            continue
        render_page_png(str(source), ASSETS / name, dpi=130)
        print(f"wrote {ASSETS / name}")


def render_accuracy_chart() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if not RESULTS.exists():
        print("skipping chart: run `python run.py` first")
        return
    report = json.loads(RESULTS.read_text(encoding="utf-8"))
    baseline = report.get("baseline", {"fields": {}, "items": {"fields": {}}})

    labels: list[str] = []
    ours: list[float] = []
    naive: list[float] = []
    for field, score in report["fields"].items():
        labels.append(field)
        ours.append(score["accuracy"] * 100)
        naive.append(baseline["fields"].get(field, {}).get("accuracy", 0.0) * 100)
    for field, score in report["items"]["fields"].items():
        labels.append(f"item.{field}")
        ours.append(score["accuracy"] * 100)
        naive.append(baseline["items"]["fields"].get(field, {}).get("accuracy", 0.0) * 100)

    height = max(3.6, 0.42 * len(labels))
    figure, axis = plt.subplots(figsize=(8.4, height))
    positions = range(len(labels))
    axis.barh([p + 0.2 for p in positions], ours, height=0.38, color="#1B3A6B", label="this pipeline")
    axis.barh([p - 0.2 for p in positions], naive, height=0.38, color="#C6CED8", label="naive baseline")
    axis.set_yticks(list(positions))
    axis.set_yticklabels(labels, fontsize=9)
    axis.invert_yaxis()
    axis.set_xlim(0, 105)
    axis.set_xlabel("normalization-aware exact match (%)", fontsize=9)
    axis.set_title(f"Field level accuracy on {report['invoices']} synthetic Arabic invoices", fontsize=11)
    axis.legend(
        fontsize=8.5,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.09),
        ncol=2,
        frameon=False,
    )
    for spine in ("top", "right"):
        axis.spines[spine].set_visible(False)
    axis.grid(axis="x", color="#E4E8ED", linewidth=0.7)
    axis.set_axisbelow(True)
    figure.tight_layout()
    figure.savefig(ASSETS / "accuracy_chart.png", dpi=160)
    print(f"wrote {ASSETS / 'accuracy_chart.png'}")


if __name__ == "__main__":
    render_previews()
    render_accuracy_chart()
