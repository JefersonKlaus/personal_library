"""Changing the library from the gallery (metadata, renaming, converting to EPUB).

Every change goes through the library tool, with the same steps: find the tool (or say
it is missing), run the change, and report the books that failed. What to change, and
what to do afterwards, stays with the gallery."""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, Callable

from ..library.cli import LibraryCli
from ..library.converter import ConvertError
from ..library.manager import CONVERT_NAME, PRODUCT
from ..library.metadata_editor import MetadataError
from ..library.renamer import RenameError

if TYPE_CHECKING:  # for the editor only; avoids a circular import
    from .app import PersonalLibraryApp

# Invalid values (or nothing to do), with the message ready to be shown.
INVALID = (MetadataError, RenameError, ConvertError)


class LibraryEdits:
    def __init__(self, app: "PersonalLibraryApp") -> None:
        self.app = app
        # Why the latest change did not run (a dialog that stays open shows it too).
        self.last_error = ""

    def _fail(self, message: str) -> None:
        self.last_error = message
        self.app.log(message, True)

    def tool(self) -> LibraryCli | None:
        """The tool that changes the library, or None (with the message already shown)."""
        self.last_error = ""
        if self.app.busy:
            self.last_error = "Aguarde: outra tarefa está em andamento."
            return None
        if self.app.library is None:
            self.last_error = "Nenhuma biblioteca aberta."
            return None
        cli = self.app.cli()
        if cli is None:
            self._fail(f"{PRODUCT} não encontrado: instale-o para alterar a biblioteca.")
        return cli

    def converter_problem(self) -> str | None:
        """Why books cannot be converted right now (None: they can). Nothing is logged:
        the convert dialog shows it."""
        if self.app.busy:
            return "Aguarde: outra tarefa está em andamento."
        if self.app.library is None:
            return "Nenhuma biblioteca aberta."
        cli = self.app.cli()
        if cli is None:
            return f"{PRODUCT} não encontrado: instale-o para converter livros."
        if cli.converter() is None:
            return (f"O conversor do {PRODUCT} ({CONVERT_NAME}) não foi encontrado. Ele vem "
                    f"junto com o {PRODUCT}: confira a instalação.")
        return None

    async def run(self, change: Callable[..., Any], *args: Any, label: str) -> Any | None:
        """Runs `change(cli, library, *args)` book by book, with progress and Cancelar,
        and logs the books that failed. The report, or None if nothing ran."""
        cli = self.tool()
        if cli is None:
            return None
        try:
            report = await self.app.run_job(change, cli, self.app.library, *args, label=label)
        except INVALID as exc:
            self._fail(str(exc))
            return None
        self.app.log_errors(report.errors)
        return report

    async def run_one(self, change: Callable[..., tuple[bool, str]],
                      *args: Any) -> tuple[bool, str] | None:
        """A single quick change (no progress): (ok, error), or None if nothing ran."""
        cli = self.tool()
        if cli is None:
            return None
        self.app.set_busy(True)
        try:
            return await asyncio.to_thread(change, cli, self.app.library, *args)
        except INVALID as exc:
            return False, str(exc)
        finally:
            self.app.set_busy(False)
