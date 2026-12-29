"""Command line tools of the library: add, change, remove, create and convert.

Only the library program itself may change it (it owns the database); the app never
writes inside the library folder. While another program is using a library, the tool
refuses access (so the database is not corrupted).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..core.models import BookEntry
from .location import is_library
from .manager import CLI_NAME, CONVERT_NAME, INSTALL_DIRS, LANGUAGE_ENV

_ADDED_IDS = re.compile(r"Added book ids?:\s*([\d,\s]+)", re.I)
LIBRARY_IN_USE = ("A biblioteca está sendo usada por outro programa (por exemplo, um "
                  "gerenciador ou leitor de e-books). Feche esse programa e tente de novo.")
CONVERT_TIMEOUT = 1800  # seconds for one book: a big PDF can take many minutes
CANCELLED = "cancelado"


@dataclass
class AddResult:
    """Result of adding a book."""

    ok: bool
    book_ids: list[int] = field(default_factory=list)
    message: str = ""
    duplicate: bool = False  # the library already had a book with the same title and author


def find_cli(custom: str | None = None) -> Path | None:
    """Looks for the executable (given path, PATH and common installation folders)."""
    candidates: list[Path] = []
    if custom:
        given = Path(custom)
        candidates += [given] if given.is_file() else [given / f"{CLI_NAME}.exe", given / CLI_NAME]
    on_path = shutil.which(CLI_NAME)
    if on_path:
        candidates.append(Path(on_path))
    for folder in INSTALL_DIRS:
        candidates += [Path(folder) / f"{CLI_NAME}.exe", Path(folder) / CLI_NAME]
    return next((item for item in candidates if item.is_file()), None)


def find_converter(cli_executable: Path | None = None) -> Path | None:
    """The converter: next to the library tool (same installation), on PATH or in the
    common installation folders."""
    candidates: list[Path] = []
    if cli_executable is not None:
        folder = Path(cli_executable).parent
        candidates += [folder / f"{CONVERT_NAME}.exe", folder / CONVERT_NAME]
    on_path = shutil.which(CONVERT_NAME)
    if on_path:
        candidates.append(Path(on_path))
    for folder in INSTALL_DIRS:
        candidates += [Path(folder) / f"{CONVERT_NAME}.exe", Path(folder) / CONVERT_NAME]
    return next((item for item in candidates if item.is_file()), None)


def convert_command(converter: Path, source: Path, target: Path, opf: Path | None = None,
                    cover: Path | None = None) -> list[str]:
    """`ebook-convert book.pdf book.epub`, with the metadata (OPF) and cover of the library
    instead of what is inside the PDF."""
    command = [str(converter), str(source), str(target)]
    if opf is not None:
        command.append(f"--read-metadata-from-opf={opf}")
    if cover is not None:
        command.append(f"--cover={cover}")
    return command


def _convert_error(output: str) -> str:
    """The converter prints a long log (with lines like "Running transforms", so the
    "library in use" check does not apply); the last line says what went wrong."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if not lines:
        return "erro desconhecido na conversão"
    last = lines[-1]
    lowered = output.lower()
    if "drm" in lowered:
        return "o PDF é protegido (DRM) e não pode ser convertido"
    if "password" in lowered or "encrypted" in lowered:
        return "o PDF é protegido por senha"
    return last if len(last) <= 300 else last[:297] + "…"


def add_command(executable: Path, library: Path, book_file: Path, entry: BookEntry,
                tags: list[str], cover: Path | None = None,
                allow_duplicate: bool = False) -> list[str]:
    """Builds the 'add' command. Uses `--option=value` so that a title starting with '-'
    is not mistaken for an option."""
    command = [str(executable), "add", "--with-library", str(library)]
    if allow_duplicate:
        command.append("--duplicates")
    command += [f"--title={entry.title}", f"--authors={entry.author}"]
    if entry.series:
        command += [f"--series={entry.series}", f"--series-index={entry.series_index or 1:g}"]
    if entry.language:
        command.append(f"--languages={entry.language}")
    if tags:
        command.append(f"--tags={','.join(tags)}")
    if cover is not None:
        command.append(f"--cover={cover}")
    command.append(str(book_file))
    return command


def parse_added_ids(output: str) -> list[int]:
    """Reads the ids reported in 'Added book ids: 12, 13'."""
    match = _ADDED_IDS.search(output)
    return [int(item) for item in re.findall(r"\d+", match.group(1))] if match else []


def _error_message(output: str) -> str:
    """Message for the user. A library in use becomes a clear explanation, instead of the
    last line (technical, in English) of the tool output."""
    output = output.strip()
    if "running" in output.lower():
        return LIBRARY_IN_USE
    return output.splitlines()[-1] if output else "erro desconhecido"


class LibraryCli:
    """Runs the command line tool of the library."""

    def __init__(self, executable: Path, timeout: int = 300) -> None:
        self.executable = Path(executable)
        self.timeout = timeout

    @classmethod
    def find(cls, custom: str | None = None) -> "LibraryCli | None":
        executable = find_cli(custom)
        return cls(executable) if executable else None

    @staticmethod
    def _options() -> dict:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        # The tool translates the messages to the language of the program ("IDs de livro
        # adicionados: 12"); in English, reading "Added book ids" is reliable. Output
        # decoded with "replace": an accented title must not bring the import down.
        env = {**os.environ, LANGUAGE_ENV: "en", "PYTHONIOENCODING": "utf-8"}
        return dict(text=True, encoding="utf-8", errors="replace", creationflags=flags,
                    env=env)

    def _run(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(args, capture_output=True, timeout=self.timeout, check=False,
                              **self._options())

    @classmethod
    def _run_cancellable(cls, args: list[str], timeout: float,
                         cancel: threading.Event | None) -> subprocess.CompletedProcess[str] | None:
        """Like _run, for long commands: stops the process when `cancel` is set (returns
        None) or when `timeout` runs out (raises subprocess.TimeoutExpired)."""
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, **cls._options())
        started = time.monotonic()
        while True:
            try:
                output, _ = process.communicate(timeout=0.3)
                return subprocess.CompletedProcess(args, process.returncode, output, "")
            except subprocess.TimeoutExpired:
                if cancel is not None and cancel.is_set():
                    process.kill()
                    process.communicate()
                    return None
                if time.monotonic() - started > timeout:
                    process.kill()
                    process.communicate()
                    raise

    def add_book(self, library: Path, book_file: Path, entry: BookEntry, tags: list[str],
                 cover: Path | None = None, allow_duplicate: bool = False) -> AddResult:
        """Adds a book. The metadata that does not fit on the command line (sort name,
        date, publisher) is read by the tool from the OPF with the same name next to
        `book_file`."""
        command = add_command(self.executable, library, book_file, entry, tags, cover,
                              allow_duplicate)
        try:
            done = self._run(command)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return AddResult(False, message=f"não foi possível executar: {exc}")
        output = f"{done.stdout}\n{done.stderr}"
        ids = parse_added_ids(output)
        if done.returncode == 0 and ids:
            return AddResult(True, ids)
        if done.returncode == 0:
            return AddResult(False, message="já existe na biblioteca", duplicate=True)
        return AddResult(False, message=_error_message(output))

    def remove_books(self, library: Path, ids: list[int]) -> tuple[bool, str]:
        """Removes books (they go to the library recycle bin). Returns (ok, error)."""
        if not ids:
            return True, ""
        command = [str(self.executable), "remove", "--with-library", str(library),
                   ",".join(str(book_id) for book_id in ids)]
        try:
            done = self._run(command)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"não foi possível executar: {exc}"
        return (True, "") if done.returncode == 0 else (
            False, _error_message(f"{done.stdout}\n{done.stderr}"))

    def set_fields(self, library: Path, book_id: int, fields: dict[str, str]) -> tuple[bool, str]:
        """Changes fields of a book (e.g. {'title': ..., 'sort': ...}). Returns (ok, error).

        Changing the title also renames the book folder; the tool is the one doing it.
        """
        command = [str(self.executable), "set_metadata", "--with-library", str(library)]
        command += [f"--field={name}:{value}" for name, value in fields.items()]
        command.append(str(book_id))
        try:
            done = self._run(command)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"não foi possível executar: {exc}"
        return (True, "") if done.returncode == 0 else (
            False, _error_message(f"{done.stdout}\n{done.stderr}"))

    def converter(self) -> Path | None:
        """The converter of the same installation (None if it is not there)."""
        return find_converter(self.executable)

    def convert(self, source: Path, target: Path, opf: Path | None = None,
                cover: Path | None = None, cancel: threading.Event | None = None,
                timeout: float = CONVERT_TIMEOUT) -> tuple[bool, str]:
        """Converts `source` (PDF) into `target` (EPUB). Returns (ok, error); a conversion
        stopped by `cancel` returns (False, CANCELLED)."""
        converter = self.converter()
        if converter is None:
            return False, f"conversor ({CONVERT_NAME}) não encontrado"
        try:
            done = self._run_cancellable(convert_command(converter, source, target, opf, cover),
                                         timeout, cancel)
        except subprocess.TimeoutExpired:
            return False, f"a conversão passou de {int(timeout // 60)} minutos e foi interrompida"
        except OSError as exc:
            return False, f"não foi possível executar: {exc}"
        if done is None:
            return False, CANCELLED
        if done.returncode != 0 or not Path(target).is_file():
            return False, _convert_error(done.stdout or "")
        return True, ""

    def add_format(self, library: Path, book_id: int, book_file: Path) -> tuple[bool, str]:
        """Adds a file as one more format of the book (an existing one of the same format
        is replaced). Returns (ok, error)."""
        command = [str(self.executable), "add_format", "--with-library", str(library),
                   str(book_id), str(book_file)]
        try:
            done = self._run(command)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"não foi possível executar: {exc}"
        return (True, "") if done.returncode == 0 else (
            False, _error_message(f"{done.stdout}\n{done.stderr}"))

    def create_library(self, path: Path | str) -> tuple[bool, str]:
        """Creates an empty library in an empty or non-existing folder. Returns (ok, error).

        The tool itself creates it, so the database comes in the format of the installed
        version.
        """
        path = Path(path)
        if is_library(path):
            return True, ""
        if path.exists() and (not path.is_dir() or any(path.iterdir())):
            return False, f"{path} não está vazia; a biblioteca nova precisa de uma pasta vazia."
        created = not path.exists()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return False, f"não foi possível criar a pasta: {exc}"
        try:
            done = self._run([str(self.executable), "--with-library", str(path), "list"])
        except (OSError, subprocess.TimeoutExpired) as exc:
            error = f"não foi possível executar: {exc}"
        else:
            if done.returncode == 0 and is_library(path):
                return True, ""
            error = _error_message(f"{done.stdout}\n{done.stderr}")
        if created:  # does not leave behind the folder the app created
            shutil.rmtree(path, ignore_errors=True)
        return False, error
