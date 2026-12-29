"""Converting books of the library from PDF to EPUB."""
import threading
from pathlib import Path

import pytest

from helpers import ConvertingCli
from src.library import converter
from src.library.cli import CANCELLED
from src.library.converter import ConvertError, convert_books, plan_conversion
from src.library.database import load_library


@pytest.fixture
def library(make_library, tmp_path):
    root = make_library(tmp_path / "lib")
    return root, {book.title: book for book in load_library(root)}


def test_plan_conversion(library):
    root, books = library
    dom, cortico, hobbit = books["Dom Casmurro"], books["O Cortiço"], books["The Hobbit"]
    cortico.formats["EPUB"] = cortico.formats["PDF"]  # already has an EPUB
    hobbit.format_path(root, "PDF").unlink()  # the PDF is gone
    plan = plan_conversion([dom, cortico, hobbit], root)
    assert plan.with_pdf == [dom, cortico] and plan.with_epub == [cortico]
    assert plan.no_pdf == [hobbit]
    assert plan.to_convert(replace=False) == [dom]
    assert plan.to_convert(replace=True) == [dom, cortico]


def test_convert_books_uses_the_library_data_and_adds_the_epub(library):
    root, books = library
    selected = [books["Dom Casmurro"], books["The Hobbit"]]
    cli, progress = ConvertingCli(), []
    report = convert_books(cli, root, selected, progress=lambda *a: progress.append(a))
    # the PDF of each book, the title from the library (OPF), the cover when there is one
    assert cli.converted == [("Dom Casmurro - Machado de Assis.pdf", "Dom Casmurro", True),
                             ("The Hobbit - J. R. R. Tolkien.pdf", "The Hobbit", False)]
    assert cli.added == [book.id for book in selected]
    assert (report.total, report.done, report.failed) == (2, 2, 0)
    assert progress == [(0, 2, "Dom Casmurro"), (1, 2, "Dom Casmurro"),
                        (1, 2, "The Hobbit"), (2, 2, "The Hobbit")]
    assert report.summary() == "Convertidos para EPUB: 2 de 2 livro(s)."


def test_failures_are_reported_and_the_others_go_on(library):
    root, books = library
    cli = ConvertingCli(fail_titles={"Dom Casmurro", "O Cortiço"})
    report = convert_books(cli, root, list(books.values()))
    assert (report.done, report.failed) == (2, 2)
    assert report.errors == ["Dom Casmurro: ValueError: No text found",
                             "O Cortiço: ValueError: No text found"]
    assert report.reasons == ["ValueError: No text found"]  # once
    assert "2 com erro" in report.summary()


def test_books_left_out_are_counted(library):
    root, books = library
    cortico = books["O Cortiço"]
    cortico.formats["EPUB"] = cortico.formats["PDF"]
    report = convert_books(ConvertingCli(), root, [books["Dom Casmurro"], cortico])
    assert (report.total, report.done, report.skipped) == (1, 1, 1)
    assert "1 ficaram de fora" in report.summary()
    replaced = convert_books(ConvertingCli(), root, [cortico], replace=True)
    assert replaced.done == 1


def test_nothing_to_convert_or_no_converter(library):
    root, books = library
    with pytest.raises(ConvertError, match="ebook-convert"):
        convert_books(ConvertingCli(has_converter=False), root, [books["Dom Casmurro"]])
    books["The Hobbit"].format_path(root, "PDF").unlink()
    with pytest.raises(ConvertError, match="tem PDF"):
        convert_books(ConvertingCli(), root, [books["The Hobbit"]])


def test_cancel_stops_the_conversion(library, monkeypatch):
    root, books = library
    cancel, cli = threading.Event(), ConvertingCli()

    def cancelled_midway(source, target, opf, cover, cancel_event=None):
        cancel.set()  # Cancelar while the first book is being converted
        return False, CANCELLED

    monkeypatch.setattr(cli, "convert", cancelled_midway)
    report = convert_books(cli, root, list(books.values()), cancel=cancel)
    assert report.cancelled and report.done == 0 and report.failed == 0
    assert report.summary().endswith("(cancelado).")


def test_the_converter_module_names_no_program_outside_the_manager():
    source = Path(converter.__file__).read_text(encoding="utf-8")
    assert "ebook-convert" not in source and "calibre" not in source.lower()
