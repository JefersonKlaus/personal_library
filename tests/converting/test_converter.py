"""PDF -> EPUB done by the app, and the conversion of books of the library."""
import re
import threading
import zipfile
from pathlib import Path

import pytest

from helpers import ConvertingCli, make_book_pdf
from src.converting import converter
from src.converting.converter import (ConvertError, ConversionError, convert_books, convert_pdf,
                                      epub_metadata, plan_conversion)
from src.converting.epub import EpubMetadata
from src.library.database import load_library
from src.pdf.pdf_layout import ConversionCancelled

from test_epub import epubcheck


def chapters_of(epub):
    """(title in the contents, [(tag, text)]) of each chapter of the EPUB."""
    with zipfile.ZipFile(epub) as archive:
        nav = archive.read("OEBPS/nav.xhtml").decode()
        titles = dict((href, title) for href, title in
                      re.findall(r'<a href="([^"]+)">([^<]*)</a>', nav))
        result = []
        for name in sorted(n for n in archive.namelist() if re.match(r"OEBPS/text\d+", n)):
            body = archive.read(name).decode()
            blocks = re.findall(r"<(h\d|p)>(.*?)</\1>|<div class=\"(image|page)\">", body)
            result.append((titles.get(name[6:]), [(tag or kind, text)
                                                  for tag, text, kind in blocks]))
        return result, archive.namelist()


def test_a_book_becomes_chapters_and_paragraphs(tmp_path):
    pdf = make_book_pdf(tmp_path / "livro.pdf", chapters=3, paragraphs=4, picture=True)
    stats = convert_pdf(pdf, tmp_path / "livro.epub", EpubMetadata(title="Histórias",
                                                                   language="pt"))
    chapters, names = chapters_of(tmp_path / "livro.epub")
    assert [title for title, _blocks in chapters] == [
        "Histórias do Interior", "Capítulo 1", "Capítulo 2", "Capítulo 3"]
    for number, (_title, blocks) in enumerate(chapters[1:], start=1):
        tags = [tag for tag, _text in blocks]
        assert tags[0] == "h1" and tags.count("h3") == 1  # the bold subheading
        paragraphs = [text for tag, text in blocks if tag == "p"]
        # every paragraph whole, ending where it ended in the book, even across pages
        assert [p.rsplit("Fim ", 1)[-1] for p in paragraphs] == [
            *(f"do parágrafo {number}.{n}." for n in range(4)), "da lembrança."]
        assert not any("Fim do" in p.rsplit("Fim ", 1)[0] for p in paragraphs)
    all_text = " ".join(text for _t, blocks in chapters for _tag, text in blocks)
    assert all_text.count("Histórias do Interior") == 1  # the running header is gone
    paragraphs = " ".join(text for _t, blocks in chapters for tag, text in blocks if tag == "p")
    assert not re.search(r"(^|\s)\d{1,2}(\s|$)", paragraphs)  # and the page numbers
    assert ("image", "") in chapters[1][1]  # the picture of chapter 1
    assert "OEBPS/images/cover.jpg" in names  # the first page, without a cover given
    assert stats.pages >= 5 and stats.images == 1 and stats.chapters == 4


def test_scanned_pages_are_kept_as_pictures(tmp_path):
    from PIL import Image
    from reportlab.lib.pagesizes import A5
    from reportlab.pdfgen import canvas

    scan = tmp_path / "scan.png"
    Image.effect_noise((400, 560), 80).convert("RGB").save(scan)
    pdf = canvas.Canvas(str(tmp_path / "s.pdf"), pagesize=A5)
    for _ in range(2):
        pdf.drawImage(str(scan), 0, 0, *A5)
        pdf.showPage()
    pdf.save()
    stats = convert_pdf(tmp_path / "s.pdf", tmp_path / "s.epub", EpubMetadata(title="S"),
                        cover=b"\xff\xd8\xff")
    assert stats.picture_pages == 2 and stats.text_pages == 0
    chapters, _names = chapters_of(tmp_path / "s.epub")
    assert [block for _t, blocks in chapters for block in blocks] == [("page", "")] * 2


def test_an_empty_pdf_is_an_error_and_leaves_nothing(tmp_path):
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(str(tmp_path / "vazio.pdf"))
    pdf.showPage()
    pdf.save()
    with pytest.raises(ConversionError, match="não tem texto nem imagens"):
        convert_pdf(tmp_path / "vazio.pdf", tmp_path / "vazio.epub", EpubMetadata(title="V"),
                    cover=b"\xff\xd8\xff")
    assert not (tmp_path / "vazio.epub").exists()


def test_cancel_in_the_middle_of_a_book(tmp_path):
    pdf = make_book_pdf(tmp_path / "livro.pdf")
    cancel = threading.Event()

    def progress(page, total):
        if page == 2:
            cancel.set()

    with pytest.raises(ConversionCancelled):
        convert_pdf(pdf, tmp_path / "livro.epub", EpubMetadata(title="L"), b"\xff\xd8\xff",
                    cancel, progress)
    assert not (tmp_path / "livro.epub").exists()


def test_the_converted_book_is_valid_for_the_official_checker(tmp_path):
    pdf = make_book_pdf(tmp_path / "livro.pdf", picture=True, scanned_page=True,
                        blank_page=True)
    epub = tmp_path / "livro.epub"
    convert_pdf(pdf, epub, EpubMetadata(title="Livro", authors=["Ana"], language="pt"))
    report = epubcheck(epub)
    if report is None:
        pytest.skip("epubcheck não instalado (pip install epubcheck, precisa de Java)")
    assert "No errors or warnings detected" in report, report


def test_no_other_program_does_the_conversion():
    for module in ("converter", "layout", "epub"):
        source = (Path(converter.__file__).parent / f"{module}.py").read_text(encoding="utf-8")
        assert "subprocess" not in source and "ebook-convert" not in source


# ---------------------------------------------------------------- books of the library

@pytest.fixture
def library(make_library, tmp_path):
    root = make_library(tmp_path / "lib")
    return root, {book.title: book for book in load_library(root)}


def real_pdf(root, book):
    """The sample library has placeholder files; this one becomes a real book."""
    return make_book_pdf(book.format_path(root, "PDF"), chapters=1, paragraphs=2)


def test_metadata_comes_from_the_library(library):
    _root, books = library
    metadata = epub_metadata(books["Dom Casmurro"])
    assert (metadata.title, metadata.authors, metadata.language) == (
        "Dom Casmurro", ["Machado de Assis"], "pt")
    assert (metadata.series, metadata.series_index, metadata.isbn) == (
        "Clássicos", 1.0, "9788535910667")
    assert metadata.date == "1899-06-15" and metadata.subjects == ["Brasil", "Romance"]
    assert metadata.identifier == epub_metadata(books["Dom Casmurro"]).identifier  # stable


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


def test_convert_books_adds_the_epub_to_each_book(library):
    root, books = library
    selected = [books["Dom Casmurro"], books["The Hobbit"]]
    for book in selected:
        real_pdf(root, book)
    cli, progress = ConvertingCli(), []
    report = convert_books(cli, root, selected, progress=lambda *a: progress.append(a))
    assert [book_id for book_id, _names in cli.added] == [book.id for book in selected]
    # Dom Casmurro has a cover in the library: that one is used
    assert "OEBPS/images/cover.jpg" in cli.added[0][1]
    assert (report.total, report.done, report.failed) == (2, 2, 0)
    assert progress[0] == (0, 2, "Dom Casmurro (página 1 de 2)")
    assert progress[-1] == (2, 2, "The Hobbit")
    assert report.summary() == "Convertidos para EPUB: 2 de 2 livro(s)."
    assert not list(Path(root).rglob("*.epub"))  # the app never writes in the library


def test_failures_are_reported_and_the_others_go_on(library):
    root, books = library
    real_pdf(root, books["O Cortiço"])  # the others keep their broken placeholder PDFs
    cli = ConvertingCli()
    report = convert_books(cli, root, list(books.values()))
    assert (report.done, report.failed) == (1, 3)
    assert report.reasons == ["o arquivo está danificado ou não é um PDF válido."]  # once
    assert "Dom Casmurro: o arquivo está danificado" in report.errors[0]


def test_the_library_refusing_the_epub(library):
    root, books = library
    real_pdf(root, books["Dom Casmurro"])
    report = convert_books(ConvertingCli(error="biblioteca em uso"), root,
                           [books["Dom Casmurro"]])
    assert report.failed == 1 and report.reasons == ["biblioteca em uso"]


def test_books_left_out_are_counted(library):
    root, books = library
    cortico = books["O Cortiço"]
    cortico.formats["EPUB"] = cortico.formats["PDF"]
    real_pdf(root, books["Dom Casmurro"])
    report = convert_books(ConvertingCli(), root, [books["Dom Casmurro"], cortico])
    assert (report.total, report.done, report.skipped) == (1, 1, 1)
    assert "1 ficaram de fora" in report.summary()


def test_nothing_to_convert(library):
    root, books = library
    books["The Hobbit"].format_path(root, "PDF").unlink()
    with pytest.raises(ConvertError, match="tem PDF"):
        convert_books(ConvertingCli(), root, [books["The Hobbit"]])


def test_cancel_stops_the_batch(library):
    root, books = library
    for book in books.values():
        real_pdf(root, book)
    cancel, cli = threading.Event(), ConvertingCli()

    def progress(done, _total, message):
        if "página 1" in message:
            cancel.set()  # Cancelar while the first book is being converted

    report = convert_books(cli, root, list(books.values()), progress=progress, cancel=cancel)
    assert report.cancelled and report.done == 0 and cli.added == []
    assert report.summary().endswith("(cancelado).")
