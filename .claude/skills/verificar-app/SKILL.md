---
name: verificar-app
description: Check Personal Library end to end, beyond the unit tests - the real calibredb in a temporary library, the app opened with an isolated profile, and the hand test of each screen. Use after finishing a feature or fix, before a commit of behaviour changes, or when asked to test, open or verify the app ("testa o app", "verifica se funciona").
---

# Verificar o app

Never point the app at the user's real library or at the real `~/.personal_library`: every
step below uses temporary ones. Run steps 1 and 2 in parallel. `python` is the one of `.venv`.

First, `python -m pip install -r requirements-dev.txt`: with a package missing (`flet-web`),
`flet run` installs it by itself, and with the isolated profile of step 3 leaves a `pip/` cache
in the repository.

## 1. Tests and lint

`python -m ruff check .` and `python -m pytest -rs`. To go faster, run `tests/ui` and the rest
(`--ignore=tests/ui`) at the same time. Report the skipped tests and why.

## 2. The real calibredb

`python .claude/skills/verificar-app/smoke_calibre.py`

Creates a library, imports, edits one and several books, renames a series, converts to EPUB,
exports and undoes, all in a temporary folder. If Calibre is not installed, say this step was
not done.

## 3. Open the app with an isolated profile

`Path.home()` decides where the settings are, so change it only for this process. In Bash,
in the background, with `<temp>` as a new folder outside the repository:

- Windows: `USERPROFILE='<temp>' PYTHONUTF8=1 .venv/Scripts/flet.exe run --web --port 8765`
- Linux/macOS: `HOME='<temp>' .venv/bin/flet run --web --port 8765`

Then `http://127.0.0.1:8765/` must answer 200 and the log must have no traceback. This only
proves that the app starts: the interface is drawn on a canvas, so `curl` sees nothing of it.
Stop the process you started when done.

## 4. The screens

With a browser tool, go through the items that the change touches; without one, give the list
to the user and say it was not checked. The desktop window (`flet run`) is always the user's
to check: reader windows only exist there.

- First run: only Configurações shows; creating a library enables **Começar**.
- Importar: add PDFs, review the list, import into the current library and into another one.
- Galeria: search, series, click / Ctrl+click / Shift+click.
- Editar metadados: one book, then several at once.
- Converter para EPUB: one and several; open both formats.
- Exportar: **Simular**, export, **Desfazer última**.
- Dark mode: every screen the change touched, and it is remembered after reopening.
- Usar Groq AI: only if the user agrees to use their key and quota.

## Report

What passed, what failed (with the output) and what was **not** checked. Do not say the app
works when only steps 1 to 3 were done.
