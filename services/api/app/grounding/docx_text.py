"""
Turn the body of a Word document into text a search can use.

A regulation states many of its numbers in tables. Read apart from the
paragraphs, a table loses the caption that says what it is: the knowledge base
then holds "Tabelul 51: ..." in one place and "1. | ... | 50" in another, and
neither answers a question. Here every table stays under its caption, a long
table is cut between rows with the caption and the header row repeated, and
lines from a table of contents are left out.

Nothing in this module needs python-docx: it works on plain lists.
"""
import re
from typing import Iterable, List, Optional, Sequence, Tuple, Union

Item = Tuple[str, Union[str, Sequence[Sequence[str]]]]

CAPTION = re.compile(r"^\s*(tabelul|tabel|table)\s+[0-9A-Z][\w.\-]*\s*[:.\-–]", re.IGNORECASE)
# A contents line ends with a tab and a page number: "Tabelul 51: ...\t205".
CONTENTS_LINE = re.compile(r"\t\s*\d+\s*$")
TABLE_PART_CHARS = 1300


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def table_lines(rows: Sequence[Sequence[str]]) -> List[str]:
    """One line per row. A merged cell is reported once per row, not once per column."""
    lines = []
    for row in rows:
        cells: List[str] = []
        for cell in row:
            text = _clean(cell)
            if text and (not cells or cells[-1] != text):
                cells.append(text)
        if cells:
            lines.append(" | ".join(cells))
    return lines


def table_blocks(caption: Optional[str], rows: Sequence[Sequence[str]], max_chars: int = TABLE_PART_CHARS) -> List[str]:
    """
    The table as one or more blocks of text, each of which can be read alone:
    it starts with the caption and the header row. Rows are never cut.
    """
    lines = table_lines(rows)
    if not lines:
        return [caption] if caption else []
    caption = _clean(caption) if caption else ""
    header, body = lines[0], lines[1:]
    if not body:
        return ["\n".join(x for x in (caption, header) if x)]

    blocks, current = [], []
    for line in body:
        head = [caption + (" (continued)" if blocks and caption else ""), header]
        size = sum(len(x) + 1 for x in head + current)
        if current and size + len(line) > max_chars:
            blocks.append("\n".join(x for x in head + current if x))
            current = []
        current.append(line)
    head = [caption + (" (continued)" if blocks and caption else ""), header]
    blocks.append("\n".join(x for x in head + current if x))
    return blocks


def document_segments(items: Iterable[Item]) -> List[str]:
    """
    `items` is the document body in order: ("p", text) for a paragraph and
    ("t", rows) for a table. Returns the segments to join with blank lines.
    """
    segments: List[str] = []
    caption: Optional[str] = None
    for kind, value in items:
        if kind == "p":
            text = str(value).strip()
            if not text:
                continue  # an empty line between a caption and its table
            if CONTENTS_LINE.search(str(value)):
                continue
            if caption:
                segments.append(caption)
            caption = None
            if CAPTION.match(text):
                caption = _clean(text)
            else:
                segments.append(text)
        elif kind == "t":
            segments.extend(table_blocks(caption, value))  # type: ignore[arg-type]
            caption = None
    if caption:
        segments.append(caption)
    return segments
