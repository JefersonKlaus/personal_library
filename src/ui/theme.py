"""Light and dark mode: the themes of the window and the colours that carry a meaning.

Most of the interface uses the colour roles of the theme (ft.Colors.PRIMARY,
ON_SURFACE_VARIANT, SURFACE_CONTAINER_HIGH, ERROR...): Flet swaps them on its own when the
mode changes. Material has no role for "ok", "warning" or "done", so those colours have
one shade per mode (light, dark): the dark green that reads well on the light background
is hard to read on the dark one. `tone()` picks the shade of the mode in use; whoever
paints with it paints again when the mode changes (PersonalLibraryApp.on_toggle_theme).
"""
from __future__ import annotations

from typing import Any

import flet as ft

SEED = ft.Colors.INDIGO  # the whole palette (both modes) comes from this colour

Tone = tuple[str, str]  # (light mode, dark mode)
GOOD: Tone = (ft.Colors.GREEN_800, ft.Colors.GREEN_300)
WARNING: Tone = (ft.Colors.ORANGE_800, ft.Colors.ORANGE_300)
DONE: Tone = (ft.Colors.BLUE_700, ft.Colors.BLUE_300)


def setup(page: Any, dark: bool = False) -> None:
    """Gives the page a theme for each mode and turns on the one asked for."""
    page.theme = ft.Theme(color_scheme_seed=SEED)
    page.dark_theme = ft.Theme(color_scheme_seed=SEED)
    set_dark(page, dark)


def set_dark(page: Any, dark: bool) -> None:
    page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT


def is_dark(page: Any) -> bool:
    return getattr(page, "theme_mode", None) == ft.ThemeMode.DARK


def tone(colors: Tone, page: Any) -> str:
    """The shade of `colors` for the mode the page is in."""
    return colors[1] if is_dark(page) else colors[0]
