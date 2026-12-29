

# FLAG
1 | Intent disambiguation (understanding what you meant
it assumed I wanted move the 'import to' form, from 'Import book' page to Settings. I should only move the GROQ API key field, and in the 'import to' only change the information ou link that was pointing to galery, now needs to pint to settings.

2 | Proactivity calibration (acting vs. asking first)
It assumed that after the process finish the user would like to see a message.
It should only change the process (script) without update the UI (create screens).

## Task
The project is a desktop system that manage books (pdf) like Calibre app. It starter as a solution to import books to Calibre app, now, it is working as a book manager.
The first goal is fix the import books process, the AI model is getting some errors for some books. We need to understand the reason and fix it.
The second goal, is review the EPUB converter, this function needs to export the books (pdfs) to EPUB for tables and cellphones.
The last goal is add dark mode and settings screen

## How to judge completion
Run the app (desktop) create a library,  and import more books fot it, after need choose a differente library and import book for it. With the library OK, you need to edit the metadata of ONE book, and after many books together.  After that convert PDF to EPUB format and apply the dark modo to the app. And finally be able to convert the PDF to EPUB format.
After all the manual test, run the pytest.


## Notes
This is a open source project that I started to automaticaly convert the PDF books to calibres format, you can find the code here https://github.com/JefersonKlaus/personal_library. Now this project is working as a personal library where I can import my books there and read theam.  I can update the metadatas one by one, or in bath. Now I need to configure the dark mode and fix 2 bugs (import using AI and convert to EPUB).


## How to test

I ran and I test it manually, adding PDFs, analyzing and reviwing the metadata, editing it, I created a new library and imported many PDFs. After I got a existent library and imported new books in there. So I open the PDF in the app to read the books and the entire flow works. Alfter that I ran pytest.

SETUP:
cd workspace/personal_library
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt


ACTION: flet run
RESULT: The app opened and I used it

ACTION: pytest
RESULT:  437 passed, 2 skipped



UPDATED:
pdf2calibre\metadata.py
pdf2calibre\models.py
pdf2calibre\naming.py
pdf2calibre\opf.py
pdf2calibre\organizer.py
pdf2calibre\planner.py
pdf2calibre\settings.py
pdf2calibre\ui.py
pdf2calibre\calibre.py
main.py

CREATED:
pdf2calibre\exporter.py
pdf2calibre\gallery_ui.py
pdf2calibre\library_import.py
pdf2calibre\library.py

TESTS:
tests\conftest.py
tests\test_exporter_import.py (CREATED)
tests\test_library.py (CREATED)
tests\test_metadata.py
tests\test_naming.py
tests\test_opf_calibre_settings.py
tests\test_organizer.py
tests\test_planner.py
tests\test_ui_wiring.py