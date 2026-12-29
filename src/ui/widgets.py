"""Interface pieces reused by the tabs."""
from __future__ import annotations

from typing import Any

import flet as ft

from ..core.models import Status
from .theme import DONE, GOOD, WARNING, Tone, tone

# Order of the tabs in the window (the app always opens in the Galeria).
TAB_GALLERY, TAB_IMPORT, TAB_EXPORT, TAB_SETTINGS = range(4)

_MUTED: Tone = (ft.Colors.ON_SURFACE_VARIANT, ft.Colors.ON_SURFACE_VARIANT)
_ERROR: Tone = (ft.Colors.ERROR, ft.Colors.ERROR)
STATUS_COLORS: dict[Status, Tone] = {
    Status.READY: GOOD,
    Status.WARNING: WARNING,
    Status.DUPLICATE: _MUTED,
    Status.EXISTS: _MUTED,
    Status.ERROR: _ERROR,
    Status.DONE: DONE,
    Status.FAILED: _ERROR,
}


def status_color(status: Status, page: Any) -> str:
    """Colour of a status in the lists, for the mode (light/dark) of the page."""
    return tone(STATUS_COLORS[status], page)


def format_size(size: int) -> str:
    """12345678 -> '11,8 MB'."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            text = f"{value:.0f}" if unit == "B" else f"{value:.1f}".replace(".", ",")
            return f"{text} {unit}"
        value /= 1024
    return f"{size} B"


def section(title: str, *controls: ft.Control, expand: bool = False) -> ft.Container:
    """Block with a heading, used to group each step of the screen."""
    return ft.Container(
        content=ft.Column(controls=[ft.Text(title, weight=ft.FontWeight.BOLD), *controls],
                          spacing=8, expand=expand,
                          horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        padding=12, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH, border_radius=8, expand=expand)


def error_text(value: str = "") -> ft.Text:
    """The text of an error_banner."""
    return ft.Text(value, size=14, color=ft.Colors.ON_ERROR_CONTAINER, selectable=True,
                   expand=True)


def error_banner(text: ft.Text, visible: bool = False) -> ft.Container:
    """Red box for errors in dialogs: on top, in the error colours of the theme (readable
    in the light and in the dark mode)."""
    return ft.Container(
        visible=visible, bgcolor=ft.Colors.ERROR_CONTAINER, border_radius=8,
        padding=ft.Padding(left=12, right=12, top=10, bottom=10),
        content=ft.Row(controls=[ft.Icon(ft.Icons.ERROR_OUTLINE,
                                         color=ft.Colors.ON_ERROR_CONTAINER), text],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER))


def option_grid(*controls: ft.Control) -> ft.ResponsiveRow:
    """Options side by side (a Row with wrap stacks the boxes in Flet 1.0)."""
    return ft.ResponsiveRow(
        controls=[ft.Container(content=c, col={"xs": 12, "md": 6, "lg": 3}) for c in controls],
        spacing=4, run_spacing=0)


def pager_controls(on_prev, on_next) -> tuple[ft.OutlinedButton, ft.Text, ft.OutlinedButton]:
    return (ft.OutlinedButton("Anterior", on_click=on_prev, disabled=True), ft.Text(size=12),
            ft.OutlinedButton("Próxima", on_click=on_next, disabled=True))


def update_pager(prev: ft.Control, label: ft.Text, next_: ft.Control, index: int,
                 pages: int) -> None:
    """Shows 'Página x de y' and only displays the buttons when there is more than one page."""
    label.value = f"Página {index + 1} de {pages}"
    prev.disabled, next_.disabled = index == 0, index >= pages - 1
    for control in (prev, label, next_):
        control.visible = pages > 1


def page_count(total: int, size: int) -> int:
    return max(1, -(-total // size))
