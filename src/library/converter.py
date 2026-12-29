"""Converting books of the library from PDF to EPUB (with the library's own converter).

For each book, one at a time: its PDF is converted in a temporary folder, with the
metadata and the cover the library has for it (not what is inside the PDF), and the EPUB
is added to the same book as one more format. The PDF stays. Only the library tool
writes in the library.
"""
from __future__ import annotations

import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .cli import CANCELLED, LibraryCli
from .database import LibraryBook
from .manager import CONVERT_NAME, PRODUCT
from .opf import book_opf_data, render_opf

ProgressFn = Callable[[int, int, str], None]
SOURCE, TARGET = "PDF", "EPUB"


class ConvertError(ValueError):
    """Nothing can be converted (message ready to be shown)."""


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
    """Converts the PDF of each book and adds the EPUB to it. Raises ConvertError before
    starting when the converter is missing or there is nothing to convert."""
    if cli.converter() is None:
        raise ConvertError(f"O conversor do {PRODUCT} ({CONVERT_NAME}) não foi encontrado. "
                           f"Ele vem junto com o {PRODUCT}: confira a instalação.")
    todo = plan_conversion(books, library).to_convert(replace)
    if not todo:
        raise ConvertError("Nenhum dos livros selecionados tem PDF para converter.")
    report = ConvertReport(total=len(todo), skipped=len(books) - len(todo))
    with tempfile.TemporaryDirectory(prefix="personal-library-convert-") as staging:
        for index, book in enumerate(todo):
            if cancel is not None and cancel.is_set():
                report.cancelled = True
                break
            if progress:  # before: one book can take minutes
                progress(index, report.total, book.title)
            ok, error = _convert_one(cli, library, book, Path(staging) / str(book.id), cancel)
            if error == CANCELLED:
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


def _convert_one(cli: LibraryCli, library: Path, book: LibraryBook, folder: Path,
                 cancel: threading.Event | None) -> tuple[bool, str]:
    folder.mkdir(parents=True, exist_ok=True)
    source = book.format_path(library, SOURCE)
    if source is None or not source.is_file():
        return False, "o PDF não está mais na biblioteca"
    opf = folder / "metadata.opf"
    opf.write_text(render_opf(book_opf_data(book)), encoding="utf-8")
    target = folder / f"{book.id}.epub"
    ok, error = cli.convert(source, target, opf, book.cover_path(library), cancel)
    if not ok:
        return False, error
    return cli.add_format(library, book.id, target)
