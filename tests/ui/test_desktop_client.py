"""The program of the desktop window: prepared before the app starts, failures explained."""
import os
import ssl
import sys
import types
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from src.ui import desktop_client

FILE = "flet-linux-ubuntu24.04-light-amd64.tar.gz"


@pytest.fixture
def flet_desktop(monkeypatch):
    """A fake flet_desktop: `errors` are raised by the next downloads, in order."""
    module = types.ModuleType("flet_desktop")
    module.calls = []
    module.errors = []

    def ensure_client_cached():
        module.calls.append((os.getcwd(), os.environ.get("FLET_CLIENT_URL"),
                             os.environ.get("SSL_CERT_FILE")))
        if module.errors:
            raise module.errors.pop(0)
        return Path("/cache")

    module.ensure_client_cached = ensure_client_cached
    module.get_artifact_filename = lambda: FILE
    version = types.ModuleType("flet_desktop.version")
    version.version = "1.0.5"
    module.version = version
    monkeypatch.setitem(sys.modules, "flet_desktop", module)
    monkeypatch.setitem(sys.modules, "flet_desktop.version", version)
    for name in ("FLET_CLIENT_URL", "SSL_CERT_FILE", "FLET_FORCE_WEB_SERVER", "FLET_VIEW_PATH",
                 "FLET_DISPLAY_URL_PREFIX"):
        monkeypatch.delenv(name, raising=False)
    return module


def test_ready_runs_from_the_project_folder(flet_desktop, tmp_path):
    before = os.getcwd()
    assert desktop_client.prepare(tmp_path) is None
    assert flet_desktop.calls[0][0] == str(tmp_path)  # reads the project's pyproject
    assert os.getcwd() == before


def test_not_needed_in_the_browser_or_with_a_given_window(flet_desktop, monkeypatch):
    monkeypatch.setenv("FLET_FORCE_WEB_SERVER", "true")  # flet run --web
    assert desktop_client.prepare() is None and flet_desktop.calls == []
    monkeypatch.delenv("FLET_FORCE_WEB_SERVER")
    monkeypatch.setenv("FLET_VIEW_PATH", "/opt/flet")
    assert desktop_client.prepare() is None and flet_desktop.calls == []


def test_a_copy_downloaded_by_hand_is_used(flet_desktop, tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    (downloads / FILE).write_bytes(b"tar")
    assert desktop_client.prepare(tmp_path, [tmp_path, downloads]) is None
    assert flet_desktop.calls[0][1] == (downloads / FILE).resolve().as_uri()


def test_certificate_error_is_tried_again_with_certifi(flet_desktop):
    import certifi

    flet_desktop.errors = [URLError(ssl.SSLCertVerificationError(
        "certificate verify failed: unable to get local issuer certificate"))]
    assert desktop_client.prepare() is None
    assert [call[2] for call in flet_desktop.calls] == [None, certifi.where()]


def test_no_access_to_github_is_explained(flet_desktop, tmp_path):
    flet_desktop.errors = [URLError(OSError(-2, "Name or service not known"))]
    message = desktop_client.prepare(tmp_path, [tmp_path, tmp_path / "Downloads"])
    assert "Não foi possível preparar a janela do app." in message
    assert f"https://github.com/flet-dev/flet/releases/download/v1.0.5/{FILE}" in message
    assert "sem acesso ao github.com" in message and "HTTPS_PROXY" in message
    assert FILE in message and str(tmp_path / "Downloads") in message
    assert "flet run --web" in message
    assert "Traceback" not in message and "Ctrl+C" not in message


def test_under_flet_run_it_says_how_to_leave(flet_desktop, monkeypatch):
    monkeypatch.setenv("FLET_DISPLAY_URL_PREFIX", "PAGE_URL_1")
    flet_desktop.errors = [URLError(OSError(-2, "Name or service not known"))]
    assert desktop_client.prepare().endswith("Pressione Ctrl+C para sair do flet run.")


@pytest.mark.parametrize("error, expected", [
    (HTTPError("u", 404, "Not Found", {}, None), "FLET_LINUX_DISTRO"),
    (HTTPError("u", 503, "Unavailable", {}, None), "erro 503"),
    (URLError(ssl.SSLCertVerificationError("CERTIFICATE_VERIFY_FAILED")), "SSL_CERT_FILE"),
    (EOFError("Compressed file ended"), "incompleto ou corrompido"),
    (PermissionError(13, "Permission denied"), "não foi possível gravar"),
])
def test_causes(flet_desktop, error, expected, monkeypatch):
    monkeypatch.setattr(desktop_client, "_certifi_bundle", lambda: None)
    flet_desktop.errors = [error]
    assert expected in desktop_client.prepare()


def test_without_flet_desktop_flet_handles_it(monkeypatch):
    monkeypatch.setitem(sys.modules, "flet_desktop", None)  # import fails
    monkeypatch.delenv("FLET_FORCE_WEB_SERVER", raising=False)
    monkeypatch.delenv("FLET_VIEW_PATH", raising=False)
    assert desktop_client.prepare() is None


def test_main_stops_with_the_explanation(monkeypatch, capsys):
    import main

    started = []
    monkeypatch.setattr(desktop_client, "prepare", lambda *args: "explicação")
    monkeypatch.setattr("flet.run", lambda *a, **k: started.append(a))
    monkeypatch.setattr("src.core.logging_setup.setup_logging", lambda *a: None)
    assert main.run() == 1 and started == []
    assert "explicação" in capsys.readouterr().err
