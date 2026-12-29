"""The main flow with the real calibredb, in a temporary library (a few seconds).

    python .claude/skills/verificar-app/smoke_calibre.py

Create library -> import -> edit one and several -> rename series -> convert -> export ->
undo. It covers what the tests skip on Windows. Needs Calibre; touches no real library.
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from helpers import make_book_pdf  # noqa: E402
from src.converting.converter import convert_books  # noqa: E402
from src.core.models import ImportOptions  # noqa: E402
from src.exporting.exporter import ExportOptions, export_books  # noqa: E402
from src.importing.analysis import build_entry  # noqa: E402
from src.importing.importer import import_books, latest_import, undo_import  # noqa: E402
from src.library.cli import LibraryCli  # noqa: E402
from src.library.database import load_library  # noqa: E402
from src.library.metadata_editor import apply_changes  # noqa: E402
from src.library.renamer import rename_series  # noqa: E402


def check(step: str, good: object, detail: object = "") -> None:
    print(f"{'ok  ' if good else 'FAIL'} {step}{'' if good else f': {detail}'}", flush=True)
    if not good:
        raise SystemExit(1)


def main() -> None:
    cli = LibraryCli.find()
    check("calibredb found", cli, "install Calibre or put it in the PATH")
    with tempfile.TemporaryDirectory(prefix="verificar-app-") as folder:
        work = Path(folder)
        library, records = work / "Biblioteca", work / "imports"

        good, error = cli.create_library(library)
        check("create library", good and load_library(library) == [], error)

        options = ImportOptions(tags=["teste"])
        pdfs = [make_book_pdf(work / "Ana Lima - Verão.pdf"),
                make_book_pdf(work / "Saga - Vol 1.pdf"),
                make_book_pdf(work / "Saga - Vol 2.pdf", chapters=2)]
        report = import_books([build_entry(pdf, options) for pdf in pdfs], library, options,
                              cli, records_dir=records)
        books = load_library(library)
        check("import 3 books, 2 of them volumes", len(books) == 3, report.errors)

        apply_changes(cli, library, books[:1], {"publisher": "Editora Única"})
        apply_changes(cli, library, load_library(library), {"tags": "ação, férias"})
        books = load_library(library)
        check("edit one book", [b.publisher for b in books].count("Editora Única") == 1, books)
        check("edit several books", all(set(b.tags) == {"ação", "férias"} for b in books), books)

        renamed = rename_series(cli, library, books, "Saga", "Saga Nova")
        books = load_library(library)
        check("rename series", [b.series for b in books].count("Saga Nova") == 2, renamed.errors)

        converted = convert_books(cli, library, books)
        books = load_library(library)
        check("convert to EPUB", all(b.format_path(library, "EPUB") for b in books),
              converted.errors)

        exported, _items = export_books(books, library, work / "saida", ExportOptions())
        files = sorted(p.suffix for p in (work / "saida").rglob("*.*") if p.is_file())
        check("export", files.count(".pdf") == files.count(".epub") == 3, exported.errors)

        count, error = undo_import(latest_import(library, records), cli)
        check("undo import", count == 3 and load_library(library) == [], error)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
