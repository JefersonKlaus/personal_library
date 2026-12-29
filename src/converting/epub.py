"""Writing an EPUB 3 file (with the EPUB 2 table of contents too, for older readers).

An EPUB is a zip: `mimetype` first (not compressed), META-INF/container.xml pointing to
the package (content.opf: metadata, list of files, reading order), the chapters as XHTML,
the pictures, a style sheet and the table of contents (nav.xhtml and toc.ncx). Pictures
and chapters are written as they come, so a big book is never all in memory.
"""
from __future__ import annotations

import re
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from ..library.manager import OPF_META_PREFIX

MIMETYPE = "application/epub+zip"
_INVALID_XML = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
_MEDIA_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}
# ISO 639-2 (what the library keeps) -> BCP 47 (what EPUB wants)
_LANGUAGES = {
    "por": "pt", "eng": "en", "spa": "es", "fra": "fr", "fre": "fr", "deu": "de",
    "ger": "de", "ita": "it", "nld": "nl", "dut": "nl", "rus": "ru", "jpn": "ja",
    "zho": "zh", "chi": "zh", "kor": "ko", "ara": "ar", "pol": "pl", "tur": "tr",
    "swe": "sv", "dan": "da", "nor": "no", "fin": "fi", "ell": "el", "gre": "el",
    "lat": "la", "cat": "ca", "glg": "gl", "eus": "eu", "baq": "eu", "ces": "cs",
    "cze": "cs", "hun": "hu", "ron": "ro", "rum": "ro", "ukr": "uk", "heb": "he",
}
STYLE = """\
body { margin: 0 4%; line-height: 1.4; }
p { margin: 0; text-indent: 1.3em; text-align: justify; }
h1, h2, h3 { text-align: center; margin: 1.2em 0 0.8em; line-height: 1.2; }
h1 { font-size: 1.6em; } h2 { font-size: 1.3em; } h3 { font-size: 1.1em; }
h1 + p, h2 + p, h3 + p, div.image + p { text-indent: 0; }
div.image { text-align: center; margin: 0.8em 0; }
div.image img { max-width: 100%; max-height: 95vh; }
div.page { text-align: center; margin: 0; padding: 0; }
div.page img { max-width: 100%; max-height: 100vh; }
body.cover { margin: 0; text-align: center; }
body.cover img { max-width: 100%; max-height: 100vh; }
"""


def xml_text(text: str) -> str:
    """Text that can go in XHTML (escaped, without characters XML does not accept)."""
    return escape(_INVALID_XML.sub("", text), quote=True)


def language_tag(code: str | None) -> str:
    code = (code or "").strip().lower()
    if not code:
        return "und"
    if code in _LANGUAGES:
        return _LANGUAGES[code]
    return code if re.fullmatch(r"[a-z]{2,3}(-[a-z0-9]{2,8})*", code) else "und"


@dataclass
class EpubMetadata:
    title: str
    authors: list[str] = field(default_factory=list)
    author_sort: str = ""  # of the first author ('Assis, Machado de')
    language: str = "und"  # BCP 47 (see language_tag)
    identifier: str = ""  # urn:uuid:... (a new one if empty)
    publisher: str = ""
    date: str = ""  # '1899' or '1899-06-15'
    description: str = ""  # plain text
    subjects: list[str] = field(default_factory=list)
    series: str = ""
    series_index: float | None = None
    isbn: str = ""


@dataclass
class _Item:
    id: str
    href: str
    media_type: str
    properties: str = ""


def _xhtml(title: str, body: str, language: str, body_class: str = "") -> str:
    klass = f' class="{body_class}"' if body_class else ""
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"'
        f' lang="{language}" xml:lang="{language}">\n<head>\n<meta charset="utf-8"/>\n'
        f"<title>{xml_text(title)}</title>\n"
        '<link rel="stylesheet" type="text/css" href="style.css"/>\n</head>\n'
        f"<body{klass}>\n{body}\n</body>\n</html>\n")


class EpubWriter:
    """Writes an EPUB little by little; `close()` (or the end of `with`) finishes it. On
    an error inside `with`, the unfinished file is deleted."""

    def __init__(self, path: Path | str, metadata: EpubMetadata) -> None:
        self.path = Path(path)
        self.metadata = metadata
        if not metadata.identifier:
            metadata.identifier = f"urn:uuid:{uuid.uuid4()}"
        self._zip = zipfile.ZipFile(self.path, "w", zipfile.ZIP_DEFLATED)
        # mimetype: the first file, not compressed (how readers recognise an EPUB)
        self._zip.writestr(zipfile.ZipInfo("mimetype"), MIMETYPE,
                           compress_type=zipfile.ZIP_STORED)
        self._zip.writestr("META-INF/container.xml", (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>\n'))
        self._zip.writestr("OEBPS/style.css", STYLE)
        self._items: list[_Item] = [_Item("style", "style.css", "text/css")]
        self._spine: list[str] = []
        self._toc: list[tuple[str, str]] = []  # (title, href)
        self._images = 0
        self._documents = 0
        self._closed = False

    # ------------------------------------------------------------------ content

    def add_image(self, data: bytes, extension: str = "jpg") -> str:
        """Stores a picture; returns its path to use in the chapters."""
        self._images += 1
        href = f"images/image{self._images:04d}.{extension}"
        self._zip.writestr(f"OEBPS/{href}", data, compress_type=zipfile.ZIP_STORED)
        self._items.append(_Item(f"image{self._images:04d}", href, _MEDIA_TYPES[extension]))
        return href

    def set_cover(self, data: bytes, extension: str = "jpg") -> None:
        """The cover: its picture (marked as the cover) and a first page showing it."""
        href = f"images/cover.{extension}"
        self._zip.writestr(f"OEBPS/{href}", data, compress_type=zipfile.ZIP_STORED)
        self._items.append(_Item("cover-image", href, _MEDIA_TYPES[extension], "cover-image"))
        body = f'<div><img src="{href}" alt="{xml_text(self.metadata.title)}"/></div>'
        self._zip.writestr("OEBPS/cover.xhtml", _xhtml(self.metadata.title, body,
                                                       self.metadata.language, "cover"))
        self._items.append(_Item("cover", "cover.xhtml", "application/xhtml+xml"))
        self._spine.insert(0, "cover")

    def add_document(self, title: str, body: str, in_contents: bool = True) -> str:
        """A chapter (the XHTML of its body); `in_contents`: listed in the table of
        contents (the parts of a long chapter are not)."""
        self._documents += 1
        item_id = f"text{self._documents:04d}"
        href = f"{item_id}.xhtml"
        self._zip.writestr(f"OEBPS/{href}", _xhtml(title, body, self.metadata.language))
        self._items.append(_Item(item_id, href, "application/xhtml+xml"))
        self._spine.append(item_id)
        if in_contents:
            self._toc.append((title, href))
        return href

    @property
    def documents(self) -> int:
        return self._documents

    # ------------------------------------------------------------------ finishing

    def _nav(self) -> str:
        entries = "\n".join(f'<li><a href="{href}">{xml_text(title)}</a></li>'
                            for title, href in self._toc)
        body = (f'<nav epub:type="toc" id="toc"><h1>Sumário</h1>\n<ol>\n{entries}\n</ol>'
                "</nav>")
        return _xhtml("Sumário", body, self.metadata.language)

    def _ncx(self) -> str:
        points = "\n".join(
            f'<navPoint id="nav{number}" playOrder="{number}"><navLabel><text>'
            f'{xml_text(title)}</text></navLabel><content src="{href}"/></navPoint>'
            for number, (title, href) in enumerate(self._toc, start=1))
        return (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n<head>'
            f'<meta name="dtb:uid" content="{xml_text(self.metadata.identifier)}"/>'
            '<meta name="dtb:depth" content="1"/><meta name="dtb:totalPageCount" content="0"/>'
            '<meta name="dtb:maxPageNumber" content="0"/></head>\n'
            f"<docTitle><text>{xml_text(self.metadata.title)}</text></docTitle>\n"
            f"<navMap>\n{points}\n</navMap>\n</ncx>\n")

    def _opf(self) -> str:
        m = self.metadata
        meta = [f'<dc:identifier id="bookid">{xml_text(m.identifier)}</dc:identifier>',
                f"<dc:title>{xml_text(m.title)}</dc:title>",
                f"<dc:language>{xml_text(m.language)}</dc:language>"]
        for number, author in enumerate(m.authors or ["Desconhecido"], start=1):
            meta.append(f'<dc:creator id="creator{number}">{xml_text(author)}</dc:creator>')
            meta.append(f'<meta refines="#creator{number}" property="role" '
                        'scheme="marc:relators">aut</meta>')
            if number == 1 and m.author_sort:
                meta.append(f'<meta refines="#creator1" property="file-as">'
                            f"{xml_text(m.author_sort)}</meta>")
        if m.publisher:
            meta.append(f"<dc:publisher>{xml_text(m.publisher)}</dc:publisher>")
        if m.date:
            meta.append(f"<dc:date>{xml_text(m.date)}</dc:date>")
        if m.description:
            meta.append(f"<dc:description>{xml_text(m.description)}</dc:description>")
        meta += [f"<dc:subject>{xml_text(subject)}</dc:subject>" for subject in m.subjects]
        if m.isbn:
            meta.append(f'<dc:identifier id="isbn">urn:isbn:{xml_text(m.isbn)}</dc:identifier>')
        if m.series:
            meta.append(f'<meta property="belongs-to-collection" id="series">'
                        f"{xml_text(m.series)}</meta>")
            meta.append('<meta refines="#series" property="collection-type">series</meta>')
            meta.append(f'<meta name="{OPF_META_PREFIX}series" content="{xml_text(m.series)}"/>')
            if m.series_index is not None:
                position = f"{m.series_index:g}"
                meta.append(f'<meta refines="#series" property="group-position">{position}'
                            "</meta>")
                meta.append(f'<meta name="{OPF_META_PREFIX}series_index" '
                            f'content="{position}"/>')
        modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        meta.append(f'<meta property="dcterms:modified">{modified}</meta>')
        if any(item.id == "cover-image" for item in self._items):
            meta.append('<meta name="cover" content="cover-image"/>')  # for EPUB 2 readers
        manifest = "\n".join(
            f'<item id="{item.id}" href="{item.href}" media-type="{item.media_type}"'
            + (f' properties="{item.properties}"' if item.properties else "") + "/>"
            for item in self._items)
        spine = "\n".join(f'<itemref idref="{item_id}"/>' for item_id in self._spine)
        metadata = "\n".join(meta)
        return (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
            f'unique-identifier="bookid" xml:lang="{m.language}">\n'
            f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n{metadata}\n</metadata>\n'
            f"<manifest>\n{manifest}\n</manifest>\n"
            f'<spine toc="ncx">\n{spine}\n</spine>\n</package>\n')

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._zip.writestr("OEBPS/nav.xhtml", self._nav())
        self._items.append(_Item("nav", "nav.xhtml", "application/xhtml+xml", "nav"))
        self._zip.writestr("OEBPS/toc.ncx", self._ncx())
        self._items.append(_Item("ncx", "toc.ncx", "application/x-dtbncx+xml"))
        self._zip.writestr("OEBPS/content.opf", self._opf())
        self._zip.close()

    def abort(self) -> None:
        """Stops without finishing and deletes the file."""
        self._closed = True
        self._zip.close()
        self.path.unlink(missing_ok=True)

    def __enter__(self) -> "EpubWriter":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if exc_type is None:
            self.close()
        else:
            self.abort()
