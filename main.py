"""Personal Library. Opens the app:  flet run   (or  python main.py)"""
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent


def run() -> int:
    try:
        import flet as ft
    except ImportError:
        print("Flet não está instalado. Rode:  pip install -r requirements.txt")
        return 1

    from src.core.logging_setup import setup_logging
    from src.ui import desktop_client
    from src.ui.app import main

    setup_logging()
    # The first run downloads the program of the window (Flet does it); a failure is
    # explained here instead of a traceback. Under `flet run` this happens before the
    # window is opened, so it finds the program ready.
    problem = desktop_client.prepare(PROJECT_DIR, [PROJECT_DIR, Path.home() / "Downloads"])
    if problem:
        print(problem, file=sys.stderr, flush=True)
        return 1
    # no_cdn: in web mode (`flet run --web`) the Flet files are served by the app
    # itself, with nothing fetched from the internet; on desktop it changes nothing.
    ft.run(main, no_cdn=True)
    return 0


if __name__ == "__main__":
    sys.exit(run())
