"""The baseline has to make a real attempt at every field it reports.

The customer name used to be hard-coded to ``""``, which made its 0% a result
of the code rather than of the Arabic handling the baseline lacks.  These tests
pin the attempt itself.
"""

from generator.make_dataset import generate_dataset
from evaluation.baseline import CUSTOMER_LABEL, _after_label, extract_naive


def test_customer_label_lookup_returns_the_name_after_the_label():
    lines = ["بيانات العميل", "اسم العميل: شركة النور للتجارة", "القاهرة"]
    assert _after_label(lines, CUSTOMER_LABEL) == "شركة النور للتجارة"


def test_customer_label_lookup_accepts_the_shorter_labels():
    assert _after_label(["العميل - مؤسسة الأمل"], CUSTOMER_LABEL) == "مؤسسة الأمل"
    assert _after_label(["المشتري: شركة الرواد"], CUSTOMER_LABEL) == "شركة الرواد"


def test_baseline_really_runs_the_lookup_on_a_generated_invoice(tmp_path):
    """On shaped text the attempt finds nothing - that is the honest 0%."""
    manifest = generate_dataset(1, tmp_path)
    result = extract_naive(manifest[0]["pdf"])
    assert set(result) >= {"customer_name", "vendor_name", "total"}
    assert isinstance(result["customer_name"], str)
