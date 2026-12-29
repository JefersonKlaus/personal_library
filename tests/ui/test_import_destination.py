"""Importar, item 3: import into the current library or into another library/folder."""
import asyncio
import inspect
from pathlib import Path

import pytest

from helpers import log_lines, open_library
from src.core.models import BookEntry, Status
from src.importing import importer
from src.library.manager import DEFAULT_LIBRARY_NAME


@pytest.fixture
def imports(monkeypatch):
    """Replaces the import: records the library each call went to."""
    calls = []

    def fake_import(entries, library, options, cli, progress=None, cancel=None):
        calls.append(Path(library))
        done = [entry for entry in entries if entry.usable]
        for entry in done:
            entry.status = Status.DONE
        return importer.ImportReport(total=len(done), added=len(done))

    monkeypatch.setattr(importer, "import_books", fake_import)
    return calls


def ready_entries(tab):
    tab.entries = [BookEntry(Path("a.pdf"), title="A", author="X"),
                   BookEntry(Path("b.pdf"), title="B", author="Y")]
    tab.refresh_list()


def choose_other(app, folder):
    destination = app.import_tab.destination
    destination.group.value = "other"
    destination.folder_field.value = str(folder) if folder is not None else ""
    destination.on_changed(None)
    return destination


class CreatingCli:
    """The library tool, creating libraries (or failing to)."""

    def __init__(self, make_library, error=""):
        self.make_library, self.error, self.created = make_library, error, []

    def create_library(self, target):
        if self.error:
            return False, self.error
        self.make_library(target, books=[])
        self.created.append(target)
        return True, ""


def test_current_library_is_the_default(app, make_library, tmp_path, fake_cli):
    root = open_library(app, make_library, tmp_path)
    destination = app.import_tab.destination
    assert destination.use_current and not destination.other_box.visible
    assert destination.library_text.value == str(root)
    assert destination.library() == root


def test_other_folder_needs_a_path(app, make_library, tmp_path, fake_cli):
    open_library(app, make_library, tmp_path)
    tab = app.import_tab
    ready_entries(tab)
    assert not tab.btn_import.disabled
    destination = choose_other(app, None)
    assert destination.other_box.visible and tab.btn_import.disabled  # nowhere to go yet
    assert destination.folder_status.value == "Escolha a pasta ou cole o caminho."
    choose_other(app, tmp_path / "nova")
    assert not tab.btn_import.disabled


def test_import_into_another_existing_library(app, make_library, tmp_path, fake_cli, imports):
    current = open_library(app, make_library, tmp_path)
    other = make_library(tmp_path / "Outra")
    tab = app.import_tab
    ready_entries(tab)
    destination = choose_other(app, tmp_path / "Outra")
    assert destination.folder_status.value == f"É uma biblioteca: os livros vão para {other}."
    asyncio.run(tab.on_import(None))
    assert imports == [other] and app.page.dialogs == []  # nothing to create: no question
    assert app.library == current  # the current library does not change
    assert [e.status for e in tab.entries] == [Status.DONE, Status.DONE]
    assert f"Destino: {other}" in log_lines(app)[-1]


def test_import_into_a_folder_creates_the_library(app, make_library, tmp_path, fake_cli,
                                                 imports):
    current = open_library(app, make_library, tmp_path)
    cli = CreatingCli(make_library)
    fake_cli.set(cli)
    folder = tmp_path / "Backup"
    folder.mkdir()
    (folder / "notas.txt").write_text("x")  # not empty: the library goes in a subfolder
    tab = app.import_tab
    ready_entries(tab)
    destination = choose_other(app, folder)
    target = folder / DEFAULT_LIBRARY_NAME
    assert f"uma biblioteca nova é criada em {target}" in destination.folder_status.value
    asyncio.run(tab.on_import(None))
    dialog = app.page.dialogs[-1]  # asks first
    assert dialog.title.value == "Criar biblioteca e importar"
    assert str(target) in [control.value for control in dialog.content.controls]
    assert cli.created == [] and imports == []
    create = dialog.actions[-1]
    assert inspect.iscoroutinefunction(create.on_click)
    asyncio.run(create.on_click(None))
    assert cli.created == [target] and imports == [target]
    assert destination.folder_field.value == str(target)  # now it is a library
    assert app.library == current


def test_cancelling_the_creation_imports_nothing(app, make_library, tmp_path, fake_cli,
                                                imports):
    open_library(app, make_library, tmp_path)
    fake_cli.set(CreatingCli(make_library))
    tab = app.import_tab
    ready_entries(tab)
    choose_other(app, tmp_path / "vazia")
    asyncio.run(tab.on_import(None))
    app.page.dialogs[-1].actions[0].on_click(None)  # Cancelar
    assert app.page.dialogs == [] and imports == []


def test_creation_failure_is_reported(app, make_library, tmp_path, fake_cli, imports):
    open_library(app, make_library, tmp_path)
    cli = CreatingCli(make_library, error="pasta sem permissão")
    tab = app.import_tab
    ready_entries(tab)
    choose_other(app, tmp_path / "nova")
    asyncio.run(tab.create_and_import(tmp_path / "nova", cli))
    assert "Não foi possível criar a biblioteca: pasta sem permissão" in log_lines(app)[-1]
    assert imports == []


def test_import_to_other_works_without_a_current_library(app, make_library, tmp_path,
                                                        fake_cli, imports):
    other = make_library(tmp_path / "Outra")
    tab = app.import_tab
    ready_entries(tab)
    assert tab.btn_import.disabled  # current library: none open
    choose_other(app, other)
    assert not tab.btn_import.disabled
    asyncio.run(tab.on_import(None))
    assert imports == [other]


def test_import_into_the_current_library_reloads_the_gallery(app, make_library, tmp_path,
                                                            fake_cli, imports):
    """Typing the current library as the "other" one is the same as the first option."""
    root = open_library(app, make_library, tmp_path)
    tab = app.import_tab
    ready_entries(tab)
    choose_other(app, root)
    asyncio.run(tab.on_import(None))
    assert imports == [root] and "Veja na aba Galeria" in log_lines(app)[-1]


def test_undo_follows_the_destination(app, make_library, tmp_path, fake_cli, monkeypatch):
    open_library(app, make_library, tmp_path)
    other = make_library(tmp_path / "Outra")
    asked = []
    monkeypatch.setattr(importer, "latest_import", lambda library: asked.append(library))
    choose_other(app, other)
    asyncio.run(app.import_tab.on_undo_import(None))
    assert asked == [other]
    assert "Não há importação para desfazer" in log_lines(app)[-1]


def test_the_choice_is_remembered(app, tmp_path):
    choose_other(app, tmp_path / "Backup")
    app.import_tab.store(app.settings)
    assert app.settings.import_destination == "other"
    assert app.settings.import_folder == str(tmp_path / "Backup")


def test_same_folder(ui, tmp_path):
    same = ui.import_destination.same_folder
    assert same(tmp_path / "a", tmp_path / "b" / ".." / "a")
    assert not same(tmp_path / "a", tmp_path / "b") and not same(None, tmp_path)
