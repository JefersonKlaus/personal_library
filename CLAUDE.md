# Personal Library

Desktop app (Python + Flet) that manages a PDF library in Calibre. [README.md](README.md) has
the behaviour of each screen and the map of `src/`; update it when either changes.

## Commands

Use the Python of the virtual environment: `.venv/Scripts/python.exe` on Windows,
`.venv/bin/python` on Linux/macOS (`python` below).

- Tests: `python -m pytest` (about 30 s; the interface is most of it). While working, run only
  the folder that mirrors the code: `src/library/` -> `python -m pytest tests/library`.
- Lint: `python -m ruff check .` (a hook runs it on every Python file you edit).
- App: `flet run`. To check it by hand use the `verificar-app` skill.
- AI answers: `python -m evals.ai_metadata --no-ai` is free; without `--no-ai` it calls Groq
  with the user's key and quota, so ask first.

## Language

- Text the user sees (labels, messages, errors, the **Registro**) is in **Portuguese**.
- Code, comments, docstrings, `logger` messages, file names, README and commit
  messages are in **English**.

## Scope

- Do only what was asked. A request about the logic does not include new screens, dialogs or
  messages; suggest them instead of adding them.
- When asked to move or change one element, leave its neighbours where they are.

## Rules the code does not enforce

- Layers, each using only the ones below: `ui` > `importing`, `exporting`, `converting` >
  `library` > `parsing`, `pdf` > `core`. Flet is imported only in `ui/`. Known exception:
  `core/settings.py` takes the Groq model names from `importing/groq_client.py`.
- The library is changed only through `calibredb` (`library/cli.py`); `metadata.db` is opened
  read-only. Names of the external program live in `library/manager.py`.
- Source PDFs are never changed or deleted.
- PDFium is not thread-safe: every call goes through `PDFIUM_LOCK` (`pdf/pdfium_lock.py`).
- Slow work runs in `app.run_job`, never in an event handler: it would freeze the window.
- Only the clues in `ai_metadata.book_clues` may leave the computer, and only with "Usar Groq
  AI" ticked.
- `ANSWER_SCHEMA`, `SYSTEM_PROMPT` and `AiBook` must list the same fields. After changing the
  prompt or the model, measure with `evals/`.

## Tests

- Most interface tests use a fake Flet (`tests/helpers.py`), which accepts any argument. New
  controls also need `tests/ui/test_real_flet.py`, which builds them with the real one.
- On Windows the tests of the `calibredb` calls are skipped (they need a POSIX script): after
  changing `library/cli.py`, say so and rely on the Linux job of the CI.
- Never use the real `~/.personal_library` (it holds the Groq key) or a real library in tests.
