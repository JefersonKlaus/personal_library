"""The content of PDF pages for the conversion: lines (size, weight, position) and pictures."""
import threading

import pytest

from helpers import make_book_pdf, make_pdf
from src.pdf.pdf_layout import ConversionCancelled, read_pages
from src.pdf.pdf_pages import PdfOpenError


def _canvas_pdf(path, draw):
    from reportlab.lib.pagesizes import A5
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(str(path), pagesize=A5)
    draw(pdf, *A5)
    pdf.save()
    return path


def test_lines_have_size_weight_and_position(tmp_path):
    pages = list(read_pages(make_book_pdf(tmp_path / "livro.pdf", chapters=1)))
    lines = {line.text: line for line in pages[1].lines}
    header, number, heading = lines["Histórias do Interior"], lines["2"], lines["Capítulo 1"]
    first, second = [line for line in pages[1].lines if line.text.startswith(("O menino",
                                                                              "balançavam"))][:2]
    assert round(header.size) == 8 and round(heading.size) == 20 and round(first.size) == 11
    assert heading.bold and not first.bold and not header.bold
    assert header.top > heading.top > first.top > second.top > number.top  # y grows upwards
    assert first.left > second.left  # the first line of the paragraph is indented


def test_a_word_hyphenated_at_the_end_of_a_line_stays_on_its_line(tmp_path):
    """PDFium joins "extraordi-" with the next line; they are split again by height."""
    def draw(pdf, width, height):
        pdf.setFont("Times-Roman", 11)
        pdf.drawString(40, height - 80, "Uma coisa extraordi-")
        pdf.drawString(40, height - 94, "nária aconteceu ontem.")

    [page] = read_pages(_canvas_pdf(tmp_path / "h.pdf", draw))
    texts = [line.text for line in page.lines]
    assert len(texts) == 2 and texts[1] == "nária aconteceu ontem."
    assert texts[0].startswith("Uma coisa extraordi")


def test_pictures_and_scanned_or_blank_pages(tmp_path):
    from PIL import Image

    figure, scan = tmp_path / "f.png", tmp_path / "s.png"
    Image.new("RGB", (600, 400), "steelblue").save(figure)
    Image.effect_noise((400, 560), 80).convert("RGB").save(scan)

    def draw(pdf, width, height):
        pdf.setFont("Times-Roman", 11)
        pdf.drawString(40, height - 60, "Um texto com uma figura logo abaixo dele.")
        pdf.drawImage(str(figure), 40, height - 300, 240, 160)
        pdf.drawImage(str(tmp_path / "s.png"), 40, height - 330, 5, 5)  # an ornament
        pdf.showPage()
        pdf.showPage()  # blank
        pdf.drawImage(str(scan), 0, 0, width, height)  # scanned: no text at all
        pdf.showPage()

    pages = list(read_pages(_canvas_pdf(tmp_path / "p.pdf", draw)))
    assert len(pages) == 3
    [figure_image] = pages[0].images  # the ornament is left out
    assert not figure_image.whole_page and figure_image.data[:3] == b"\xff\xd8\xff"
    assert pages[1].lines == [] and pages[1].images == []  # blank: nothing
    [whole] = pages[2].images
    assert whole.whole_page and pages[2].lines == []


def test_damaged_or_locked_pdfs(tmp_path):
    broken = tmp_path / "x.pdf"
    broken.write_bytes(b"%PDF-1.4 quebrado")
    with pytest.raises(PdfOpenError, match="danificado"):
        list(read_pages(broken))
    from reportlab.pdfgen import canvas

    locked = canvas.Canvas(str(tmp_path / "l.pdf"), encrypt="segredo")
    locked.drawString(72, 720, "texto")
    locked.save()
    with pytest.raises(PdfOpenError, match="senha"):
        list(read_pages(tmp_path / "l.pdf"))


def test_cancel_and_progress(tmp_path):
    pdf = make_pdf(tmp_path / "a.pdf", text="uma linha de texto comprida o bastante", pages=4)
    seen, cancel = [], threading.Event()

    def progress(index, total):
        seen.append((index, total))
        if index == 1:
            cancel.set()

    with pytest.raises(ConversionCancelled):
        for _page in read_pages(pdf, cancel, progress):
            pass
    assert seen == [(0, 4), (1, 4)]
