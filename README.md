# Personal Library

Desktop app (Python + Flet) to look after your PDF library in Calibre:

1. **Import**: choose PDFs; title and author are read and adjusted automatically (metadata
   from inside the PDF, the file name, junk such as "Microsoft Word - doc1" or "admin" is
   discarded, identical files are detected). You check the data and import it into your
   Calibre library.
2. **Gallery**: the Calibre library as a grid of covers, with search and details.
3. **Export**: copies books of the library to another folder, in the Calibre layout.
4. **Settings**: the library, the Groq AI key and where Calibre is. The first time, the app
   opens here to be set up; after that it always opens in the gallery.

> The app window is in Portuguese. This README names the buttons exactly as they appear on
> screen (**Importar**, **Analisar**, **Exportar**...), with the explanation in English.

## Install and open

In the project folder:

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows   (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
flet run
```

`flet run` opens the app in the desktop window (it runs the `main.py` of this folder). Other
ways:

| Command            | What it does                                                        |
|--------------------|---------------------------------------------------------------------|
| `flet run`         | opens the app                                                       |
| `flet run -r`      | opens it and restarts on its own when any code file changes          |
| `flet run --web`   | opens it in the browser                                             |
| `python main.py`   | also opens the app, without the `flet` command                      |

`requirements.txt` installs Flet with `cli` (the `flet` command), `desktop` (the window) and
`web` (the app in the browser, served locally); without them Flet would try to install them
on the first run. The project configuration
(name, version, dependencies and `[tool.flet]`) is in `pyproject.toml`, and `flet run`
creates a local `.flet/` working folder, which git already ignores.

You need [Calibre](https://calibre-ebook.com) installed (the app uses its `calibredb` to
import). Settings, log and gallery thumbnails live in `~/.personal_library`.

### First run: the window program (Linux above all)

The pip package of Flet does not bring the program of the desktop window: on the **first**
run Flet downloads it from GitHub (once; it is kept in `~/.flet/client`). On Linux the file
is `flet-linux-<distro>-light-<arch>.tar.gz` (for example
`flet-linux-ubuntu24.04-light-amd64.tar.gz`). If that download fails, the app stops with
"Não foi possível preparar a janela do app", the address of the file and the likely cause,
instead of a long `urllib` traceback. Then:

- **no access to github.com** (no internet, DNS, firewall): download that file somewhere
  else (browser, another computer), put it in the **project folder** or in **`~/Downloads`**
  and run `flet run` again. The app unpacks it from there; it is only needed the first time.
- **proxy**: `export HTTPS_PROXY=http://server:port` and run again.
- **certificates** (a proxy or antivirus that inspects HTTPS): the app already tries again
  with the certificates pip uses; if it still fails, point `SSL_CERT_FILE` to the
  certificate of your network.
- **or use the browser**: `flet run --web` needs no download (everything comes from the
  `flet-web` package).

To see the exact file name for your machine:
`python -c "import flet_desktop; print(flet_desktop.get_artifact_filename())"`. If, after
that, the window does not open because of a missing system library (`lib….so`), install it
with the package manager (the Linux window uses GTK 3).

## How to use

The tabs are **Galeria**, **Importar**, **Exportar** and **Configurações**. The app always
opens in the Galeria, except the very first time (see below).

### First run and Configurações (settings)

The first time, the app shows only **Configurações**, with a welcome note and no tabs:
choose the library (required) and, if you want, type the Groq key (optional: it can be done
later). **Começar** is enabled once a library is chosen and takes you to the Galeria; from
then on the app opens straight in the Galeria, and Configurações is the last tab. (If you
already had a library from an older version, the app skips this screen.)

**Biblioteca**: the library used by every tab. The box on top shows the one in use, or a
warning if none is chosen or the chosen one was deleted/moved. Options:

- **Escolher biblioteca existente…**: the folder holding `metadata.db` (picking the folder
  above, such as `Documents`, also works if there is a single library inside it);
- **Criar biblioteca nova…**: choose where; if the folder is not empty, the library is
  created in a `Calibre Library` subfolder. Calibre itself (`calibredb`) creates it, so
  Calibre has to be installed, and no program may be using a library at that moment. To open
  it later in Calibre: **Library > Switch/create library** and choose the folder;
- **Pasta da biblioteca** + **Usar esta pasta**: type or paste the path (handy when the
  folder picker is not available). A path that is not a library is refused and the library
  in use stays;
- **Usar esta**: libraries your Calibre already knows are listed (the app reads the Calibre
  configuration: current library and recently used ones, plus the default `Calibre Library`
  folder in your user folder).

**Groq AI (opcional)**: the API key and the model (see *Using Groq AI* below). It is saved as
you type. With a key, the Importar tab shows **Usar Groq AI para preencher os dados**;
without one, that option does not appear.

**Calibre**: only needed when the app does not find Calibre on its own: the installation
folder or the `calibredb` tool. The line below says whether it was found.

If the library stops working later (moved, deleted, disk unplugged), the Galeria says so and
offers **Abrir Configurações**. **Recarregar** (next to the search) reads it again.

### 1. Importar (import)

1. **Adicionar PDFs…**, **Adicionar pasta…** or paste a path. The analysis starts on its own.
2. If the files follow a format, describe it in **Como importar** (or pick one in
   **Modelos**) and click **Aplicar**: parameters (`@name`, `@vol`, `@auth`...), the
   delimiters between them and fixed values for every PDF (`@auth=ONE`). The example line
   shows how the first file will be read. Empty = automatic.
3. Check title, author, series and volume in the list (edit whatever you need; untick what
   you do not want). Several authors: separate them with `&`.
4. Optional: tags for every book (e.g. `importado`).
5. **Importar para a biblioteca**: the books go to the destination chosen in step 3 (see
   *Which library receives the books*),
   with title, authors, year, language, tags and cover (1st page). Books the library already
   has (same title and author) are reported and not duplicated.
6. **Desfazer última importação** removes those books (they go to the Calibre recycle bin).
   It undoes the latest import into the destination selected in step 3.

> **If another program is using the library** (for instance Calibre itself, or an e-book
> reader), **close it before importing**: while it is open, the library tool refuses access
> and the app reports "A biblioteca está sendo usada por outro programa".

#### Using Groq AI to fill in the data (optional)

For file names with no pattern (`scan_0042.pdf`, `livro final v2.pdf`): type the **Groq API
key** in **Configurações** (create a free one at <https://console.groq.com/keys>), then tick
**Usar Groq AI para preencher os dados** in the Importar tab (it only appears when there is a
key). On **Analisar**, the app first works out the data as usual
and then asks the AI, **one book at a time**, for title, authors, series, volume, year,
publisher and language. The result shows up in the same review list: edit whatever you need
and click **Importar para a biblioteca**, just like in a normal import.

- **What is sent**: file name, title/author from inside the PDF, page count, what the app
  already worked out and the text of the first 3 pages (up to 2,500 characters). The PDF file
  itself is not sent. Image-only PDFs (scanned) have no text: the AI uses the rest alone.
- **Rules**: fixed values of "Como importar" (`@auth=ONE`) always beat the AI; whatever the
  AI does not know keeps what the app worked out. Each book shows "preenchido pela IA (N% de
  confiança)"; below 50% it is left in **atenção** for you to check. If the AI does not
  answer for a book, it keeps the app data and stays in **atenção**.
- **Key**: it is saved in the settings (`~/.personal_library/settings.json`, in plain text).
  If you would rather not save it, leave the field empty and set the `GROQ_API_KEY`
  environment variable (the option appears in Importar all the same).
- **Model**: `openai/gpt-oss-120b` by default. If Groq retires that model, the app says
  so; change the **Modelo** field (Configurações) to one from the list at
  <https://console.groq.com/docs/models>. Settings saved with the old default
  (`llama-3.3-70b-versatile`, shut down by Groq in August 2026) move to the new one alone.
- **Free plan limits**: when Groq asks to wait (error 429), the app waits the given time and
  tries again (up to 4 times). A refused key or no connection stops the queries; the books
  already analysed stay in the list. **Cancelar** stops it at any moment.

#### Which library receives the books

Step 3 has two options:

- **Biblioteca atual**: the library chosen in **Configurações** (the one the Galeria shows),
  with a **Configurações** button to change it. After the import the Galeria already shows
  the new books.
- **Outra biblioteca ou pasta**: pick (**Escolher…**) or paste a folder. If it is a library
  (or the folder above one), the books go there. If it is not a library yet, the app asks
  first and then **creates a new library** there (in a `Calibre Library` subfolder when the
  folder is not empty), using Calibre itself, and imports into it. The current library does
  not change: to see those books in the Galeria, choose that library in Configurações. The
  line under the folder tells which of the two will happen.

The choice and the folder are remembered. Step 3 also warns when Calibre was not found.

#### "Como importar": parameters, delimiters and fixed values

Write the parameters in the order they appear in the file name, with the delimiters used
between them (`-`, `_`, space, parentheses...):

| Parameter    | Means                                         | Also accepted                |
|--------------|-----------------------------------------------|------------------------------|
| `@name`      | title of the work                             | `@nome`, `@title`, `@titulo` |
| `@vol`       | volume: `Vol 18`, `Volume 41`, `v03`, `03`    | `@volume`                    |
| `@auth`      | author(s)                                     | `@autor`, `@author`          |
| `@year`      | year: `1999` or `(1999)`                      | `@ano`                       |
| `@series`    | series, when different from `@name`           | `@serie`                     |
| `@publisher` | publisher                                     | `@editora`                   |
| `@lang`      | language (`pt`, `por`, `en`...)               | `@idioma`                    |
| `@tags`      | tags, separated by commas                     | `@etiquetas`                 |
| `@skip`      | part to ignore                                | `@ignorar`                   |

**Fixed value** (holds for every PDF and beats the file name and the PDF metadata):
`@parameter=value`, at the end of the pattern or separated by `;`.

| Como importar                                        | `One Punch Man - Vol 18` becomes                                |
|------------------------------------------------------|-----------------------------------------------------------------|
| `@name - @vol - @auth`                               | title `One Punch Man`, vol. 18, series `One Punch Man`           |
| `@name - @vol; @auth=ONE`                            | the same, author **ONE** for all                                 |
| `@name - @vol - @auth=ONE`                           | the same; if the file has a 3rd part, it is replaced by ONE      |
| `@name - @vol; @series=Coleção OPM`                  | title `One Punch Man`, vol. 18, series `Coleção OPM`             |
| `@name - @vol; @auth=ONE; @tags=mangá; @publisher=Panini; @lang=pt` | the same, with tag, publisher and language        |
| `@auth=ONE` (no pattern)                             | automatic mode, only the author fixed                            |
| `@vol; @name=One Punch Man` (files `01.pdf`, `02.pdf`...) | fixed title and volume from the file name                   |

Other examples: `@auth - @name (@year)` reads `Machado de Assis - Dom Casmurro (1899)`;
`@series - @vol - @name` reads `Harry Potter - 1 - A Pedra Filosofal`;
`@skip - @name - @auth` ignores the `[Grupo]` of `[Grupo] - Iracema - José de Alencar`.
Parts missing at the end of the name are left empty. Files outside the pattern are left in
**atenção** and are read in automatic mode (the fixed values still hold). When there is a
pattern, the file name counts for more than the metadata inside the PDF, which only fills in
what is missing. The old format (`NOME - VOL - AUTOR`) is still accepted.

**Each parameter fills in its own field only**: `@name` is the title (exactly), `@vol` is the
volume, `@auth` the author, `@series` the series. If the pattern puts something like `Vol 01`
in the author or in the title (e.g. `@name - @auth` on `One Punch Man - Vol 01`), the book is
left in **atenção** and the example line warns "parece um volume: use @vol".

**Volumes and series**: Calibre only keeps the volume number inside a series (with no series
it drops the number). That is why, when there is `@vol` and no `@series`, the series is the
`@name` itself, and the example line shows it ("Série: One Punch Man (de @name)"). For
another series, use `@series` in the pattern or `@series=...`.

**Duplicates**: Calibre treats books with the same title and author as duplicates, and would
refuse volume 2 of "One Punch Man". For volumes, the app compares title + author + series +
volume against the library before importing (the same volume again shows up as "já existe")
and sends the rest for Calibre to accept. In the Galeria tab each cover shows the volume, and
sorting by **Título** or **Série e volume** puts the volumes in order. On export, volumes
with the same title and author get the volume in the file name
(`One Punch Man - Vol. 18 - ONE.pdf`).

Automatic mode (empty field) also recognises volumes (`Vol 18`, `Volume 41`, `v03`, `- 03`)
and follows the same rules.

### 2. Galeria (gallery)

The books of the library chosen in Configurações show up as a grid of covers like in
Calibre: search by title, author, tag, series or publisher (ignoring accents) and order
(most recent, title, series and volume, author, publication).

- **Series sidebar**: "Todos os livros", "Sem série" and each series with its book count.
  Click a series (e.g. *Spider-Geddon*) to see only it, with the volumes in order; the search
  and the order still hold inside the series.
- **Renaming a series**: the small pencil next to the series. It changes the series in every
  book of it and, if you want, the titles equal to the old name too (volumes imported with
  `@name`). If the new name already belongs to another series, the books move into it (the
  dialog says so).
- **Selecting and opening** (like in a file manager):
  - **one click** selects only that book (it gets highlighted);
  - **Ctrl+click** (**Cmd+click** on macOS) adds the book to the selection and keeps the
    others; Ctrl+click on a selected book takes it out;
  - **Shift+click** selects every book from the last clicked one to this one, in the order
    shown (the search, series and sort apply, and the range can span pages);
    **Ctrl+Shift+click** adds that range to the books already selected;
  - the count at the bottom says how many are selected, including those on other pages;
  - **two clicks**, or **right button > Abrir**, open the details window. There, the small
    pencil next to the title renames the book (✓ saves, ✕ cancels) and **Abrir livro**
    opens the book for reading.
- **Reading** (**Abrir livro**): with a single format it just opens; with more than one
  (e.g. a book with both PDF and EPUB after **Converter para EPUB**) there is one button
  per format, **Abrir PDF**, **Abrir EPUB**..., so you choose which one to read. A PDF
  opens in a **reader window of its own**, one page at a time. It is a normal window:
  maximize, minimize, resize or close it, and keep using the app meanwhile; several books
  can be open at once, each in its window. Turn pages with the buttons below the page, by
  typing the page number, or with the keyboard: → ↓ Page Down and space go forward, ← ↑
  Page Up go back, Home/End go to the first/last page, Esc closes the window. The button
  at the top right opens the file in the default program of the system. Other formats
  (EPUB...) and PDFs the app cannot read (protected by a password, damaged) open in the
  default program instead.
  - In the web version (`flet run --web`) the book opens inside the app window instead,
    in place of the tabs (**←** or Esc goes back to the gallery).
  - Each reader window is a small separate process (Flet has one window per app). If one
    fails to open, the status bar says so and the error is in
    `~/.personal_library/reader-errors.log`.
- **Editing metadata** (**right button > Editar metadados**):
  - **one book**: every field, filled in, next to the cover: title, authors (separate them
    with `&`), series and volume, publisher, year, tags, languages (`pt`, `en`...),
    identifiers (`isbn:978...`) and description. Only the fields you change are written;
    the sort names of the title and authors follow them automatically;
  - **several books** (right button on one of the selected books): each field has a
    checkbox, and only the ticked fields are written, with the same value in every
    selected book (typing in a field ticks it). "(vários valores)" marks the fields where
    the books differ. Tags and languages replace the ones each book had. Volume and
    identifiers are edited one book at a time;
  - only the books on screen are edited (a selected book hidden by the search or the
    series filter is left alone). Invalid values (a year like `ontem`, a language like
    `português`) are shown in a red box at the top of the dialog and the field is marked in
    red; nothing is written until they are fixed (the mark goes away as you type);
  - the dialog stays open while saving (**Gravando…**; **Cancelar** stops it). If Calibre
    refuses the change (for instance, the library is open in Calibre), the reason shows in
    the same red box and what you typed is kept: close the other program and click
    **Salvar** again.
- **Converting PDF to EPUB** (**right button > Converter para EPUB**): like Editar
  metadados, it works on **one book** (right button on a book that is not selected) or on
  **the selected books** (right button on one of them). The dialog first says what will
  happen: how many will be converted, which already have an EPUB (left as they are, unless
  you tick **Substituir o EPUB…**) and which have no PDF (left out). **Converter** closes
  it and the conversion runs in the background, one book at a time, with the progress in
  the status bar (**Cancelar** stops it, even in the middle of a book).
  - **The app itself converts** (in Python, with the libraries it already uses; no other
    program): it reads the text of each page with its size and position and rebuilds the
    book: the size of most of the text is the body, bigger lines are headings (a short bold
    line alone is a subheading), the title of the book/chapter repeated on top of the pages
    and the page numbers are dropped, lines are joined into paragraphs (a new one at a
    bigger gap, an indent, a short last line or a list item; a word hyphenated at the end
    of a line is joined again, and a paragraph goes on across pages), pictures stay where
    they were, and the book is split into **chapters at the headings** (with a table of
    contents; every 10 pages when the PDF has no headings). **Pages without text**
    (scanned) go in as a picture of the whole page; blank pages are left out.
  - The EPUB (EPUB 3, readable by older EPUB 2 readers too) gets the **title, authors,
    series, tags, description, language, ISBN and cover of the library** (not the ones
    inside the PDF). It is added to the same book as one more format by Calibre's tool
    (`calibredb`, like every change to the library); the PDF stays, and **Abrir livro**
    keeps opening the PDF.
  - Problems (Calibre not found, another job running) show in a red box on top of the
    dialog. Books that fail (damaged or password-protected PDF, a PDF without any
    content) are listed at the end in a **Conversão com erros** window, with the reason
    of each one (also in the **Registro**).

To display them, the gallery only reads the library (database opened read-only) and works
with Calibre open. Renaming goes through the library tool (`calibredb`), like importing: if
another program is using the library, close it first. The gallery refreshes on its own after
importing or renaming.

### 3. Exportar (export)

Tick the books of the library (they all start ticked; the filter and "Marcar/Desmarcar todos"
help you choose), choose the destination folder and click **Exportar**. Books in a series show
their volume next to the title (`One Punch Man · Vol. 18 — ONE`). Each book becomes:

```
Autor/Título/Título - Autor.pdf     (and the other formats the book has)
Autor/Título/Título - Autor.opf     all the metadata: series, publisher, ISBN, description...
Autor/Título/cover.jpg
```

**Simular** shows what would be done without touching the disk; **Desfazer última** deletes
the export. The exported folder goes into any Calibre with *Add books → Add from folders and
sub-folders*, by dragging the PDFs or through the auto-add folder (in that case untick "One
folder per book", because Calibre does not look into subfolders).

> The destination cannot be a Calibre library: Calibre only shows books registered in
> `metadata.db`, and files copied straight there would stay invisible. To put books into a
> library, use the Importar tab.

The bottom bar shows the progress, the **Cancelar** button and the latest message;
**Registro** opens the history (it opens on its own when there is an error).

The **moon** button at the top right switches the app to dark mode (tooltip **Modo
escuro**); in dark mode it becomes a **sun** that switches back (**Modo claro**). The
choice is saved in the settings, so the app opens the way you left it, and reader windows
opened from the gallery follow it too (the PDF page itself keeps its own colours).

## How the library reads the metadata

Rules checked in the Calibre code (`calibre/ebooks/metadata/meta.py` and `opf2.py`); the
names it requires are all in `src/library/manager.py`:

- Only an `.opf` carrying the `opf:scheme="calibre"` identifier is used. Without it the file
  is ignored and the data from inside the PDF wins ("Microsoft Word - doc1", "admin"...).
- For a PDF added on its own, only the `.opf` **with the same name** as the PDF is read.
  That is why the app writes `Título - Autor.opf`.
- The year goes as `YYYY-01-01T12:00:00+00:00`: with midnight UTC it would show up as
  December of the previous year in time zones such as Brazil's.
- The `opf:file-as` of every author carries the sort name of the whole book
  (`Lima, Ana & Dias, Rui`), which is how the library writes and reads it.
- The command line tool (`calibredb`) is called with the output in English, so the app
  understands the answer even when the program is in Portuguese.
- Importing goes through a temporary folder (PDF + `.opf` + cover) and the tool; the
  temporary folder is deleted at the end, even on error.

## Safety of the files

- The source PDFs are never changed nor deleted.
- Copies are written as `.part`, verified (size and SHA-256) and only then renamed; the
  `.opf` and the cover are written first, so the book never shows up without them.
- The library is only changed by Calibre's own tool (`calibredb`); the app merely reads its
  database (in read-only mode).
- Undo never overwrites files; undone imports go to the Calibre recycle bin.
- If the disk has no room for the batch, nothing is copied.
- No PDF leaves your computer and there is no telemetry. The app only uses the network if you
  tick **Usar Groq AI**: in that case, the text clues of each book (see above) go to Groq.

## Structure

The code lives in `src/`, split into folders by subject. Each folder only uses the ones below
it:

```
ui/                        the interface
importing/  exporting/     the logic of the Importar and Exportar tabs, and of
converting/                converting books (PDF -> EPUB)
library/                   the e-book library
parsing/  pdf/             file name and PDF content
core/                      the base
```

The logic does not know about the interface, and only `library/` knows about the external
program. The one exception to the order: `core/settings.py` takes the name of the default
Groq model from `importing/groq_client.py`.

```
pyproject.toml             project, dependencies and `flet run` configuration
main.py                    entry point (what `flet run` executes)
src/
  __init__.py              name and version of the app

  core/                    base used by the whole app
    paths.py               app folders (~/.personal_library)
    settings.py            settings (settings.json)
    logging_setup.py       file log
    models.py              BookEntry, ImportOptions, Status
    files.py               verified copy, disk space, undo (manifest), open with the system
    text.py                text cleanup, safe file names, accent-insensitive search

  parsing/                 book data from the file name
    people.py              person names: recognise, split, sort
    volumes.py             volumes in the name ("Vol 18", "v03")
    filename_parser.py     automatic mode: title/author/volume from the file name
    import_spec.py         "Como importar": @name - @vol; @auth=ONE (and its example line)

  pdf/                     reading PDFs
    pdf_reader.py          metadata from inside the PDF (and what is junk)
    pdf_cover.py           cover = 1st page
    pdf_pages.py           pages as images, one at a time (for the reader)
    pdf_layout.py          text lines (size, weight, position) and pictures of each page
    pdfium_lock.py         the one lock for PDFium (not thread-safe)

  importing/               Importar tab (the logic)
    analysis.py            find PDFs, build each book, duplicates
    groq_client.py         client of the Groq API (waits, retries, errors)
    ai_metadata.py         "Usar Groq AI": clues of each PDF -> book data
    importer.py            reviewed PDFs -> library (and undo)

  exporting/               Exportar tab (the logic)
    exporter.py            library -> folder with .opf and cover

  converting/              Converter para EPUB (the logic; done by the app itself)
    converter.py           PDF -> EPUB, and the books of the library (EPUB added by the tool)
    layout.py              lines of the pages -> headings, paragraphs, pictures, chapters
    epub.py                writes the EPUB file (package, chapters, contents, cover)

  library/                 the e-book library
    manager.py             THE ONLY place with the names of the external program
    database.py            read-only access to the library database
    search.py              search and order
    thumbnails.py          cover thumbnails
    opf.py                 .opf format
    location.py            validate, find and where to create libraries
    cli.py                 command line tool: add, remove, create
    renamer.py             rename books and series (through the library tool)
    metadata_editor.py     edit the metadata of one book or many (through the library tool)

  ui/                      Flet interface
    app.py                 window, status bar, jobs and the open library
    desktop_client.py      gets the window program of Flet ready on the first run
    widgets.py             reused pieces (sections, paging, status colours)
    theme.py               light and dark mode: themes and the shade of each colour per mode
    import_destination.py  Importar, step 3: current library, or another one (created if needed)
    library_picker.py      choose/create/switch the library (the Biblioteca part of Configurações)
    settings_tab.py        Configurações tab and the first-run screen (library, Groq key, Calibre)
    import_tab.py          Importar tab
    export_tab.py          Exportar tab
    gallery_tab.py         Galeria tab: grid, filters, pages; wires each card to the modules below
    selection.py           selection rules: click, Ctrl+click, Shift+click (no Flet)
    keyboard.py            are Shift/Ctrl held? (the window keyboard listener)
    book_views.py          cover, card and details window of a book
    series_sidebar.py      series sidebar (filter and rename)
    metadata_dialog.py     the "Editar metadados" dialog (one book or several)
    convert_dialog.py      the "Converter para EPUB" dialog, and the window with its errors
    library_edits.py       runs a change through the library tool and reports it
    book_opener.py         Abrir livro: reader window, reader in the app, or default program
    reader.py              reading a PDF, one page at a time (the reader itself)
    reader_launcher.py     starts a reader window (a separate process)
    reader_window.py       the reader window program (what runs in that process)
tests/                     pytest, in folders that mirror src/ (tests/ui/test_gallery_tab.py
                           tests src/ui/gallery_tab.py); helpers.py: shared test helpers,
                           conftest.py: fixtures
evals/                     how well the AI fills in the data (see Tests)
CLAUDE.md, .claude/        instructions, permissions, hook and skill for Claude Code
.github/workflows/         tests on Windows and Linux at every push
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The tests are in folders that mirror `src/`: the tests of `src/library/search.py` are in
`tests/library/test_search.py`. `tests/helpers.py` has what several tests share (test PDFs, a
sample library, a fake Flet, a fake library tool, the gestures of the gallery) and
`tests/conftest.py` the fixtures. Run one folder with `python -m pytest tests/ui`.

Most interface tests use a fake Flet: they check the wiring logic, **not** the looks.
`tests/ui/test_real_flet.py` builds the screens and dialogs with the installed Flet, which
catches control arguments that do not exist in it; it still draws nothing, so open the app
and test it by hand too.

The EPUBs written by the conversion are also checked with **epubcheck**, the official
validator of the EPUB standard, when it is installed (`pip install epubcheck`; it needs
Java). Without it those two tests are skipped; they take a few seconds each.

### Lint

`python -m ruff check .` looks for mistakes (rules in `pyproject.toml`).

### Measuring the AI

The tests use a fake AI: they check the wiring, **not** whether the answers are good. That is
measured apart, over 24 books with known answers (`evals/ai_metadata_cases.json`):

```bash
python -m evals.ai_metadata --no-ai     # what the app works out alone (no network)
python -m evals.ai_metadata             # with the AI (needs GROQ_API_KEY; uses your quota)
```

Run it before and after changing the prompt or the model, and add there any book the AI gets
wrong.

## Known limits

- Reading the author from the file name is a heuristic: check the list before importing.
- The AI gets things wrong too (and may "make things up"): check the list, above all the
  books left in atenção.
- Author lists separated by commas alone (`Silva, Souza, Lima`) are not split; use `&`.
- The library tool refuses access while another program is using it (close it to import).
- Reader windows need Python, so they work when the app runs with `flet run` or
  `python main.py`; a packaged app reads the book inside its own window instead.
- The gallery shows 60 books per page.
- PDF to EPUB is never perfect: a PDF has pages, not flowing text. Text in two columns,
  tables, footnotes and text inside pictures come out less tidy (in the order the PDF
  keeps them), a compound word hyphenated exactly at the end of a line may lose its hyphen
  (unless the book writes it with the hyphen elsewhere), and scanned pages become pictures,
  not text (there is no OCR). A book of a few hundred pages takes seconds.
