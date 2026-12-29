"""Configurações: the first-run screen, the Groq key and the library tool."""
import asyncio
import inspect

from helpers import FakePage, log_lines, open_library
from src.core.settings import DEFAULT_MODEL, Settings

GALLERY, SETTINGS = 0, 3  # positions of the tabs


def start_app(ui, monkeypatch, settings):
    monkeypatch.setattr(ui.app, "load_settings", lambda: settings)
    app = ui.app.PersonalLibraryApp(FakePage())
    app.build()
    return app


# ---------------------------------------------------------------- first run

def test_first_run_shows_only_the_settings(app):
    """Nothing configured: Configurações alone (no tab bar), with the welcome note."""
    settings_tab = app.settings_tab
    assert app.setup_mode and not app.tab_bar.visible
    assert app.tabs.selected_index == SETTINGS
    assert settings_tab.welcome.visible and settings_tab.btn_start.visible
    assert settings_tab.btn_start.disabled and settings_tab.start_hint.visible  # no library


def test_choosing_the_library_lets_the_user_start(app, make_library, tmp_path):
    saved = []
    app.save = lambda: saved.append(app.settings.setup_done)
    settings_tab = app.settings_tab
    open_library(app, make_library, tmp_path)
    assert not settings_tab.btn_start.disabled and not settings_tab.start_hint.visible
    assert app.setup_mode and not app.tab_bar.visible  # still here: the key is optional
    assert inspect.iscoroutinefunction(settings_tab.btn_start.on_click)
    asyncio.run(settings_tab.btn_start.on_click(None))  # Começar
    assert not app.setup_mode and app.tab_bar.visible
    assert app.tabs.selected_index == GALLERY
    assert app.settings.setup_done and saved[-1] is True  # not asked again
    assert not settings_tab.welcome.visible and not settings_tab.btn_start.visible
    assert "Tudo pronto" in log_lines(app)[-1]


def test_start_does_nothing_without_a_library(app):
    asyncio.run(app.settings_tab.on_start(None))
    assert app.setup_mode and not app.settings.setup_done


def test_after_the_first_run_the_app_opens_in_the_gallery(ui, monkeypatch, make_library,
                                                          tmp_path):
    root = make_library(tmp_path / "lib")
    app = start_app(ui, monkeypatch, Settings(library=str(root), setup_done=True))
    assert not app.setup_mode and app.tab_bar.visible
    assert app.tabs.selected_index == GALLERY
    assert not app.settings_tab.welcome.visible and not app.settings_tab.btn_start.visible


def test_a_library_from_an_older_version_skips_the_first_run(ui, monkeypatch, make_library,
                                                             tmp_path):
    root = make_library(tmp_path / "lib")
    app = start_app(ui, monkeypatch, Settings(library=str(root)))  # no setup_done yet
    assert not app.setup_mode and app.tabs.selected_index == GALLERY
    assert app.settings.setup_done


def test_a_library_that_disappeared_later_opens_the_gallery_too(ui, monkeypatch, tmp_path):
    """Set up before, library moved since: the Galeria explains it (no first-run screen)."""
    app = start_app(ui, monkeypatch, Settings(library=str(tmp_path / "sumiu"),
                                              setup_done=True))
    assert not app.setup_mode and app.tabs.selected_index == GALLERY
    assert not asyncio.run(app.open_library(app.settings.library))
    assert app.gallery.btn_settings.visible


# ---------------------------------------------------------------- Groq AI

def test_groq_key_and_model_are_saved(app, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    settings_tab = app.settings_tab
    assert "Sem chave" in settings_tab.ai_status.value
    settings_tab.ai_key_field.value = " gsk_abc "
    settings_tab.ai_model_field.value = ""
    settings_tab.on_ai_change(None)
    assert app.settings.groq_api_key == "gsk_abc"
    assert app.settings.groq_model == DEFAULT_MODEL  # empty = default model
    assert settings_tab.ai_status.value.startswith("Chave configurada")
    assert app.import_tab.cb_ai.visible


def test_groq_key_from_the_environment(app, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_env")
    app.settings_tab.refresh()
    assert "GROQ_API_KEY" in app.settings_tab.ai_status.value


# ---------------------------------------------------------------- the library tool

def test_library_tool_path(app, fake_cli, tmp_path):
    fake_cli.set(None)
    app.settings_tab.refresh()
    assert "não encontrado" in app.settings_tab.cli_status.value
    fake_cli.set(type("Cli", (), {"executable": tmp_path / "calibredb"})())
    app.settings_tab.cli_field.value = f" {tmp_path} "
    app.settings_tab.on_cli_change(None)
    assert app.settings.cli_path == str(tmp_path)
    assert app.settings_tab.cli_status.value.endswith(str(tmp_path / "calibredb"))
    assert not app.import_tab.cli_text.visible  # the Importar tab follows


def test_settings_buttons_of_the_other_tabs(app):
    for button in (app.export_tab.empty.controls[1], app.gallery.btn_settings):
        app.tabs.selected_index = GALLERY
        asyncio.run(button.on_click(None))
        assert app.tabs.selected_index == SETTINGS
