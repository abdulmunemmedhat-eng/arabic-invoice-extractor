"""Thin layer over pdfplumber that returns readable, RTL aware text.

pdfplumber (and every other PDF library) hands back the characters in the order
they were painted, which for Arabic is *visual* order: left to right.  This
module rebuilds reading order from the coordinates:

* words on the same baseline are grouped into a line,
* the line is read from the right margin to the left margin,
* every Arabic token is flipped back and de-shaped (see ``normalize``),
* a wide horizontal gap starts a new *segment*, so two side-by-side blocks
  (seller details on the right, invoice number on the left) are not glued into
  one sentence.

Table cells are rebuilt the same way, which is what makes multi-line item
descriptions come out as readable Arabic instead of glyph soup.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pdfplumber

from .normalize import clean, contains_arabic, deshape, reorder_visual_line

#: Horizontal gap (in points) that separates two blocks of text on one line.
COLUMN_GAP = 8.0


@dataclass
class Word:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass
class TextLine:
    top: float
    segments: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(self.segments).strip()

    @property
    def tokens(self) -> list[str]:
        return self.text.split()


def _to_words(raw_words: list[dict]) -> list[Word]:
    return [
        Word(
            text=w["text"],
            x0=float(w["x0"]),
            x1=float(w["x1"]),
            top=float(w["top"]),
            bottom=float(w["bottom"]),
        )
        for w in raw_words
    ]


def _reading_order(words: list[Word], text_order: str) -> list[Word]:
    if text_order == "logical":
        return sorted(words, key=lambda w: w.x0)
    return sorted(words, key=lambda w: -w.x0)  # right margin first


def _gap(previous: Word, current: Word, text_order: str) -> float:
    if text_order == "logical":
        return current.x0 - previous.x1
    return previous.x0 - current.x1


def _row_segments(words: list[Word], text_order: str = "visual", column_gap: float = COLUMN_GAP) -> list[str]:
    """Split one visual row into segments and read each segment in order."""
    if not words:
        return []
    ordered = _reading_order(words, text_order)
    groups: list[list[Word]] = []
    for word in ordered:
        if groups and _gap(groups[-1][-1], word, text_order) <= column_gap:
            groups[-1].append(word)
        else:
            groups.append([word])

    segments: list[str] = []
    for group in groups:
        # A block without a single Arabic letter (``TAX INVOICE``, ``EGP``) was
        # painted left to right and must be read that way.
        if text_order == "logical" or not any(contains_arabic(w.text) for w in group):
            text = clean(" ".join(w.text for w in sorted(group, key=lambda w: w.x0)))
        else:
            text = clean(reorder_visual_line([w.text for w in group]))
        if text:
            segments.append(text)
    return segments


def group_lines(
    words: list[Word], text_order: str = "visual", y_tolerance: float = 3.0, column_gap: float = COLUMN_GAP
) -> list[TextLine]:
    """Group words into lines, top to bottom, each line split into segments."""
    if not words:
        return []
    words = sorted(words, key=lambda w: (round(w.top, 1), w.x0))
    rows: list[list[Word]] = []
    for word in words:
        if rows and abs(word.top - rows[-1][0].top) <= y_tolerance:
            rows[-1].append(word)
        else:
            rows.append([word])
    lines: list[TextLine] = []
    for row in rows:
        segments = _row_segments(row, text_order=text_order, column_gap=column_gap)
        if segments:
            lines.append(TextLine(top=min(w.top for w in row), segments=segments))
    return lines


def read_lines(pdf_path: str, page_index: int = 0, text_order: str = "visual") -> list[TextLine]:
    """Read one page of a PDF as a list of :class:`TextLine`."""
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[page_index]
        words = _to_words(page.extract_words(x_tolerance=1.6, y_tolerance=2.2))
    return group_lines(words, text_order=text_order)


def read_segments(pdf_path: str, page_index: int = 0, text_order: str = "visual") -> list[str]:
    """All text segments of a page, in reading order."""
    return [segment for line in read_lines(pdf_path, page_index, text_order) for segment in line.segments]


def read_text(pdf_path: str, text_order: str = "visual") -> str:
    """Full page text, one line per visual row."""
    return "\n".join(line.text for line in read_lines(pdf_path, text_order=text_order))


def _cell_text(words: list[Word], text_order: str) -> str:
    rows: dict[int, list[Word]] = {}
    for word in words:
        rows.setdefault(int(round(word.top / 4.0)), []).append(word)
    parts: list[str] = []
    for key in sorted(rows):
        segments = _row_segments(rows[key], text_order=text_order)
        if segments:
            parts.append(" ".join(segments))
    return "\n".join(parts)


def _find_tables(page):
    return page.find_tables(
        {"vertical_strategy": "lines", "horizontal_strategy": "lines", "intersection_tolerance": 4}
    )


def read_table(pdf_path: str, page_index: int = 0, text_order: str = "visual") -> list[list[str]]:
    """Return the biggest ruled table on the page as rows of cell strings.

    Cells are rebuilt from the words that fall inside their bounding box, so a
    description spread over two printed lines comes back as two lines inside
    one cell instead of being split into two rows.
    """
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[page_index]
        tables = _find_tables(page)
        if not tables:
            return []
        table = max(tables, key=lambda t: len(t.rows) * len(t.columns))
        words = _to_words(page.extract_words(x_tolerance=1.6, y_tolerance=2.2))
        rows: list[list[str]] = []
        for row in table.rows:
            cells: list[str] = []
            for bbox in row.cells:
                if not bbox:
                    cells.append("")
                    continue
                x0, top, x1, bottom = bbox
                inside = [
                    w
                    for w in words
                    if x0 <= (w.x0 + w.x1) / 2 <= x1 and top <= (w.top + w.bottom) / 2 <= bottom
                ]
                cells.append(_cell_text(inside, text_order))
            if any(cell.strip() for cell in cells):
                rows.append(cells)
        return rows


def table_bbox(pdf_path: str, page_index: int = 0) -> tuple[float, float, float, float] | None:
    """Bounding box of the biggest ruled table on the page."""
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[page_index]
        tables = _find_tables(page)
        if not tables:
            return None
        return max(tables, key=lambda t: len(t.rows) * len(t.columns)).bbox


def deshape_all(text: str) -> str:
    """Convenience wrapper used by the OCR path."""
    return deshape(clean(text))
