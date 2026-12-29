"""The program of the desktop window (Flet's "client"), prepared before the app starts.

Flet 1.0 does not bring that program in the pip package: the first run downloads it from
GitHub (on Linux `flet-linux-<distro>-light-<arch>.tar.gz`) into ~/.flet/client, once.
When the download fails (no internet, a proxy, a firewall, DNS, certificates) Flet stops
with a long urllib traceback, and under `flet run` it comes from the Flet command itself,
where the app cannot catch it.

So main.py calls `prepare()` before starting the app: the same download, done by Flet's
own function, but
* a copy of the file downloaded by hand (project folder or ~/Downloads) is used instead,
  for machines that cannot reach GitHub;
* a certificate error is tried again with the certificates of the `certifi` package (the
  ones pip uses);
* when it still fails, a short explanation with the ways out replaces the traceback.
Once the program is there, `flet run` finds it ready: it opens the window only after the
app has started.
"""
from __future__ import annotations

import os
import ssl
import tarfile
import warnings
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Mapping
from urllib.error import HTTPError, URLError

RELEASES_URL = "https://github.com/flet-dev/flet/releases/download/v{version}/{file}"


def needed(env: Mapping[str, str] = os.environ) -> bool:
    """Will a desktop window be opened? Not in the browser (`flet run --web`) nor with a
    window program given by FLET_VIEW_PATH."""
    return not (env.get("FLET_FORCE_WEB_SERVER") or env.get("FLET_VIEW_PATH"))


@contextmanager
def _working_dir(folder: Path | None) -> Iterator[None]:
    """Flet reads the project's pyproject.toml from the current folder; `flet run` runs
    the app from another one, so Flet's functions are called from the project folder."""
    previous = os.getcwd()
    if folder is not None:
        os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(previous)


def _local_copy(file_name: str, folders: list[Path]) -> Path | None:
    return next((folder / file_name for folder in folders
                 if (folder / file_name).is_file()), None)


def _is_certificate_error(exc: BaseException) -> bool:
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, ssl.SSLCertVerificationError) or \
        "CERTIFICATE_VERIFY_FAILED" in str(exc)


def _download(flet_desktop) -> None:
    """Flet's own download + unpacking (its tarfile call warns about Python 3.14)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        flet_desktop.ensure_client_cached()


def _certifi_bundle() -> str | None:
    try:
        import certifi
    except ImportError:
        return None
    return certifi.where()


def prepare(project_dir: Path | None = None,
            search_dirs: list[Path] | None = None) -> str | None:
    """Makes sure the window program is there. None when it is ready (or not needed);
    otherwise the explanation to show in the terminal."""
    if not needed():
        return None
    try:
        import flet_desktop
        from flet_desktop.version import version
    except ImportError:
        return None  # Flet itself says how to install it
    with _working_dir(project_dir):
        try:
            file_name = flet_desktop.get_artifact_filename()
        except Exception:
            return None  # a Flet this code does not know: let it do its own thing
        url = os.environ.get("FLET_CLIENT_URL") or RELEASES_URL.format(version=version,
                                                                       file=file_name)
        local = _local_copy(file_name, search_dirs or [])
        if local is not None and "FLET_CLIENT_URL" not in os.environ:
            os.environ["FLET_CLIENT_URL"] = local.resolve().as_uri()
        try:
            _download(flet_desktop)
            return None
        except Exception as exc:
            error: BaseException = exc
        bundle = _certifi_bundle()
        if _is_certificate_error(error) and bundle and not os.environ.get("SSL_CERT_FILE"):
            os.environ["SSL_CERT_FILE"] = bundle
            try:
                _download(flet_desktop)
                return None
            except Exception as exc:
                error = exc
    return explain(error, file_name, url, search_dirs or [], under_flet_run=bool(
        os.environ.get("FLET_DISPLAY_URL_PREFIX")))


def _cause(error: BaseException) -> str:
    if isinstance(error, HTTPError):
        if error.code == 404:
            return ("o arquivo não existe nesse endereço (versão do Flet ou sistema sem "
                    "janela pronta). No Linux, dá para escolher outra distribuição com "
                    "FLET_LINUX_DISTRO=ubuntu22.04 (ou ubuntu24.04, debian12...).")
        return f"o servidor respondeu com o erro {error.code}."
    if _is_certificate_error(error):
        return ("o certificado do site não foi aceito (um proxy ou antivírus que inspeciona "
                "HTTPS?). Aponte SSL_CERT_FILE para o certificado da sua rede e rode de novo.")
    if isinstance(error, URLError):
        return ("sem acesso ao github.com daqui (internet, DNS, proxy ou firewall). Com "
                "proxy: export HTTPS_PROXY=http://servidor:porta e rode de novo.")
    if isinstance(error, (tarfile.TarError, zipfile.BadZipFile, EOFError)):
        return "o arquivo baixado está incompleto ou corrompido: baixe-o de novo."
    if isinstance(error, OSError):
        return f"não foi possível gravar o programa da janela em ~/.flet ({error})."
    return f"{type(error).__name__}: {error}"


def explain(error: BaseException, file_name: str, url: str, search_dirs: list[Path],
            under_flet_run: bool = False) -> str:
    """The message for the terminal: what happened and the ways out."""
    where = " ou ".join(str(folder) for folder in search_dirs) or "a pasta do projeto"
    lines = [
        "",
        "Não foi possível preparar a janela do app.",
        "Na primeira vez, o Flet baixa o programa da janela (uma vez só):",
        f"  {url}",
        f"Erro: {error}",
        f"Causa provável: {_cause(error)}",
        "",
        "Como resolver (qualquer uma das opções):",
        "  1. Com acesso à internet (e ao github.com), rode de novo.",
        "  2. Sem acesso ao GitHub daqui: baixe o arquivo acima em outro lugar (navegador,",
        f"     outro computador), coloque {file_name}",
        f"     em {where} e rode de novo (só na primeira vez).",
        "  3. Usar o app no navegador, sem a janela: flet run --web",
    ]
    if under_flet_run:
        lines += ["", "Pressione Ctrl+C para sair do flet run."]
    return "\n".join(lines)
