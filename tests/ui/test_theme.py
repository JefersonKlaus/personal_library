"""Dark mode: the moon button of the header, the colours of each mode, the reader window."""
import asyncio
import sys
from pathlib import Path

from helpers import FakePage, make_pdf, open_library, press_open_book
from src.core.models import BookEntry, Status
from src.core.settings import Settings


def moon(app):
    return app.btn_theme


def status_text(row):
    """The status of a row of the Importar list (last control of its first line)."""
    return row.controls[0].controls[-1]


def test_starts_light_with_the_moon(app):
    assert app.page.theme_mode == "LIGHT" and not app.settings.dark_mode
    assert moon(app).icon == "DARK_MODE" and moon(app).tooltip == "Modo escuro"
    assert moon(app) in app.content.controls[0].controls  # in the header


def test_the_moon_turns_on_the_dark_mode_and_back(app):
    saved = []
    app.save = lambda: saved.append(app.settings.dark_mode)
    moon(app).on_click(None)
    assert app.page.theme_mode == "DARK" and app.settings.dark_mode
    assert moon(app).icon == "LIGHT_MODE" and moon(app).tooltip == "Modo claro"  # a sun
    moon(app).on_click(None)
    assert app.page.theme_mode == "LIGHT" and moon(app).icon == "DARK_MODE"
    assert saved == [True, False]  # remembered for next time


def test_opens_in_the_mode_it_was_left(ui, monkeypatch):
    monkeypatch.setattr(ui.app, "load_settings", lambda: Settings(dark_mode=True))
    app = ui.app.PersonalLibraryApp(FakePage())
    app.build()
    assert app.page.theme_mode == "DARK" and moon(app).icon == "LIGHT_MODE"
    assert app.import_tab.cli_text.color == "ORANGE_300"  # painted for the dark mode


def test_both_modes_have_the_indigo_theme(ui):
    page = FakePage()
    ui.theme.setup(page, dark=True)
    assert page.theme is not None and page.dark_theme is not None
    assert page.dark_theme.color_scheme_seed == page.theme.color_scheme_seed == "INDIGO"
    assert ui.theme.is_dark(page)


def test_colours_with_a_meaning_are_painted_again(app, make_library, tmp_path, fake_cli):
    """ok / warning / done have a shade per mode: the toggle paints them again."""
    open_library(app, make_library, tmp_path)
    fake_cli.set(None)  # "not found" warning of the Importar tab
    tab = app.import_tab
    tab.entries = [BookEntry(Path("a.pdf"), title="A", author="X", status=Status.READY),
                   BookEntry(Path("b.pdf"), title="B", author="Y", status=Status.WARNING)]
    tab.refresh()
    light = ([status_text(row).color for row in tab.list_view.controls],
             app.gallery.library_status.color, tab.cli_text.color)
    assert light == (["GREEN_800", "ORANGE_800"], "GREEN_800", "ORANGE_800")
    moon(app).on_click(None)
    dark = ([status_text(row).color for row in tab.list_view.controls],
            app.gallery.library_status.color, tab.cli_text.color)
    assert dark == (["GREEN_300", "ORANGE_300"], "GREEN_300", "ORANGE_300")
    assert [e.title for e in tab.entries] == ["A", "B"]  # the review list is kept


def test_library_warning_panel_follows_the_mode(app):
    picker = app.library_picker
    assert not picker.valid and picker.panel.bgcolor == "AMBER_50"  # no library yet
    moon(app).on_click(None)
    assert picker.panel.bgcolor != "AMBER_50" and picker.title.color == "ORANGE_200"


def test_the_reader_window_follows_the_app(app, ui, make_library, tmp_path):
    root = open_library(app, make_library, tmp_path)
    book = next(book for book in app.books if book.title == "Dom Casmurro")
    make_pdf(book.main_file(root), pages=3)
    moon(app).on_click(None)
    press_open_book(app, book)
    [(_path, _title, _height, dark)] = ui.opened_windows
    assert dark is True


def test_reader_window_command_and_program_in_dark_mode(ui, tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(ui.reader_launcher.subprocess, "Popen",
                        lambda command, **options: started.append(command))
    monkeypatch.setattr(ui.reader_launcher, "ERRORS_FILE", tmp_path / "errors.log")
    pdf = make_pdf(tmp_path / "livro.pdf", pages=2)
    ui.reader_launcher.open_window(pdf, "Livro", 900, True)
    [command] = started
    assert command[:3] == [sys.executable, "-m", "src.ui.reader_window"]
    assert "--dark" in command and command[-1] == str(pdf)

    ran = []
    monkeypatch.setattr(ui.reader_window, "setup_logging", lambda *a: None)
    monkeypatch.setattr(ui.reader_window.ft, "run", lambda main, **kw: ran.append(main),
                        raising=False)
    ui.reader_window.run(command[3:])
    page = FakePage()
    page.window = type("Window", (), {})()
    asyncio.run(ran[0](page))
    assert page.theme_mode == "DARK"
