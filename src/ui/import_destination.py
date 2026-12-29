"""Item 3 of the Importar tab: where the books go.

* "Biblioteca atual": the library chosen in Configurações (the one the Galeria shows);
* "Outra biblioteca ou pasta": any other library, or a folder that is not one yet (a new
  library is created there when importing, after a confirmation).

Only the choice lives here; the import itself stays with the Importar tab.
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

import flet as ft

from ..core.settings import Settings
from ..library.location import find_library_in, new_library_path
from .theme import GOOD, WARNING, tone

if TYPE_CHECKING:  # for the editor only; avoids a circular import
    from .app import PersonalLibraryApp

CURRENT, OTHER = "current", "other"


def same_folder(a: Path | None, b: Path | None) -> bool:
    if a is None or b is None:
        return False
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


class ImportDestination:
    """The two options of item 3 and the folder of the second one."""

    def __init__(self, app: "PersonalLibraryApp", on_change: Callable[[], None]) -> None:
        self.app = app
        self._on_change = on_change  # the Importar tab: enables/disables its buttons
        settings = app.settings
        self.library_text = ft.Text(size=12, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS,
                                    expand=True)
        self.folder_field = ft.TextField(
            label="Pasta de destino (outra biblioteca, ou a pasta onde criar uma)",
            value=settings.import_folder, dense=True, expand=True, on_change=self.on_changed)
        self.btn_pick = ft.OutlinedButton("Escolher…", icon=ft.Icons.FOLDER_OPEN,
                                          on_click=self.on_pick)
        self.folder_status = ft.Text(size=12, selectable=True)
        self.other_box = ft.Container(
            padding=ft.Padding(left=36, right=0, top=0, bottom=4),  # under its radio button
            content=ft.Column(spacing=4, controls=[
                ft.Row(controls=[self.folder_field, self.btn_pick],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self.folder_status,
            ]))
        choice = settings.import_destination if settings.import_destination in (CURRENT, OTHER) \
            else CURRENT
        self.group = ft.RadioGroup(value=choice, on_change=self.on_changed, content=ft.Column(
            spacing=0, controls=[
                ft.Row(controls=[
                    ft.Radio(value=CURRENT, label="Biblioteca atual:"),
                    self.library_text,
                    ft.TextButton("Configurações", icon=ft.Icons.SETTINGS,
                                  on_click=app.open_settings),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=6),
                ft.Radio(value=OTHER,
                         label="Outra biblioteca ou pasta (a biblioteca é criada se ainda não "
                               "existir)"),
                self.other_box,
            ]))
        app.register_actions(self.btn_pick)

    # ------------------------------------------------------------------ state

    @property
    def use_current(self) -> bool:
        return self.group.value != OTHER

    def folder(self) -> Path | None:
        """The folder typed/picked for "Outra biblioteca ou pasta" (None if empty)."""
        text = (self.folder_field.value or "").strip().strip('"')
        return Path(text).expanduser() if text else None

    def library(self) -> Path | None:
        """The library the books go to, if it already exists (None: no library chosen, or
        the folder is not a library yet)."""
        if self.use_current:
            return self.app.library
        folder = self.folder()
        return find_library_in(folder) if folder is not None else None

    def ready(self) -> bool:
        """Is there somewhere to import to (or a folder where a library can be created)?"""
        return self.app.library is not None if self.use_current else self.folder() is not None

    def store(self, settings: Settings) -> None:
        settings.import_destination = OTHER if not self.use_current else CURRENT
        settings.import_folder = (self.folder_field.value or "").strip()

    def refresh(self) -> None:
        page, library = self.app.page, self.app.library
        if library is not None:
            self.library_text.value, self.library_text.color = str(library), None
        else:
            self.library_text.value = "nenhuma aberta (escolha uma em Configurações)"
            self.library_text.color = tone(WARNING, page)
        self.other_box.visible = not self.use_current
        self.folder_status.value, self.folder_status.color = self._folder_status()

    def _folder_status(self) -> tuple[str, Any]:
        folder = self.folder()
        if folder is None:
            return "Escolha a pasta ou cole o caminho.", ft.Colors.ON_SURFACE_VARIANT
        found = find_library_in(folder)
        if found is not None:
            return f"É uma biblioteca: os livros vão para {found}.", tone(GOOD, self.app.page)
        return (f"Ainda não é uma biblioteca: ao importar, uma biblioteca nova é criada em "
                f"{new_library_path(folder)}.", ft.Colors.ON_SURFACE_VARIANT)

    # ------------------------------------------------------------------ events

    def on_changed(self, _event: Any) -> None:
        self.refresh()
        self._on_change()

    async def on_pick(self, _event: Any) -> None:
        folder = await self.app.pick_directory("Escolha a pasta de destino")
        if folder:
            self.folder_field.value = folder
            self.on_changed(None)
