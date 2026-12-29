"""Writing EPUB files: structure readers expect, metadata, contents, valid XML."""
import shutil
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pytest

from src.converting.epub import EpubMetadata, EpubWriter, language_tag, xml_text

OPF = "{http://www.idpf.org/2007/opf}"
DC = "{http://purl.org/dc/elements/1.1/}"


def epubcheck(path: Path) -> str | None:
    """The official EPUB validator, when it is installed (pip install epubcheck + Java);
    None when it is not available."""
    try:
        import epubcheck as checker
    except ImportError:
        return None
    jar = Path(checker.__file__).parent / "epubcheck.jar"
    if not jar.is_file() or shutil.which("java") is None:
        return None
    done = subprocess.run(["java", "-jar", str(jar), str(path)], capture_output=True,
                          text=True, timeout=300)
    return done.stdout + done.stderr


def write_sample(path, **changes):
    metadata = EpubMetadata(title="Dom Casmurro & Cia", authors=["Machado de Assis", "Outro"],
                            author_sort="Assis, Machado de", language="pt",
                            publisher="Garnier", date="1899-06-15",
                            description="Um <clássico>.", subjects=["Romance", "Brasil"],
                            series="Clássicos", series_index=2.0, isbn="9788535910667")
    for key, value in changes.items():
        setattr(metadata, key, value)
    with EpubWriter(path, metadata) as writer:
        writer.set_cover(b"\xff\xd8\xff fake jpeg")
        image = writer.add_image(b"\xff\xd8\xff picture")
        writer.add_document("Capítulo 1", f'<h1>Capítulo 1</h1>\n<p>Texto.</p>\n'
                                          f'<div class="image"><img src="{image}" alt=""/></div>')
        writer.add_document("Capítulo 1", "<p>Continuação.</p>", in_contents=False)
        writer.add_document("Capítulo 2", "<h1>Capítulo 2</h1>\n<p>Fim.</p>")
    return path


def test_structure_readers_expect(tmp_path):
    epub = write_sample(tmp_path / "livro.epub")
    with zipfile.ZipFile(epub) as archive:
        first = archive.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
        assert archive.read("mimetype") == b"application/epub+zip"
        container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
        assert container[0][0].get("full-path") == "OEBPS/content.opf"
        for name in archive.namelist():  # every XML file is well formed
            if name.endswith((".xhtml", ".opf", ".ncx", ".xml")):
                ElementTree.fromstring(archive.read(name))
        opf = ElementTree.fromstring(archive.read("OEBPS/content.opf"))
        hrefs = {item.get("href") for item in opf.iter(f"{OPF}item")}
        assert all(f"OEBPS/{href}" in archive.namelist() for href in hrefs)
        spine = [ref.get("idref") for ref in opf.iter(f"{OPF}itemref")]
        assert spine == ["cover", "text0001", "text0002", "text0003"]
        nav = archive.read("OEBPS/nav.xhtml").decode()
        assert nav.count("<li>") == 2  # the continuation of chapter 1 is not listed
        assert "toc.ncx" in hrefs


def test_metadata(tmp_path):
    with zipfile.ZipFile(write_sample(tmp_path / "livro.epub")) as archive:
        opf = ElementTree.fromstring(archive.read("OEBPS/content.opf"))
    meta = opf.find(f"{OPF}metadata")
    assert meta.find(f"{DC}title").text == "Dom Casmurro & Cia"
    assert [c.text for c in meta.iter(f"{DC}creator")] == ["Machado de Assis", "Outro"]
    assert meta.find(f"{DC}language").text == "pt"
    assert [s.text for s in meta.iter(f"{DC}subject")] == ["Romance", "Brasil"]
    assert meta.find(f"{DC}description").text == "Um <clássico>."
    identifiers = [i.text for i in meta.iter(f"{DC}identifier")]
    assert identifiers[0].startswith("urn:uuid:") and "urn:isbn:9788535910667" in identifiers
    props = {m.get("property"): m.text for m in meta.iter(f"{OPF}meta") if m.get("property")}
    assert props["belongs-to-collection"] == "Clássicos" and props["group-position"] == "2"
    assert props["file-as"] == "Assis, Machado de"
    cover = [i for i in opf.iter(f"{OPF}item") if i.get("properties") == "cover-image"]
    assert len(cover) == 1


def test_text_is_escaped_and_cleaned():
    assert xml_text('a < b & "c"\x00\x07\ufffe') == "a &lt; b &amp; &quot;c&quot;"


def test_language_tags():
    assert language_tag("por") == "pt" and language_tag("eng") == "en"
    assert language_tag("") == "und" and language_tag(None) == "und"
    assert language_tag("tup") == "tup"  # no 2-letter code: the 3-letter one is valid
    assert language_tag("português") == "und"


def test_an_error_leaves_no_half_written_file(tmp_path):
    target = tmp_path / "livro.epub"
    with pytest.raises(RuntimeError):
        with EpubWriter(target, EpubMetadata(title="T")) as writer:
            writer.add_document("Um", "<p>x</p>")
            raise RuntimeError("falhou")
    assert not target.exists()


def test_valid_for_the_official_checker(tmp_path):
    """epubcheck (the validator of the EPUB standard); skipped when not installed."""
    from PIL import Image

    cover, picture = tmp_path / "c.jpg", tmp_path / "p.jpg"
    Image.new("RGB", (60, 90), "navy").save(cover)
    Image.new("RGB", (60, 40), "red").save(picture)
    epub = tmp_path / "livro.epub"
    with EpubWriter(epub, EpubMetadata(title="Livro", authors=["Ana"], language="pt",
                                       series="S", series_index=1.0)) as writer:
        writer.set_cover(cover.read_bytes())
        href = writer.add_image(picture.read_bytes())
        writer.add_document("Um", f'<h1>Um</h1><p>Texto.</p><div class="image">'
                                  f'<img src="{href}" alt=""/></div>')
    report = epubcheck(epub)
    if report is None:
        pytest.skip("epubcheck não instalado (pip install epubcheck, precisa de Java)")
    assert "No errors or warnings detected" in report, report
