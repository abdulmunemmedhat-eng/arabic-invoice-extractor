"""Text, number and date normalisation for Arabic invoices.

Everything here is dependency free so that the generator, the extractor and the
tests can share the same rules.

Three different jobs are kept apart on purpose:

``clean``     small, safe repairs that keep the text readable (ASCII digits,
              no tatweel, no bidi control marks, single spaces).
``fold``      aggressive folding used *only* to compare two strings.
``parse_*``   value parsers (money, percentages, dates).

The ``reorder`` helpers deal with the second problem of Arabic PDFs: the text
layer of most Arabic documents is stored in *visual* order (left to right, the
way the glyphs were painted), so a line has to be read right to left and each
Arabic run has to be flipped back before it makes sense.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

ARABIC_INDIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
EXTENDED_ARABIC_INDIC_DIGITS = "۰۱۲۳۴۵۶۷۸۹"

_DIGIT_TABLE = {ord(c): str(i) for i, c in enumerate(ARABIC_INDIC_DIGITS)}
_DIGIT_TABLE.update({ord(c): str(i) for i, c in enumerate(EXTENDED_ARABIC_INDIC_DIGITS)})

# Characters that carry no visible meaning for extraction.
_INVISIBLE = {
    ord(c): None
    for c in "\u200b\u200c\u200d\u200e\u200f\u061c\ufeff\u0640\u202a\u202b\u202c"
}

_ARABIC_LETTER = re.compile(r"[\u0620-\u064a\u066e-\u06d3\u06fa-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
_LATIN_OR_DIGIT = re.compile(r"[0-9A-Za-z]")
# A "run" that belongs to the right-to-left side of the text: Arabic letters,
# Arabic punctuation and the neutral marks that glue them to a number.
_ARABIC_RUN = re.compile(
    r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff:،؛؟.()]+"
)

ARABIC_MONTHS = {
    "يناير": 1, "فبراير": 2, "مارس": 3, "ابريل": 4, "أبريل": 4, "ابريل": 4,
    "إبريل": 4, "مايو": 5, "يونيو": 6, "يونيه": 6, "يوليو": 7, "يوليه": 7,
    "اغسطس": 8, "أغسطس": 8, "إغسطس": 8, "سبتمبر": 9, "اكتوبر": 10,
    "أكتوبر": 10, "إكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12,
}

_MONTH_PATTERN = "|".join(sorted(ARABIC_MONTHS, key=len, reverse=True))


# --------------------------------------------------------------------------- #
# character level
# --------------------------------------------------------------------------- #
def to_ascii_digits(text: str) -> str:
    """Map Arabic-Indic digits (٠١٢…) and their extended forms to 0-9."""
    return text.translate(_DIGIT_TABLE)


def deshape(text: str) -> str:
    """Turn Arabic presentation forms back into base letters.

    PDF text layers often store the *shaped* glyphs (U+FEDF ``ﻟ`` and friends).
    Unicode gives every one of them a compatibility decomposition, so the
    mapping is mechanical: ``ﻼ`` -> ``لا``, ``ﻓ`` -> ``ف`` and so on.
    """
    if not any(0xFB50 <= ord(ch) <= 0xFEFF for ch in text):
        return text
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 0xFB50 <= code <= 0xFEFF:
            decomposition = unicodedata.decomposition(ch)
            if decomposition and not decomposition.startswith("<compat>"):
                parts = [p for p in decomposition.split() if not p.startswith("<")]
                if parts:
                    out.append("".join(chr(int(p, 16)) for p in parts))
                    continue
        out.append(ch)
    return "".join(out)


def clean(text: str) -> str:
    """Small, safe repairs: digits, invisible marks, whitespace."""
    if not text:
        return ""
    text = text.translate(_INVISIBLE)
    text = to_ascii_digits(text)
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def fold(text: str) -> str:
    """Aggressive folding for comparisons only (never for output).

    Removes diacritics, unifies alef/ya/ta-marbuta shapes and punctuation, so
    ``الإجمالي`` and ``الاجمالي`` compare equal.
    """
    if not text:
        return ""
    text = clean(text).lower()
    text = re.sub(r"[\u064b-\u0652\u0670\u0640]", "", text)
    text = re.sub(r"[أإآٱ]", "ا", text)
    text = text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# --------------------------------------------------------------------------- #
# visual order -> logical order
# --------------------------------------------------------------------------- #
def reverse_rtl_token(token: str) -> str:
    """Flip one token that was extracted in visual order.

    Tokens without Arabic letters (``1,234.50``, ``A4``, ``EGP``) are left
    alone: numbers are laid out left to right even inside Arabic text, so they
    already read correctly.  Tokens that mix both are handled run by run, which
    is an approximation and is listed under known limitations.
    """
    if not token or not _ARABIC_LETTER.search(token):
        return token
    if not _LATIN_OR_DIGIT.search(token):
        return deshape(token[::-1])
    return _ARABIC_RUN.sub(lambda m: deshape(m.group(0)[::-1]), token)


def contains_arabic(text: str) -> bool:
    """True when the string holds at least one Arabic letter."""
    return bool(_ARABIC_LETTER.search(text))


def reorder_visual_line(tokens: list[str]) -> str:
    """Join tokens that were already sorted right-to-left, flipping each one."""
    return " ".join(reverse_rtl_token(t) for t in tokens if t)


# --------------------------------------------------------------------------- #
# numbers and dates
# --------------------------------------------------------------------------- #
_CURRENCY_NOISE = re.compile(
    r"(?:جنيه\s*مصري|جنيها|جنيه|ج\s*\.\s*م|جم|EGP|LE|L\.E)\b", re.IGNORECASE
)


def parse_number(value) -> Decimal | None:
    """Parse a money/number cell that may use Arabic digits and separators.

    Accepts ``1,234.50``, ``١٬٢٣٤٫٥٠``, ``1234.5 ج.م``, ``(14%)`` and returns
    a :class:`~decimal.Decimal`, or ``None`` when nothing numeric is left.
    """
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    text = clean(str(value))
    text = _CURRENCY_NOISE.sub(" ", text)
    text = text.replace("%", " ").replace("\u066a", " ")
    text = text.replace("\u066c", "").replace("\u066b", ".")
    text = text.replace("\u060c", ",")
    text = re.sub(r"[^\d.,\-]", "", text)
    if not re.search(r"\d", text):
        return None
    negative = text.startswith("-")
    text = text.strip("-")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):  # 1.234,50
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        head, _, tail = text.rpartition(",")
        if len(tail) == 3 and head and tail.isdigit():  # 1,234
            text = text.replace(",", "")
        else:  # 1,5
            text = text.replace(",", ".")
    text = text.replace(",", "")
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return -number if negative else number


def parse_date(text: str) -> date | None:
    """Parse the date formats used on Egyptian invoices.

    Handles ``2026-03-15``, ``15/03/2026``, ``١٥ مارس ٢٠٢٦`` and
    ``15 مارس 2026``; returns ``None`` when no valid date is found.
    """
    if not text:
        return None
    text = clean(text)
    text = re.sub(r"^[^:]*:", " ", text)  # drop a leading "التاريخ:"

    match = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if match:
        year, month, day = (int(g) for g in match.groups())
        return _safe_date(year, month, day)

    match = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", text)
    if match:
        day, month, year = (int(g) for g in match.groups())
        if year < 100:
            year += 2000
        return _safe_date(year, month, day)

    match = re.search(rf"(\d{{1,2}})\s+({_MONTH_PATTERN})\s+(\d{{4}})", text)
    if match:
        day = int(match.group(1))
        month = ARABIC_MONTHS[match.group(2)]
        return _safe_date(int(match.group(3)), month, day)

    match = re.search(rf"({_MONTH_PATTERN})\s+(\d{{1,2}}),?\s+(\d{{4}})", text)
    if match:
        month = ARABIC_MONTHS[match.group(1)]
        return _safe_date(int(match.group(3)), month, int(match.group(2)))
    return None


def _safe_date(year: int, month: int, day: int) -> date | None:
    if not 1990 <= year <= 2100:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None
