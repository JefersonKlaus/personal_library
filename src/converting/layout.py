"""From the lines of PDF pages to the structure of a book: headings, paragraphs, pictures
and chapters.

A PDF only says "this text goes at this position, in this size". The structure is
rebuilt from that with simple rules, the same kind e-book converters use:

* the size used by most of the text is the body; clearly bigger lines are headings (and a
  short bold line standing alone is a subheading);
* lines repeated at the top/bottom of many pages (title of the book, of the chapter) and
  page numbers are dropped;
* a paragraph ends at a bigger gap, a first-line indent, a short last line, a list item
  or a heading; a word hyphenated at the end of a line is joined again (keeping the hyphen
  of compounds such as "bem-vindo" when the book writes them so elsewhere); a paragraph
  that did not end on a page goes on in the next one;
* pictures stay where they were among the lines;
* the book is split into chapters at the headings of the highest level (or every few
  pages when there are no headings).

Works on any object with the fields of pdf_layout.PageContent/TextLine (the pictures are
whatever the converter put there, with `top` and `whole_page`).
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

SOFT_HYPHENS = ("\ufffe", "\u00ad", "\x02")  # PDFium marks a hyphen at a line end with U+FFFE
HYPHENS = ("-", "\u2010")
TERMINAL = tuple('.!?…:;"”’»)]')  # a paragraph ending with one of these ended there
H1_RATIO, H2_RATIO = 1.6, 1.2  # heading size / body size
MAX_HEADING_CHARS = 200
MAX_SUBHEADING_CHARS = 80
RUNNING_ZONE = 0.12  # top/bottom part of the page where running headers/footers live
PAGES_PER_PART = 10  # without headings, one chapter every so many pages
MAX_CHAPTER_CHARS = 120_000  # longer chapters are split in parts (small readers are slow)
MAX_CHAPTER_IMAGES = 40

_PAGE_NUMBER = re.compile(r"^[\W_]*(\d{1,4}|[ivxlcdm]{1,8})[\W_]*$", re.I)
_PAGE_OF = re.compile(r"^\W*(p(á|a)g(ina)?|page|p\.)\s*\d+(\s*(de|of|/)\s*\d+)?\W*$", re.I)
_LIST_START = re.compile(r"^([•●▪◦‣∙·–—*]|\d{1,3}[.)]|[a-zA-Z][.)])\s")
_SPACES = re.compile(r"\s+")
_WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
_LAST_WORD = re.compile(r"([^\W\d_]+)[-\u2010\ufffe\u00ad\x02]$")
_FIRST_WORD = re.compile(r"^([^\W\d_]+)")


@dataclass
class Block:
    kind: str  # "h1", "h2", "h3", "p" or "img"
    text: str = ""
    image: Any = None  # the picture (as the converter stored it)
    page: int = 0
    pieces: list[str] = field(default_factory=list, repr=False)  # while being built


@dataclass
class Chapter:
    title: str
    blocks: list[Block] = field(default_factory=list)
    part: int = 1  # > 1: continuation of a long chapter (not listed in the contents)


# ---------------------------------------------------------------- text

def clean(text: str) -> str:
    return _SPACES.sub(" ", text).strip()


def vocabulary(texts: Iterable[str]) -> set[str]:
    """The words of the book, in lower case (hyphenated compounds as they are written)."""
    words: set[str] = set()
    for text in texts:
        words.update(word.lower() for word in _WORD.findall(text))
    return words


def _joint(first: str, second: str, words: set[str] | None) -> tuple[int, str]:
    """How to glue two lines: (characters to drop from the end of the first, separator)."""
    hyphen = first.endswith(SOFT_HYPHENS) or (
        first.endswith(HYPHENS) and len(first) > 1 and first[-2].isalpha()
        and second[:1].islower())
    if not hyphen:
        return 0, " "
    before, after = _LAST_WORD.search(first), _FIRST_WORD.match(second)
    if words and before and after:
        compound = f"{before.group(1)}-{after.group(1)}".lower()
        if compound in words and compound.replace("-", "") not in words:
            return (1, "-") if first.endswith(SOFT_HYPHENS) else (0, "")  # bem-vindo
    return 1, ""


def join_lines(first: str, second: str, words: set[str] | None = None) -> str:
    """Joins two lines of a paragraph, rejoining a word split with a hyphen."""
    first, second = first.rstrip(), second.lstrip()
    if not first or not second:
        return first or second
    drop, separator = _joint(first, second, words)
    return first[:len(first) - drop] + separator + second


def _append(pieces: list[str], text: str, words: set[str] | None) -> None:
    """Adds a line to a paragraph being built (only the last piece is ever changed, so a
    long paragraph is not copied again at every line)."""
    text = text.strip()
    if not text:
        return
    if pieces:
        drop, separator = _joint(pieces[-1], text, words)
        if drop:
            pieces[-1] = pieces[-1][:-drop]
        if separator:
            pieces.append(separator)
    pieces.append(text)


def _ends_paragraph(text: str) -> bool:
    return text.rstrip().endswith(TERMINAL)


# ---------------------------------------------------------------- the whole book

def body_size(pages: Iterable[Any]) -> float:
    """The font size of most of the text (weighted by characters)."""
    weights: Counter[float] = Counter()
    for page in pages:
        for line in page.lines:
            weights[round(line.size * 2) / 2] += len(line.text)
    return weights.most_common(1)[0][0] if weights else 0.0


def _in_running_zone(line: Any, page: Any) -> bool:
    return line.bottom >= page.height * (1 - RUNNING_ZONE) or line.top <= page.height * RUNNING_ZONE


def _running_key(text: str) -> str:
    return re.sub(r"\d+", "#", clean(text).lower())


def running_lines(pages: Sequence[Any]) -> set[tuple[int, int]]:
    """(page number, line index) of running headers/footers and page numbers."""
    candidates: list[tuple[int, int, str, str]] = []  # page, line, key, text
    counts: Counter[str] = Counter()
    text_pages = 0
    for page in pages:
        if not page.lines:
            continue
        text_pages += 1
        edge = set(range(min(3, len(page.lines)))) | set(range(max(0, len(page.lines) - 3),
                                                              len(page.lines)))
        keys = set()
        for index in sorted(edge):
            line = page.lines[index]
            if _in_running_zone(line, page):
                key = _running_key(line.text)
                candidates.append((page.number, index, key, clean(line.text)))
                keys.add(key)
        counts.update(keys)
    needed = 3 if text_pages >= 3 else 2
    found = set()
    for number, index, key, text in candidates:
        if counts[key] >= needed or _PAGE_NUMBER.match(text) or _PAGE_OF.match(text):
            found.add((number, index))
    return found


def _heading_level(line: Any, body: float) -> str | None:
    if not body or len(clean(line.text)) > MAX_HEADING_CHARS:
        return None
    ratio = line.size / body
    if ratio >= H1_RATIO:
        return "h1"
    if ratio >= H2_RATIO:
        return "h2"
    return None


# ---------------------------------------------------------------- one page

def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * fraction))]


class _PageShape:
    """Margins and line spacing of the body text of a page."""

    def __init__(self, lines: list[Any], body: float) -> None:
        body_lines = [line for line in lines if abs(line.size - body) <= 1] or lines
        self.left = _percentile([line.left for line in body_lines], 0.2)
        self.right = _percentile([line.right for line in body_lines], 0.9)
        width = max(self.right - self.left, 1.0)
        self.width = width
        gaps = [a.bottom - b.bottom for a, b in zip(body_lines, body_lines[1:])
                if 0 < a.bottom - b.bottom < 3 * max(a.size, 1)]
        self.spacing = statistics.median(gaps) if gaps else 0.0
        full = sum(1 for line in body_lines if line.right >= self.right - line.size)
        self.justified = full * 2 > len(body_lines)

    def indented(self, line: Any) -> bool:
        return line.left - self.left > 0.9 * line.size

    def short(self, line: Any) -> bool:
        missing = self.right - line.right
        return missing > (0.12 if self.justified else 0.3) * self.width


def _new_paragraph(prev: Any, line: Any, shape: _PageShape) -> bool:
    if line.top > prev.bottom + prev.size:  # went up: another column or text box
        return True
    gap = prev.bottom - line.bottom
    if shape.spacing and gap > shape.spacing * 1.45:
        return True
    if shape.indented(line) and not shape.indented(prev):
        return True
    if shape.short(prev) and (shape.justified or _ends_paragraph(prev.text)):
        return True
    return bool(_LIST_START.match(clean(line.text)))


def page_blocks(page: Any, body: float, skip: set[tuple[int, int]],
                words: set[str] | None = None) -> list[Block]:
    """The blocks of one page (paragraphs not joined with the next page yet; their text
    is in `pieces` until build_blocks finishes them)."""
    lines = [line for index, line in enumerate(page.lines)
             if (page.number, index) not in skip and clean(line.text)]
    images = sorted(page.images, key=lambda image: -image.top)
    blocks: list[Block] = []
    shape = _PageShape(lines, body) if lines else None
    paragraph: list[Any] = []  # lines of the paragraph being built
    level: str | None = None

    def close() -> None:
        nonlocal paragraph, level
        if paragraph:
            pieces: list[str] = []
            for item in paragraph:
                _append(pieces, item.text, words)
            text = "".join(pieces)
            if clean(text):
                kind = level or "p"
                if kind == "p" and len(paragraph) == 1 and paragraph[0].bold \
                        and len(text) <= MAX_SUBHEADING_CHARS and not _ends_paragraph(text):
                    kind = "h3"
                blocks.append(Block(kind, page=page.number, pieces=pieces))
        paragraph, level = [], None

    for line in lines:
        while images and images[0].top >= line.top:  # pictures above this line
            close()
            blocks.append(Block("img", image=images.pop(0), page=page.number))
        line_level = _heading_level(line, body)
        if paragraph and (line_level != level or (
                line_level is None and _new_paragraph(paragraph[-1], line, shape))):
            close()
        if not paragraph:
            level = line_level
        paragraph.append(line)
    close()
    blocks += [Block("img", image=image, page=page.number) for image in images]
    return blocks


# ---------------------------------------------------------------- book

def build_blocks(pages: Sequence[Any]) -> list[Block]:
    """All the blocks of the book, in order, with paragraphs that cross pages joined."""
    body = body_size(pages)
    skip = running_lines(pages)
    words = vocabulary(line.text for page in pages for line in page.lines)
    blocks: list[Block] = []
    for page in pages:
        for index, block in enumerate(page_blocks(page, body, skip, words)):
            previous = blocks[-1] if blocks else None
            if index == 0 and block.kind == "p" and previous is not None \
                    and previous.kind == "p" and previous.pieces \
                    and not _ends_paragraph(previous.pieces[-1]):
                for piece in block.pieces:  # the paragraph goes on from the last page
                    if piece != " ":
                        _append(previous.pieces, piece, words)
                continue
            blocks.append(block)
    for block in blocks:
        if block.pieces:
            block.text = clean("".join(block.pieces).replace("\ufffe", ""))
            block.pieces = []
    heading_chars = sum(len(block.text) for block in blocks if block.kind in ("h1", "h2"))
    all_chars = sum(len(block.text) for block in blocks)
    if all_chars and heading_chars * 3 > all_chars:  # the "body" size was not the body
        for block in blocks:
            if block.kind in ("h1", "h2"):
                block.kind = "p"
    return blocks


def _chapter_level(blocks: list[Block]) -> str | None:
    for level in ("h1", "h2"):
        if any(block.kind == level for block in blocks):
            return level
    return None


def _by_pages(blocks: list[Block]) -> list[Chapter]:
    chapters: dict[int, Chapter] = {}
    for block in blocks:
        first = (block.page - 1) // PAGES_PER_PART * PAGES_PER_PART + 1
        chapter = chapters.setdefault(first, Chapter(""))
        chapter.blocks.append(block)
    result = []
    for first, chapter in sorted(chapters.items()):
        last = max(block.page for block in chapter.blocks)
        chapter.title = f"Página {first}" if first == last else f"Páginas {first}–{last}"
        result.append(chapter)
    return result


def _split_long(chapter: Chapter) -> list[Chapter]:
    parts = [Chapter(chapter.title)]
    chars = images = 0
    for block in chapter.blocks:
        if parts[-1].blocks and (chars >= MAX_CHAPTER_CHARS or images >= MAX_CHAPTER_IMAGES):
            parts.append(Chapter(chapter.title, part=len(parts) + 1))
            chars = images = 0
        parts[-1].blocks.append(block)
        chars += len(block.text)
        images += block.kind == "img"
    return parts


def split_chapters(blocks: list[Block]) -> list[Chapter]:
    """Chapters at the headings of the highest level; every few pages without headings."""
    level = _chapter_level(blocks)
    if level is None:
        chapters = _by_pages(blocks)
    else:
        chapters = []
        for block in blocks:
            if block.kind == level or not chapters:
                title = block.text if block.kind == level else "Início"
                chapters.append(Chapter(title))
            chapters[-1].blocks.append(block)
    return [part for chapter in chapters for part in _split_long(chapter)]
