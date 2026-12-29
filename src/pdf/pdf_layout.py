"""The content of a PDF page by page: lines of text (with size, weight and position) and
pictures, for the conversion to EPUB.

A PDF has no paragraphs or chapters, only text placed on pages; this module reads what is
there (with PDFium), and converting/layout.py rebuilds the structure. A page with (almost)
no text, e.g. a scanned one, comes as a single picture of the whole page.
"""
from __future__ import annotations

import ctypes
import io
import statistics
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

from .pdf_pages import PdfOpenError
from .pdfium_lock import PDFIUM_LOCK

MIN_PAGE_TEXT = 20  # fewer characters than this: the page is a picture (scanned)
MIN_IMAGE_SIDE = 0.12  # pictures narrower/shorter than this part of the page are skipped
MAX_IMAGES_PER_PAGE = 12
IMAGE_MAX_SIDE = 1600  # pixels (EPUB readers are small screens)
PAGE_MAX_SIDE = 1600
JPEG_QUALITY = 85
_LINE_BREAKS = {"\r", "\n"}
_BOLD_NAMES = ("bold", "black", "heavy", "semibold", "demi")


class ConversionCancelled(Exception):
    """The user cancelled (Cancelar)."""


@dataclass
class TextLine:
    text: str
    size: float  # font size, in points
    bold: bool
    left: float
    bottom: float
    right: float
    top: float  # PDF coordinates: y grows upwards


@dataclass
class PageImage:
    data: bytes  # JPEG
    width: int
    height: int
    top: float  # position on the page (to place it among the lines)
    whole_page: bool = False  # a page without text, rendered whole


@dataclass
class PageContent:
    number: int  # from 1
    width: float
    height: float
    lines: list[TextLine] = field(default_factory=list)
    images: list[PageImage] = field(default_factory=list)


def _jpeg(image) -> tuple[bytes, int, int]:
    """Pillow image -> JPEG bytes (RGB, white under transparency, at most IMAGE_MAX_SIDE)."""
    from PIL import Image

    if image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.split()[-1])
        image = background
    elif image.mode != "RGB":
        image = image.convert("RGB")
    image.thumbnail((IMAGE_MAX_SIDE, IMAGE_MAX_SIDE))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=JPEG_QUALITY)
    return buffer.getvalue(), image.width, image.height


def _font_is_bold(raw, textpage, index: int) -> bool:
    weight = raw.FPDFText_GetFontWeight(textpage, index)
    if weight >= 600:
        return True
    size = raw.FPDFText_GetFontInfo(textpage, index, None, 0, None)
    if size <= 0:
        return False
    buffer = ctypes.create_string_buffer(size)
    flags = ctypes.c_int()
    raw.FPDFText_GetFontInfo(textpage, index, buffer, size, ctypes.byref(flags))
    name = buffer.value.decode("utf-8", "replace").lower()
    return any(word in name for word in _BOLD_NAMES)


def _page_text(textpage, raw) -> str:
    count = textpage.count_chars()
    if count <= 0:
        return ""
    text = textpage.get_text_range(0, count)
    if len(text) != count:  # characters outside the BMP: read one by one, aligned
        text = "".join(chr(raw.FPDFText_GetUnicode(textpage.raw, index) or 32)
                       for index in range(count))
    return text


def _lines(textpage) -> list[TextLine]:
    """The lines of the page in the reading order of PDFium, with size and position.

    PDFium's own line breaks are not enough: a word hyphenated at the end of a line comes
    joined to the next line (with U+FFFE where the hyphen was), so a new line also starts
    when the text jumps to another height."""
    import pypdfium2.raw as raw

    text = _page_text(textpage, raw)
    handle = textpage.raw
    left, right, bottom, top = (ctypes.c_double() for _ in range(4))
    lines: list[TextLine] = []
    current: list[int] = []  # indexes of the characters of the line being read
    boxes: list[tuple[float, float, float, float]] = []
    middle = size = 0.0

    def flush() -> None:
        indexes = [i for i in current if not text[i].isspace()]
        if indexes and boxes:
            sample = sorted({indexes[0], indexes[len(indexes) // 2], indexes[-1]})
            sizes = [raw.FPDFText_GetFontSize(handle, i) for i in sample]
            bold = sum(_font_is_bold(raw, handle, i) for i in sample) * 2 > len(sample)
            lines.append(TextLine(
                text=text[indexes[0]:indexes[-1] + 1], size=statistics.median(sizes),
                bold=bold, left=min(b[0] for b in boxes), bottom=min(b[2] for b in boxes),
                right=max(b[1] for b in boxes), top=max(b[3] for b in boxes)))
        current.clear()
        boxes.clear()

    for index, char in enumerate(text):
        if char in _LINE_BREAKS:
            flush()
            continue
        if char.isspace():
            if current:
                current.append(index)
            continue
        raw.FPDFText_GetCharBox(handle, index, left, right, bottom, top)
        box = (left.value, right.value, bottom.value, top.value)
        if box[1] <= box[0] and box[3] <= box[2]:  # no box (e.g. a generated character)
            if current:
                current.append(index)
            continue
        char_middle = (box[2] + box[3]) / 2
        if boxes and abs(char_middle - middle) > 0.7 * size:
            flush()  # another line (e.g. after a hyphenated word)
        if not boxes:
            middle = char_middle
            size = raw.FPDFText_GetFontSize(handle, index) or (box[3] - box[2]) or 1.0
        current.append(index)
        boxes.append(box)
    flush()
    return lines


def _images(page, width: float, height: float) -> list[PageImage]:
    import pypdfium2.raw as raw

    found: list[PageImage] = []
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
        if len(found) >= MAX_IMAGES_PER_PAGE:
            break
        try:
            left, bottom, right, top = obj.get_bounds()
            if (right - left) < width * MIN_IMAGE_SIDE or (top - bottom) < height * MIN_IMAGE_SIDE:
                continue  # ornaments, bullets, lines
            try:
                picture = obj.get_bitmap(render=True).to_pil()
            except Exception:
                picture = obj.get_bitmap(render=False).to_pil()
            data, w, h = _jpeg(picture)
            found.append(PageImage(data, w, h, top=top))
        except Exception:  # an odd picture is left out, the rest of the page is kept
            continue
    return found


def _is_blank(image) -> bool:
    """A page of one colour (a blank page between chapters): nothing to show."""
    from PIL import ImageStat

    small = image.convert("L").resize((64, 64))
    return ImageStat.Stat(small).stddev[0] < 2.0


def _render_page(page, width: float, height: float) -> PageImage | None:
    scale = min(3.0, PAGE_MAX_SIDE / max(width, height, 1))
    picture = page.render(scale=scale).to_pil()
    if _is_blank(picture):
        return None
    data, w, h = _jpeg(picture)
    return PageImage(data, w, h, top=height, whole_page=True)


def read_pages(path: Path | str, cancel: threading.Event | None = None,
               progress: Callable[[int, int], None] | None = None) -> Iterator[PageContent]:
    """The pages of the PDF, one at a time (pictures are not all kept in memory). Raises
    PdfOpenError (damaged, password) and ConversionCancelled."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        raise PdfOpenError("para converter, instale o pypdfium2 e o Pillow "
                           "(pip install -r requirements.txt).") from None
    with PDFIUM_LOCK:
        try:
            document = pdfium.PdfDocument(str(path))
        except pdfium.PdfiumError as exc:
            if getattr(exc, "err_code", None) == 4:
                raise PdfOpenError("o PDF é protegido por senha.") from None
            raise PdfOpenError("o arquivo está danificado ou não é um PDF válido.") from None
        except OSError as exc:
            raise PdfOpenError(f"não foi possível ler o arquivo ({exc}).") from None
        total = len(document)
    try:
        for index in range(total):
            if cancel is not None and cancel.is_set():
                raise ConversionCancelled()
            if progress:
                progress(index, total)
            with PDFIUM_LOCK:  # page by page: the reader can render in between
                yield_page = _read_page(document, index)
            yield yield_page
    finally:
        with PDFIUM_LOCK:
            document.close()


def _read_page(document, index: int) -> PageContent:
    page = document[index]
    try:
        width, height = page.get_size()
        content = PageContent(number=index + 1, width=width, height=height)
        textpage = page.get_textpage()
        try:
            content.lines = _lines(textpage)
        finally:
            textpage.close()
        if sum(len(line.text) for line in content.lines) < MIN_PAGE_TEXT:
            content.lines = []  # scanned page (or almost empty): the page itself
            rendered = _render_page(page, width, height)
            content.images = [rendered] if rendered is not None else []
        else:
            content.images = _images(page, width, height)
        return content
    finally:
        page.close()
