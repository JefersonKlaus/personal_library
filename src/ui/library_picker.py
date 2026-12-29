"""Choosing the library (the "Biblioteca" part of Configurações): use a known one, pick or
type a folder, or create a new one.

Shows the library in use, or a warning when there is none (first run, or the chosen one
was moved or deleted).
"""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

import flet as ft

from ..library.cli import LibraryCli
from ..library.location import find_library_in, is_library, known_libraries, new_library_path
from ..library.manager import DATABASE_FILE, PRODUCT
from .theme import WARNING, Tone, tone

if TYPE_CHECKING:  # for the editor only; avoids a circular import
    from .app import PersonalLibraryApp

MAX_SUGGESTIONS = 4
IN_USE_HINT = ("Se outro programa estiver usando esta biblioteca (um gerenciador ou leitor de "
               "e-books), feche-o antes de importar.")
# The "no library yet" warning panel (light mode, dark mode); the icon uses theme.WARNING.
WARNING_TITLE: Tone = (ft.Colors.ORANGE_900, ft.Colors.ORANGE_200)
WARNING_PANEL: Tone = (ft.Colors.AMBER_50,
                       ft.Colors.with_opacity(0.12, ft.Colors.AMBER))
WARNING_BORDER: Tone = (ft.Colors.AMBER_300, ft.Colors.AMBER_700)


class LibraryPicker:
    """Controls and actions to choose the library used by the whole app."""

    def __init__(self, app: "PersonalLibraryApp") -> None:
        self.app = app
        self.title = ft.Text(weight=ft.FontWeight.BOLD, selectable=True)
        self.icon = ft.Icon(ft.Icons.WARNING_AMBER)
        self.panel = ft.Container(
            padding=12, border_radius=8,
            content=ft.Column(spacing=4, controls=[
                ft.Row(controls=[self.icon, self.title],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text(IN_USE_HINT, size=11, color=ft.Colors.ON_SURFACE_VARIANT),
            ]))
        self.path_field = ft.TextField(
            label="Pasta da biblioteca (a que tem o metadata.db, ou a pasta acima dela)",
            value=app.settings.library, dense=True, expand=True, on_submit=self.on_use_typed)
        self.btn_use = ft.OutlinedButton("Usar esta pasta", icon=ft.Icons.CHECK,
                                         on_click=self.on_use_typed)
        self.suggestions = ft.Column(controls=[], spacing=0)
        self.btn_choose = ft.FilledTonalButton("Escolher biblioteca existente…",
                                               icon=ft.Icons.FOLDER_OPEN, on_click=self.on_choose)
        self.btn_create = ft.OutlinedButton("Criar biblioteca nova…",
                                            icon=ft.Icons.CREATE_NEW_FOLDER,
                                            on_click=self.on_create)
        app.register_actions(self.btn_use, self.btn_choose, self.btn_create)

    def controls(self) -> list[ft.Control]:
        """What goes in the Biblioteca section of Configurações."""
        return [
            self.panel,
            ft.Text(f"Os livros ficam numa biblioteca do {PRODUCT}: escolha uma que você já "
                    "usa ou crie uma nova. As abas Galeria, Importar e Exportar usam esta.",
                    size=12),
            ft.Row(controls=[self.btn_choose, self.btn_create], spacing=8),
            ft.Row(controls=[self.path_field, self.btn_use],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.suggestions,
        ]

    # ------------------------------------------------------------------ state

    @property
    def valid(self) -> bool:
        return is_library(self.app.settings.library)

    def refresh(self) -> None:
        """Shows the library in use (or the warning) and the known libraries."""
        library = self.app.settings.library
        self.path_field.value = library
        self.title.value = self._title(library, self.valid)
        self.restyle()
        self.suggestions.controls = self._suggestion_rows(library)

    def restyle(self) -> None:
        """A missing library is a warning (amber); a valid one is the normal style."""
        warning, page = not self.valid, self.app.page
        self.icon.icon = ft.Icons.WARNING_AMBER if warning else ft.Icons.COLLECTIONS_BOOKMARK
        if warning:
            self.icon.color = tone(WARNING, page)
            self.title.color = tone(WARNING_TITLE, page)
            self.panel.bgcolor = tone(WARNING_PANEL, page)
            self.panel.border = ft.Border.all(1, tone(WARNING_BORDER, page))
        else:
            self.icon.color = ft.Colors.PRIMARY
            self.title.color = ft.Colors.ON_PRIMARY_CONTAINER
            self.panel.bgcolor = ft.Colors.PRIMARY_CONTAINER
            self.panel.border = ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)

    @staticmethod
    def _title(library: str, valid: bool) -> str:
        if not library:
            return "Nenhuma biblioteca escolhida ainda."
        if not Path(library).exists():
            return f"A biblioteca escolhida não foi encontrada: {library}"
        if not valid:
            return f"{library} não é uma biblioteca (falta o {DATABASE_FILE})."
        return f"Biblioteca em uso: {library}"

    def _suggestion_rows(self, library: str) -> list[ft.Control]:
        current = os.path.normcase(os.path.abspath(library)) if library else ""
        found = [path for path in known_libraries()
                 if os.path.normcase(str(path.absolute())) != current][:MAX_SUGGESTIONS]
        rows: list[ft.Control] = []
        if found:
            rows.append(ft.Text(f"Encontradas no seu {PRODUCT}:", size=12,
                                weight=ft.FontWeight.BOLD))
        for path in found:
            rows.append(ft.Row(controls=[
                ft.Icon(ft.Icons.COLLECTIONS_BOOKMARK, size=16, color=ft.Colors.PRIMARY),
                ft.Text(str(path), size=12, expand=True, selectable=True),
                ft.TextButton("Usar esta", on_click=self._use_handler(path)),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=6))
        return rows

    # ------------------------------------------------------------------ actions

    def _use_handler(self, path: Path) -> Callable[[Any], Any]:
        async def handler(_event: Any) -> None:  # async def: Flet only awaits async functions
            await self.use(path)
        return handler

    async def use(self, path: Path) -> None:
        if await self.app.open_library(path):
            self.app.log(f"Biblioteca: {path}. Os livros importados vão para ela.")

    async def on_use_typed(self, _event: Any) -> None:
        """The folder typed (or pasted) in the field. Checked first: a wrong path keeps the
        library in use."""
        text = (self.path_field.value or "").strip().strip('"')
        if not text:
            self.app.log("Informe a pasta da biblioteca.", True)
            return
        found = find_library_in(Path(text).expanduser())
        if found is None:
            self.app.log(f"{text} não é uma biblioteca. Para começar uma nova, use "
                         "Criar biblioteca nova.", True)
            return
        await self.use(found)

    async def on_choose(self, _event: Any) -> None:
        folder = await self.app.pick_directory("Escolha a pasta da biblioteca")
        if not folder:
            return
        found = find_library_in(folder)
        if found is None:
            self.app.log(f"{folder} não é uma biblioteca. Para começar uma nova, use "
                         "Criar biblioteca nova.", True)
            return
        await self.use(found)

    async def on_create(self, _event: Any) -> None:
        """Asks where to create it, confirms and creates an empty library."""
        cli = self.app.cli()
        if cli is None:
            self.app.log(f"Para criar uma biblioteca é preciso ter o {PRODUCT} instalado.", True)
            return
        parent = await self.app.pick_directory("Escolha onde criar a biblioteca nova")
        if parent:
            self._confirm_create(new_library_path(Path(parent)), cli)

    def _confirm_create(self, target: Path, cli: LibraryCli) -> None:
        page = self.app.page

        async def create(_event: Any) -> None:
            page.pop_dialog()
            await self.create_at(target, cli)

        page.show_dialog(ft.AlertDialog(
            title=ft.Text("Criar biblioteca"),
            content=ft.Column(tight=True, spacing=8, width=520, controls=[
                ft.Text("A biblioteca nova (vazia) será criada em:"),
                ft.Text(str(target), weight=ft.FontWeight.BOLD, selectable=True),
                ft.Text("Se algum programa estiver usando uma biblioteca de e-books, feche-o "
                        f"antes de continuar. Depois, para abri-la no {PRODUCT}: botão "
                        "Biblioteca > Alternar/criar biblioteca > escolha esta pasta.",
                        size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ]),
            actions=[ft.TextButton("Cancelar", on_click=lambda _e: page.pop_dialog()),
                     ft.FilledButton("Criar biblioteca", icon=ft.Icons.CREATE_NEW_FOLDER,
                                     on_click=create)]))

    async def create_at(self, target: Path, cli: LibraryCli) -> None:
        self.app.set_busy(True)
        self.app.status_text.value = f"Criando a biblioteca em {target}…"
        self.app.page.update()
        try:
            ok, error = await asyncio.to_thread(cli.create_library, target)
        finally:
            self.app.set_busy(False)
        if not ok:
            self.app.log(f"Não foi possível criar a biblioteca: {error}", True)
            return
        await self.use(target)
        self.app.log(f"Biblioteca criada em {target}. Para vê-la no {PRODUCT}: botão "
                     "Biblioteca > Alternar/criar biblioteca.")
