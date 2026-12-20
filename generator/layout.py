"""Draw a synthetic Arabic invoice with ReportLab.

ReportLab has no bidi, no Arabic shaping and no automatic font fallback, so
every string is prepared here before it is painted:

1. ``arabic-reshaper`` joins the letters (``ب`` + ``ـ`` + ``ت`` -> ``ﺑﺖ``),
2. ``python-bidi`` puts the runs into visual order,
3. the result is drawn with Amiri, a font that covers Arabic, the Arabic
   presentation forms and Latin, so a single font handles the whole page.

That pipeline is what real Arabic document generators do, and it is also why
the text layer of the produced PDF is stored in visual order - the extractor
has to undo it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .vocab import ARABIC_MONTH_NAMES

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 42.0
RIGHT = PAGE_WIDTH - MARGIN  # 553 pt

FONT_REGULAR = "Amiri"
FONT_BOLD = "Amiri-Bold"
_FONTS_REGISTERED = False

INK = HexColor("#1F2933")
MUTED = HexColor("#5B6770")
LINE = HexColor("#B7C2CC")
SOFT = HexColor("#F3F6F9")
PALETTE = ("#1B3A6B", "#1D5A4B", "#5B2C6F", "#7A3B10")

# Column layout, right to left: (#, description, quantity, unit price, total)
COLUMNS = (
    ("index", "#", 38.0),
    ("description", "الوصف", 258.0),
    ("quantity", "الكمية", 60.0),
    ("unit_price", "سعر الوحدة", 72.0),
    ("line_total", "الإجمالي", 83.0),
)

ASCII_TO_ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
ARABIC_TO_ASCII_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

def register_fonts() -> None:
    """Register the bundled Noto faces once per process."""
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    candidates = [
        Path(__file__).resolve().parent.parent / "fonts",
        Path(__file__).resolve().parent / "fonts",
    ]
    font_dir = next((path for path in candidates if (path / "Amiri-Regular.ttf").exists()), None)
    if font_dir is None:
        raise FileNotFoundError(
            "Arabic font not found. Expected fonts/Amiri-Regular.ttf next to the repo root."
        )
    for name, file_name in ((FONT_REGULAR, "Amiri-Regular.ttf"), (FONT_BOLD, "Amiri-Bold.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(font_dir / file_name)))
    _FONTS_REGISTERED = True


@dataclass(frozen=True)
class Style:
    """Per invoice printing conventions, so the dataset is genuinely varied."""

    arabic_digits: bool
    thousands_sep: str
    decimal_sep: str
    date_format: str  # iso | dmy | dmy_dots | arabic_month
    accent: str


def make_style(index: int) -> Style:
    arabic_digits = index % 2 == 0
    if arabic_digits:
        thousands_sep, decimal_sep = "\u066c", "\u066b"  # ٬ and ٫
    else:
        thousands_sep, decimal_sep = ",", "."
    date_format = ("iso", "dmy", "arabic_month", "dmy_dots")[index % 4]
    return Style(
        arabic_digits=arabic_digits,
        thousands_sep=thousands_sep,
        decimal_sep=decimal_sep,
        date_format=date_format,
        accent=PALETTE[index % len(PALETTE)],
    )


def apply_digit_style(text: str, style: Style) -> str:
    """Keep one invoice internally consistent about which digit shapes it uses."""
    if style.arabic_digits:
        return text.translate(ASCII_TO_ARABIC_DIGITS)
    return text.translate(ARABIC_TO_ASCII_DIGITS)


def fmt_amount(value: Decimal, style: Style) -> str:
    text = f"{value:,.2f}"
    if style.arabic_digits:
        text = text.translate(ASCII_TO_ARABIC_DIGITS)
    return text.replace(",", style.thousands_sep).replace(".", style.decimal_sep)


def fmt_int(value: int, style: Style) -> str:
    return apply_digit_style(str(value), style)


def fmt_date(value: date, style: Style) -> str:
    if style.date_format == "iso":
        text = value.isoformat()
    elif style.date_format == "dmy":
        text = f"{value.day:02d}/{value.month:02d}/{value.year}"
    elif style.date_format == "dmy_dots":
        text = f"{value.day:02d}.{value.month:02d}.{value.year}"
    else:
        text = f"{value.day} {ARABIC_MONTH_NAMES[value.month]} {value.year}"
    return apply_digit_style(text, style)


# --------------------------------------------------------------------------- #
# shaped text
# --------------------------------------------------------------------------- #
_ARABIC_LETTER = re.compile(r"[\u0620-\u064a\u066e-\u06d3\u06fa-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")


def shape(text: str) -> str:
    """Join the letters and put the runs in visual order, ready for painting.

    Strings without a single Arabic letter (``٣٠٠-٤١٢-٥٨٧``, ``2026-02-12``)
    skip the bidi pass entirely: with Arabic-Indic digits it would otherwise
    treat every dashed group as its own number and reverse their order.
    """
    if not text:
        return ""
    reshaped = arabic_reshaper.reshape(text)
    if not _ARABIC_LETTER.search(reshaped):
        # Nothing right-to-left in this string, so there is nothing to reorder.
        return reshaped
    return get_display(reshaped, base_dir="R")


def text_width(text: str, size: float, bold: bool = False) -> float:
    return pdfmetrics.stringWidth(shape(text), FONT_BOLD if bold else FONT_REGULAR, size)


def draw_text(
    canvas_obj: canvas.Canvas,
    x: float,
    y: float,
    text: str,
    size: float,
    bold: bool,
    color,
    anchor: str = "right",
) -> None:
    """Draw one shaped string, anchored right / left / centre."""
    painted = shape(text)
    if not painted:
        return
    font = FONT_BOLD if bold else FONT_REGULAR
    width = pdfmetrics.stringWidth(painted, font, size)
    if anchor == "right":
        cursor = x - width
    elif anchor == "center":
        cursor = x - width / 2
    else:
        cursor = x
    canvas_obj.setFillColor(color)
    canvas_obj.setFont(font, size)
    canvas_obj.drawString(cursor, y, painted)


def wrap(text: str, size: float, max_width: float, bold: bool = False) -> list[str]:
    """Greedy wrap measured on the shaped string, not the logical one."""
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and text_width(candidate, size, bold) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


class Sheet:
    """Drawing helper: anchored Arabic text plus ruled boxes."""

    def __init__(self, canvas_obj: canvas.Canvas, style: Style) -> None:
        self.c = canvas_obj
        self.style = style

    def text(self, x: float, y: float, text: str, size: float = 9.5, bold: bool = False, color=INK, anchor: str = "right") -> None:
        draw_text(self.c, x, y, apply_digit_style(text, self.style), size, bold, color, anchor)

    def rtl(self, x_right: float, y: float, text: str, size: float = 9.5, bold: bool = False, color=INK) -> None:
        self.text(x_right, y, text, size, bold, color, anchor="right")

    def ltr(self, x: float, y: float, text: str, size: float = 9.5, bold: bool = False, color=INK) -> None:
        self.text(x, y, text, size, bold, color, anchor="left")

    def center(self, x: float, y: float, text: str, size: float = 9.5, bold: bool = False, color=INK) -> None:
        self.text(x, y, text, size, bold, color, anchor="center")

    def field(
        self,
        x_right: float,
        y: float,
        label: str,
        value: str,
        size: float = 9.5,
        bold: bool = False,
        color=INK,
        gap: float = 3.5,
    ) -> None:
        """Draw ``label: value`` without letting bidi reorder the value.

        The label and the value are painted as two separate blocks: the label
        right aligned at ``x_right``, the value right aligned just to its left.
        Painting them as one string would make the bidi algorithm treat
        ``300-412-587`` as three numbers and reverse their order.
        """
        label_text = label if label.endswith(":") else f"{label}:"
        self.rtl(x_right, y, label_text, size, bold, color)
        self.rtl(x_right - text_width(label_text, size, bold) - gap, y, value, size, bold, color)

    def box(self, x0: float, y0: float, x1: float, y1: float, fill=None, stroke=LINE, width: float = 0.6) -> None:
        if fill is not None:
            self.c.setFillColor(fill)
        self.c.setStrokeColor(stroke)
        self.c.setLineWidth(width)
        self.c.rect(x0, y0, x1 - x0, y1 - y0, fill=1 if fill is not None else 0, stroke=1)

    def rule(self, x0: float, y0: float, x1: float, y1: float, color=LINE, width: float = 0.6) -> None:
        self.c.setStrokeColor(color)
        self.c.setLineWidth(width)
        self.c.line(x0, y0, x1, y1)


def _draw_header(sheet: Sheet, data: dict[str, Any]) -> None:
    style = sheet.style
    accent = HexColor(style.accent)
    sheet.c.setFillColor(accent)
    sheet.c.rect(0, PAGE_HEIGHT - 78, PAGE_WIDTH, 78, fill=1, stroke=0)
    sheet.rtl(RIGHT, PAGE_HEIGHT - 40, data["vendor"].name, size=16.5, bold=True, color=white)
    sheet.rtl(RIGHT, PAGE_HEIGHT - 60, data["vendor"].address, size=8.6, color=HexColor("#D6E0EA"))
    sheet.ltr(MARGIN, PAGE_HEIGHT - 38, "TAX INVOICE", size=11, bold=True, color=white)
    sheet.ltr(MARGIN, PAGE_HEIGHT - 58, "فاتورة ضريبية", size=9.5, color=HexColor("#D6E0EA"))


def _draw_parties(sheet: Sheet, data: dict[str, Any]) -> float:
    style = sheet.style
    accent = HexColor(style.accent)
    y = PAGE_HEIGHT - 104

    sheet.rtl(RIGHT, y, "بيانات البائع", size=10, bold=True, color=accent)
    sheet.field(RIGHT, y - 16, "اسم البائع", data["vendor"].name)
    sheet.field(RIGHT, y - 31, "الرقم الضريبي", data["vendor"].tax_id)
    sheet.field(RIGHT, y - 46, "الهاتف", data["vendor"].phone)

    sheet.rtl(300, y, "بيانات الفاتورة", size=10, bold=True, color=accent)
    sheet.field(300, y - 16, "رقم الفاتورة", data["invoice_number"])
    sheet.field(300, y - 31, "التاريخ", data["date_text"])
    sheet.field(300, y - 46, "تاريخ الاستحقاق", data["due_text"])
    sheet.field(300, y - 61, "العملة", data["currency"])

    y -= 82
    sheet.rtl(RIGHT, y, "بيانات العميل", size=10, bold=True, color=accent)
    sheet.field(RIGHT, y - 16, "اسم العميل", data["customer"].name)
    sheet.field(RIGHT, y - 31, "الرقم الضريبي للعميل", data["customer"].tax_id)
    sheet.field(300, y - 16, "طريقة السداد", data["payment_method"])
    sheet.field(300, y - 31, "شروط السداد", "خمسة عشر يومًا من تاريخ الإصدار")
    return y - 54


def _column_edges() -> list[float]:
    edges = [RIGHT]
    for _, _, width in COLUMNS:
        edges.append(edges[-1] - width)
    return edges


def _draw_items_table(sheet: Sheet, data: dict[str, Any], y_top: float) -> float:
    style = sheet.style
    accent = HexColor(style.accent)
    edges = _column_edges()
    header_height = 24.0

    sheet.c.setFillColor(accent)
    sheet.c.rect(edges[-1], y_top - header_height, RIGHT - edges[-1], header_height, fill=1, stroke=0)
    for index, (_, header, _) in enumerate(COLUMNS):
        x0, x1 = edges[index + 1], edges[index]
        sheet.center((x0 + x1) / 2, y_top - header_height + 8, header, size=9, bold=True, color=white)

    y = y_top - header_height
    for row_number, item in enumerate(data["items"], start=1):
        name_lines = wrap(item["name"], 9.3, COLUMNS[1][2] - 14)
        detail_lines = wrap(item["detail"], 8.0, COLUMNS[1][2] - 14) if item["detail"] else []
        height = max(28.0, 10 + 12.5 * (len(name_lines) + len(detail_lines)))

        sheet.c.setStrokeColor(LINE)
        sheet.c.setLineWidth(0.6)
        sheet.c.rect(edges[-1], y - height, RIGHT - edges[-1], height, fill=0, stroke=1)

        text_y = y - 15
        for line in name_lines:
            sheet.rtl(edges[1] - 7, text_y, line, size=9.3)
            text_y -= 12.5
        for line in detail_lines:
            sheet.rtl(edges[1] - 7, text_y, line, size=8.0, color=MUTED)
            text_y -= 12.5

        middle = y - height / 2 - 3
        sheet.center((edges[0] + edges[1]) / 2, middle, fmt_int(row_number, style), size=9)
        sheet.center((edges[2] + edges[3]) / 2, middle, fmt_int(item["quantity"], style), size=9)
        sheet.rtl(edges[3] - 7, middle, fmt_amount(item["unit_price"], style), size=9)
        sheet.rtl(edges[4] - 7, middle, fmt_amount(item["line_total"], style), size=9)
        y -= height

    for x in edges:
        sheet.rule(x, y_top, x, y)
    return y


def _draw_totals(sheet: Sheet, data: dict[str, Any], y_top: float) -> float:
    style = sheet.style
    accent = HexColor(style.accent)
    x_left, x_right = 260.0, RIGHT
    row_height = 19.0
    height = 3 * row_height + 12
    y = y_top - 24

    sheet.box(x_left, y - height, x_right, y, fill=SOFT)
    label_right = x_right - 10
    value_right = x_right - 150

    row_y = y - 18
    sheet.rtl(label_right, row_y, "المجموع الفرعي", size=9.3)
    sheet.rtl(value_right, row_y, fmt_amount(data["subtotal"], style), size=9.3)

    row_y -= row_height
    rate_text = f"({fmt_int(int(round(float(data['tax_rate']) * 100)), style)}%)"
    sheet.rtl(label_right, row_y, "ضريبة القيمة المضافة", size=9.3)
    rate_right = label_right - text_width("ضريبة القيمة المضافة", 9.3) - 6
    sheet.ltr(rate_right - text_width(rate_text, 9.3), row_y, rate_text, size=9.3, color=MUTED)
    sheet.rtl(value_right, row_y, fmt_amount(data["tax_amount"], style), size=9.3)

    row_y -= row_height
    sheet.c.setFillColor(accent)
    sheet.c.rect(x_left, row_y - 6, x_right - x_left, row_height, fill=1, stroke=0)
    sheet.rtl(label_right, row_y, "الإجمالي المستحق", size=9.8, bold=True, color=white)
    sheet.rtl(value_right, row_y, f"{fmt_amount(data['total'], style)} {data['currency']}", size=9.8, bold=True, color=white)
    return y - height


def _draw_notes(sheet: Sheet, data: dict[str, Any], y_top: float) -> float:
    style = sheet.style
    accent = HexColor(style.accent)
    height = 74.0
    y = y_top - 22
    sheet.box(MARGIN, y - height, RIGHT, y, fill=white)
    sheet.rtl(RIGHT - 10, y - 16, "ملاحظات", size=9.5, bold=True, color=accent)
    text_y = y - 32
    for line in wrap(data["notes"], 8.6, RIGHT - MARGIN - 20)[:2]:
        sheet.rtl(RIGHT - 10, text_y, line, size=8.6, color=MUTED)
        text_y -= 12
    sheet.field(
        RIGHT - 10,
        text_y - 4,
        "البنك",
        f"البنك التجاري المصري - الحساب {data['account']}",
        size=8.6,
        color=MUTED,
    )
    return y - height


def _draw_signatures(sheet: Sheet, y_top: float) -> None:
    y = y_top - 44
    sheet.rtl(RIGHT - 10, y, "توقيع المُصدر", size=9)
    sheet.rule(RIGHT - 140, y - 6, RIGHT, y - 6)
    sheet.rtl(300, y, "توقيع المستلم", size=9)
    sheet.rule(160, y - 6, 300, y - 6)


def _draw_footer(sheet: Sheet, data: dict[str, Any]) -> None:
    sheet.rule(MARGIN, 96, RIGHT, 96)
    sheet.center(PAGE_WIDTH / 2, 78, "شكراً لتعاملكم معنا", size=10, bold=True)
    sheet.center(
        PAGE_WIDTH / 2,
        58,
        "فاتورة صناعية مولّدة بالكامل بواسطة مولّد البيانات في هذا المشروع، ولا تمثل أي تعامل تجاري حقيقي.",
        size=7.6,
        color=MUTED,
    )
    sheet.center(PAGE_WIDTH / 2, 40, f"صفحة {fmt_int(1, sheet.style)} من {fmt_int(1, sheet.style)}", size=7.6, color=MUTED)


def render_invoice(data: dict[str, Any], out_path: str | Path, style: Style) -> dict[str, str]:
    """Draw one invoice PDF and return the exact strings that were printed."""
    register_fonts()
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    canvas_obj = canvas.Canvas(str(out_path), pagesize=A4)
    canvas_obj.setTitle(f"Invoice {data['invoice_number']}")
    canvas_obj.setAuthor(data["vendor"].name)
    canvas_obj.setSubject("Synthetic Arabic invoice generated for a data extraction demo")
    sheet = Sheet(canvas_obj, style)

    _draw_header(sheet, data)
    table_top = _draw_parties(sheet, data)
    table_bottom = _draw_items_table(sheet, data, table_top)
    totals_bottom = _draw_totals(sheet, data, table_bottom)
    notes_bottom = _draw_notes(sheet, data, totals_bottom)
    _draw_signatures(sheet, notes_bottom)
    _draw_footer(sheet, data)

    canvas_obj.showPage()
    canvas_obj.save()

    return {
        "invoice_number": apply_digit_style(str(data["invoice_number"]), style),
        "date": data["date_text"],
        "due_date": data["due_text"],
        "subtotal": fmt_amount(data["subtotal"], style),
        "tax_amount": fmt_amount(data["tax_amount"], style),
        "total": f"{fmt_amount(data['total'], style)} {data['currency']}",
        "tax_rate": f"{fmt_int(int(round(float(data['tax_rate']) * 100)), style)}%",
    }
