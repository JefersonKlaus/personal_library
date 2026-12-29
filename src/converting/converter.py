"""PDF -> EPUB, done by the app itself (no other program), and the conversion of books of
the library.

convert_pdf reads the PDF page by page (pdf/pdf_layout.py), rebuilds paragraphs, headings
and chapters (layout.py) and writes the EPUB (epub.py), with the cover and metadata it is
given. For a book of the library the metadata and cover are the library's, and the EPUB
is added to the same book as one more format: that last step, writing in the library, is
done by the library tool, like every change to the library.
"""
from __future__ import annotations

import logging
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..core.text import html_to_text
from ..library.cli import LibraryCli
from ..library.database import LibraryBook
from ..pdf.pdf_cover import render_cover
from ..pdf.pdf_layout import ConversionCancelled, read_pages
from ..pdf.pdf_pages import PdfOpenError
from .epub import EpubMetadata, EpubWriter, language_tag, xml_text
from .layout import Block, Chapter, build_blocks, split_chapters

logger = logging.getLogger(__name__)

ProgressFn = Callable[[int, int, str], None]
PageProgressFn = Callable[[int, int], None]
SOURCE, TARGET = "PDF", "EPUB"


class ConvertError(ValueError):
    """Nothing can be converted (message ready to be shown)."""


class ConversionError(Exception):
    """This PDF could not be converted (message ready to be shown)."""


@dataclass
class PlacedImage:
    """A picture already stored in the EPUB (what the layout places among the text)."""

    href: str
    top: float
    whole_page: bool


@dataclass
class ConversionStats:
    pages: int = 0
    text_pages: int = 0
    picture_pages: int = 0  # pages without text, kept as pictures (scanned)
    images: int = 0
    chapters: int = 0


# ---------------------------------------------------------------- one PDF

def _render(blocks: list[Block]) -> str:
    parts = []
    for block in blocks:
        if block.kind == "img":
            image: PlacedImage = block.image
            klass = "page" if image.whole_page else "image"
            parts.append(f'<div class="{klass}"><img src="{image.href}" alt=""/></div>')
        else:
            parts.append(f"<{block.kind}>{xml_text(block.text)}</{block.kind}>")
    return "\n".join(parts)


def _title(chapter: Chapter) -> str:
    return chapter.title if chapter.part == 1 else f"{chapter.title} ({chapter.part})"


def _first_page_cover(pdf_path: Path, folder: Path) -> bytes | None:
    target = folder / "cover-from-pdf.jpg"
    return target.read_bytes() if render_cover(pdf_path, target) else None


def convert_pdf(pdf_path: Path | str, epub_path: Path | str, metadata: EpubMetadata,
                cover: bytes | None = None, cancel: threading.Event | None = None,
                progress: PageProgressFn | None = None) -> ConversionStats:
    """Converts the PDF into an EPUB. Without `cover`, the first page is the cover.
    Raises PdfOpenError, ConversionError and ConversionCancelled (the EPUB is not left
    half written)."""
    pdf_path, epub_path = Path(pdf_path), Path(epub_path)
    stats = ConversionStats()
    if cover is None:
        cover = _first_page_cover(pdf_path, epub_path.parent)
    pages: list[Any] = []
    with EpubWriter(epub_path, metadata) as writer:
        if cover:
            writer.set_cover(cover)
        for page in read_pages(pdf_path, cancel, progress):
            page.images = [PlacedImage(writer.add_image(image.data), image.top,
                                       image.whole_page) for image in page.images]
            stats.pages += 1
            stats.images += len(page.images)
            if page.lines:
                stats.text_pages += 1
            elif any(image.whole_page for image in page.images):
                stats.picture_pages += 1
            pages.append(page)
        blocks = build_blocks(pages)
        if not blocks:
            raise ConversionError("o PDF não tem texto nem imagens para converter")
        for chapter in split_chapters(blocks):
            writer.add_document(_title(chapter), _render(chapter.blocks),
                                in_contents=chapter.part == 1)
        stats.chapters = writer.documents
    return stats


# ---------------------------------------------------------------- books of the library

def epub_metadata(book: LibraryBook) -> EpubMetadata:
    """The metadata of the library for the EPUB of a book."""
    return EpubMetadata(
        title=book.title, authors=list(book.authors),
        author_sort=(book.author_sort or "").split(" & ")[0],
        language=language_tag(book.languages[0] if book.languages else None),
        identifier=f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f'library-book:{book.id}')}",
        publisher=book.publisher,
        date=book.pubdate.date().isoformat() if book.pubdate else "",
        description=html_to_text(book.comments), subjects=list(book.tags),
        series=book.series, series_index=book.series_index if book.series else None,
        isbn=book.identifiers.get("isbn", ""))


@dataclass
class ConvertPlan:
    """What happens to each selected book."""

    with_pdf: list[LibraryBook] = field(default_factory=list)  # can be converted
    with_epub: list[LibraryBook] = field(default_factory=list)  # ...and already have an EPUB
    no_pdf: list[LibraryBook] = field(default_factory=list)  # left out

    def to_convert(self, replace: bool) -> list[LibraryBook]:
        """The books converted: those with a PDF, minus those with an EPUB already,
        unless `replace`."""
        if replace:
            return list(self.with_pdf)
        keep = {book.id for book in self.with_epub}
        return [book for book in self.with_pdf if book.id not in keep]


def plan_conversion(books: list[LibraryBook], library: Path) -> ConvertPlan:
    plan = ConvertPlan()
    for book in books:
        pdf = book.format_path(library, SOURCE)
        if pdf is None or not pdf.is_file():
            plan.no_pdf.append(book)
            continue
        plan.with_pdf.append(book)
        if TARGET in book.formats:
            plan.with_epub.append(book)
    return plan


@dataclass
class ConvertReport:
    total: int = 0  # books to convert
    done: int = 0
    failed: int = 0
    skipped: int = 0  # selected, but without a PDF or with an EPUB already
    cancelled: bool = False
    errors: list[str] = field(default_factory=list)  # "title: error", one per book
    reasons: list[str] = field(default_factory=list)  # the different errors (no repeats)

    def summary(self) -> str:
        text = f"Convertidos para EPUB: {self.done} de {self.total} livro(s)"
        if self.failed:
            text += f"; {self.failed} com erro"
        if self.skipped:
            text += f"; {self.skipped} ficaram de fora"
        return text + (" (cancelado)." if self.cancelled else ".")


def convert_books(cli: LibraryCli, library: Path, books: list[LibraryBook],
                  replace: bool = False, progress: ProgressFn | None = None,
                  cancel: threading.Event | None = None) -> ConvertReport:
    """Converts the PDF of each book and adds the EPUB to it, one book at a time. Raises
    ConvertError before starting when there is nothing to convert."""
    todo = plan_conversion(books, library).to_convert(replace)
    if not todo:
        raise ConvertError("Nenhum dos livros selecionados tem PDF para converter.")
    report = ConvertReport(total=len(todo), skipped=len(books) - len(todo))
    with tempfile.TemporaryDirectory(prefix="personal-library-convert-") as staging:
        for index, book in enumerate(todo):
            if cancel is not None and cancel.is_set():
                report.cancelled = True
                break

            def pages(page: int, total: int, book: LibraryBook = book, index: int = index) -> None:
                if progress:
                    progress(index, report.total, f"{book.title} (página {page + 1} de {total})")

            try:
                ok, error = _convert_one(cli, library, book, Path(staging), cancel, pages)
            except ConversionCancelled:
                report.cancelled = True
                break
            if ok:
                report.done += 1
            else:
                report.failed += 1
                report.errors.append(f"{book.title}: {error}")
                if error not in report.reasons:
                    report.reasons.append(error)
            if progress:
                progress(index + 1, report.total, book.title)
    return report


def _convert_one(cli: LibraryCli, library: Path, book: LibraryBook, staging: Path,
                 cancel: threading.Event | None,
                 progress: PageProgressFn) -> tuple[bool, str]:
    source = book.format_path(library, SOURCE)
    if source is None or not source.is_file():
        return False, "o PDF não está mais na biblioteca"
    cover_path = book.cover_path(library)
    cover = cover_path.read_bytes() if cover_path is not None else None
    target = staging / f"{book.id}.epub"
    try:
        convert_pdf(source, target, epub_metadata(book), cover, cancel, progress)
    except ConversionCancelled:
        raise
    except (PdfOpenError, ConversionError) as exc:
        return False, str(exc)
    except Exception as exc:  # an odd PDF must not stop the other books
        logger.exception("Conversion of %s failed", source)
        return False, f"erro inesperado na conversão ({type(exc).__name__}: {exc})"
    try:
        return cli.add_format(library, book.id, target)
    finally:
        target.unlink(missing_ok=True)
