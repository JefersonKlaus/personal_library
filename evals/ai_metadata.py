"""Measures how well "Usar Groq AI" fills in the data, over books with known answers.

    python -m evals.ai_metadata --no-ai            what the app works out alone (no network)
    python -m evals.ai_metadata                    with the AI: needs GROQ_API_KEY
    python -m evals.ai_metadata --model NAME       to compare models

Run it before and after changing the prompt, the schema or the default model. The books are
in ai_metadata_cases.json: the PDFs are made on the fly from the file name and the lines of
the first page, and go through the same analysis as in the Importar tab. A field missing from
"expected" is not checked; a list (except in "authors") holds the accepted answers.
When a real book comes out wrong, add its clues there.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

from src.core.models import BookEntry, ImportOptions
from src.core.text import fold
from src.importing.ai_metadata import fill_with_ai
from src.importing.analysis import build_entry
from src.importing.groq_client import API_KEY_ENV, DEFAULT_MODEL, GroqClient

CASES_FILE = Path(__file__).with_name("ai_metadata_cases.json")
FIELDS = ("title", "authors", "series", "volume", "year", "publisher", "language")


def load_cases() -> list[dict]:
    return json.loads(CASES_FILE.read_text(encoding="utf-8"))


def make_case_pdf(case: dict, folder: Path) -> Path:
    from reportlab.pdfgen import canvas

    path = folder / case["file"]
    pdf = canvas.Canvas(str(path))
    if case.get("pdf_title"):
        pdf.setTitle(case["pdf_title"])
    if case.get("pdf_author"):
        pdf.setAuthor(case["pdf_author"])
    for number, line in enumerate(case["text"]):
        pdf.drawString(72, 720 - 24 * number, line)
    pdf.showPage()
    pdf.save()
    return path


def _plain(value: object) -> object:
    """Case, accents, punctuation and the word "Editora" do not count as mistakes."""
    if not isinstance(value, str):
        return value
    words = "".join(c if c.isalnum() else " " for c in fold(value)).split()
    return " ".join(word for word in words if word != "editora")


def is_right(field: str, got: object, expected: object) -> bool:
    if field == "authors":
        return {_plain(name) for name in got} == {_plain(name) for name in expected}
    accepted = expected if isinstance(expected, list) else [expected]
    return _plain(got or None) in [_plain(value or None) for value in accepted]


def mistakes(entry: BookEntry, expected: dict) -> dict[str, tuple[object, object]]:
    """field -> (got, expected), only for the wrong ones."""
    got = {field: getattr(entry, field, None) for field in FIELDS} | {"volume": entry.series_index}
    return {field: (got[field], value) for field, value in expected.items()
            if not is_right(field, got[field], value)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-ai", action="store_true", help="only what the app works out alone")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    key = os.environ.get(API_KEY_ENV, "").strip()
    if not args.no_ai and not key:
        print(f"Set {API_KEY_ENV}, or use --no-ai.", file=sys.stderr)
        return 2

    cases = load_cases()
    with tempfile.TemporaryDirectory() as folder:
        entries = [build_entry(make_case_pdf(case, Path(folder)), ImportOptions())
                   for case in cases]
        if not args.no_ai:
            report = fill_with_ai(entries, GroqClient(key, args.model), {}, progress=lambda d, t, m:
                                  print(f"\r{d}/{t}", end="", file=sys.stderr))
            print(file=sys.stderr)
            if report.failed:  # an unanswered book would be scored with the data of the app
                print("Not measured, some books got no answer:", *report.errors, sep="\n  ",
                      file=sys.stderr)
                return 1

    checked, right = Counter(), Counter()
    for case, entry in zip(cases, entries, strict=True):
        wrong = mistakes(entry, case["expected"])
        checked.update(case["expected"].keys())
        right.update(case["expected"].keys() - wrong.keys())
        for field, (got, expected) in wrong.items():
            print(f"{case['file']}: {field} = {got!r}, expected {expected!r}")
    print(f"\n{'app alone' if args.no_ai else args.model}, {len(cases)} books")
    for field in FIELDS:
        print(f"  {field:<10} {right[field]:>3}/{checked[field]:<3} "
              f"{right[field] / checked[field]:.0%}")
    print(f"  {'total':<10} {right.total():>3}/{checked.total():<3} "
          f"{right.total() / checked.total():.0%}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # the Windows console may not be in UTF-8
    sys.exit(main())
