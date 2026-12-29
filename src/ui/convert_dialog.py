"""Dialog "Converter para EPUB" of the gallery (right button on a book).

Like "Editar metadados": one book, or the selected books. It shows what will happen to
each one (converted, already has an EPUB, has no PDF) before anything runs; problems
(the library tool missing, nothing to convert) show in the red box on top. The conversion
(done by the app itself, converting/converter.py) runs in the background, with the
progress and Cancelar in the status bar.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Awaitable, Callable

import flet as ft

from ..converting.converter import ConvertPlan, ConvertReport, plan_conversion
from ..library.database import LibraryBook
from .widgets import error_banner, error_text

# `on_convert(books, replace)`: starts the conversion (the dialog is already closed).
ConvertFn = Callable[[list[LibraryBook], bool], Awaitable[None]]
MAX_NAMES = 5
MAX_ERRORS = 10  # in the window with the errors (the log has all of them)
NOTE = ("A conversão é feita pelo próprio app, um livro por vez, com os dados e a capa da "
        "biblioteca: o texto é reorganizado em parágrafos e capítulos, e as imagens vão "
        "junto. Acompanhe na barra de status (Cancelar para parar). O PDF continua no "
        "livro; o EPUB é adicionado a ele. Páginas escaneadas (só imagem) entram como "
        "imagem, sem texto.")


def _names(books: list[LibraryBook]) -> str:
    names = ", ".join(book.title for book in books[:MAX_NAMES])
    more = f" e mais {len(books) - MAX_NAMES}" if len(books) > MAX_NAMES else ""
    return names + more


class ConvertDialog:
    """Confirms which books are converted; `on_convert` does the work."""

    def __init__(self, books: list[LibraryBook], library: Path, on_convert: ConvertFn,
                 close: Callable[[], None], update: Callable[[], None],
                 problem: str | None = None) -> None:
        self.books, self.on_convert, self.close, self.update = books, on_convert, close, update
        self.problem = problem
        self.plan: ConvertPlan = plan_conversion(books, library)
        self.error = error_text()
        self.error_banner = error_banner(self.error)
        self.summary = ft.Column(spacing=4, controls=[])
        self.replace = ft.Checkbox(
            label=("Substituir o EPUB que ele já tem" if len(books) == 1
                   else "Substituir o EPUB dos livros que já têm um"),
            value=False, visible=bool(self.plan.with_epub), on_change=self.on_replace)
        self.btn_convert = ft.FilledButton("Converter", icon=ft.Icons.TRANSFORM,
                                           on_click=self.convert)
        title = (f"Converter para EPUB: {books[0].title}" if len(books) == 1
                 else f"Converter {len(books)} livros para EPUB")
        self.dialog = ft.AlertDialog(
            modal=True, title=ft.Text(title, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
            content=ft.Column(tight=True, spacing=10, width=560, controls=[
                self.error_banner, self.summary, self.replace,
                ft.Text(NOTE, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ]),
            actions=[ft.TextButton("Cancelar", on_click=lambda _e: self.close()),
                     self.btn_convert])
        self._refresh()

    # ------------------------------------------------------------------ state

    def to_convert(self) -> list[LibraryBook]:
        return self.plan.to_convert(bool(self.replace.value))

    def _lines(self) -> list[str]:
        plan, many = self.plan, len(self.books) > 1
        count = len(self.to_convert())
        if not many:
            if plan.no_pdf:
                return ["Este livro não tem PDF para converter."]
            if plan.with_epub and not count:
                return ["Este livro já tem EPUB. Marque a opção abaixo para convertê-lo "
                        "de novo."]
            return ["O PDF deste livro será convertido para EPUB."]
        lines = [f"{count} de {len(self.books)} livros serão convertidos."]
        if plan.with_epub:
            kept = "serão convertidos de novo" if self.replace.value else "ficam como estão"
            lines.append(f"{len(plan.with_epub)} já têm EPUB ({kept}): "
                         f"{_names(plan.with_epub)}.")
        if plan.no_pdf:
            lines.append(f"{len(plan.no_pdf)} não têm PDF (ficam de fora): "
                         f"{_names(plan.no_pdf)}.")
        return lines

    def _refresh(self) -> None:
        self.summary.controls = [ft.Text(line, size=13) for line in self._lines()]
        count = len(self.to_convert())
        self.btn_convert.content = f"Converter {count}" if len(self.books) > 1 else "Converter"
        self.btn_convert.disabled = self.problem is not None or count == 0
        if self.problem is not None:
            self.error.value, self.error_banner.visible = self.problem, True

    # ------------------------------------------------------------------ events

    def on_replace(self, _event: Any) -> None:
        self._refresh()
        self.update()

    async def convert(self, _event: Any) -> None:
        books = self.to_convert()
        if self.problem is not None or not books:
            self.error.value = (self.problem
                                or "Nenhum dos livros selecionados tem PDF para converter.")
            self.error_banner.visible = True
            self.update()
            return
        self.close()
        await self.on_convert(books, bool(self.replace.value))


def failures_dialog(report: ConvertReport, close: Callable[[], None]) -> ft.AlertDialog:
    """At the end of a conversion with errors: what failed and why, hard to miss."""
    errors = report.errors[:MAX_ERRORS]
    more = len(report.errors) - len(errors)
    return ft.AlertDialog(
        title=ft.Text("Conversão com erros"),
        content=ft.Column(tight=True, spacing=10, width=560, scroll=ft.ScrollMode.AUTO,
                          controls=[
            error_banner(error_text(report.summary()), visible=True),
            *[ft.Text(f"• {line}", size=13, selectable=True) for line in errors],
            *([ft.Text(f"e mais {more} (veja o Registro).", size=12)] if more else []),
        ]),
        actions=[ft.TextButton("Fechar", on_click=lambda _e: close())])
