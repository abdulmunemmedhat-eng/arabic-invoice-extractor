"""Tests for the normalisation helpers."""

from datetime import date
from decimal import Decimal

import pytest

from invoice_extractor.normalize import (
    clean,
    deshape,
    fold,
    parse_date,
    parse_number,
    reorder_visual_line,
    reverse_rtl_token,
    to_ascii_digits,
)


def test_arabic_indic_digits_become_ascii():
    assert to_ascii_digits("١٢٣٤٥٦٧٨٩٠") == "1234567890"
    assert to_ascii_digits("فاتورة ١٠٠١") == "فاتورة 1001"


def test_clean_drops_tatweel_and_bidi_marks():
    assert clean("فا\u0640\u0640تورة\u200f") == "فاتورة"
    assert clean("  الإجمالي   المستحق ") == "الإجمالي المستحق"


def test_deshape_maps_presentation_forms_back_to_letters():
    assert deshape("ﻓﺎﺗﻮﺭﺓ") == "فاتورة"
    assert deshape("ﺍﻹﺟﻤﺎﻟﻲ") == "الإجمالي"
    # lam-alef is a single glyph in the shaped text and expands to two letters
    assert deshape("ﻼ") == "لا"


def test_deshape_leaves_plain_text_alone():
    assert deshape("فاتورة 1001") == "فاتورة 1001"


def test_fold_makes_spelling_variants_compare_equal():
    assert fold("الإجمالي") == fold("الاجمالي")
    assert fold("شركة") == fold("شركه")
    assert fold("١٢٣") == fold("123")


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("1,234.50", Decimal("1234.50")),
        ("١٬٢٣٤٫٥٠", Decimal("1234.50")),
        ("1234.5 ج.م", Decimal("1234.5")),
        ("EGP 1,000", Decimal("1000")),
        ("1.234,50", Decimal("1234.50")),
        ("(14%)", Decimal("14")),
        ("-250.00", Decimal("-250.00")),
        ("لا يوجد", None),
        ("", None),
    ],
)
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("2026-03-15", date(2026, 3, 15)),
        ("15/03/2026", date(2026, 3, 15)),
        ("١٥/٠٣/٢٠٢٦", date(2026, 3, 15)),
        ("15.03.2026", date(2026, 3, 15)),
        ("١٥ مارس ٢٠٢٦", date(2026, 3, 15)),
        ("15 مارس 2026", date(2026, 3, 15)),
        ("التاريخ: 05 أغسطس 2026", date(2026, 8, 5)),
        ("31/02/2026", None),
        ("لا يوجد تاريخ", None),
    ],
)
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_reverse_rtl_token_flips_arabic_only():
    # tokens extracted from a shaped PDF come out in visual order
    assert reverse_rtl_token("ﺓﺭﻮﺗﺎﻓ") == "فاتورة"
    # numbers and Latin words already read correctly
    assert reverse_rtl_token("1,234.50") == "1,234.50"
    assert reverse_rtl_token("EGP") == "EGP"
    # Arabic punctuation that sticks to the word follows it
    assert reverse_rtl_token(":ﻲﻟﺎﻤﺟﻹﺍ") == "الإجمالي:"


def test_reorder_visual_line_reads_right_to_left():
    # tokens arrive already sorted from the right margin to the left margin
    tokens = [":ﻲﻟﺎﻤﺟﻹﺍ", "1234.50", "ﻡ.ﺝ"]
    assert reorder_visual_line(tokens) == "الإجمالي: 1234.50 ج.م"
