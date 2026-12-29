"""Converter para EPUB: right button on one book, or on the selected books."""
import asyncio
import inspect

from helpers import ConvertingCli, gestures, log_lines, menu_item, open_library, press_shift


def open_convert_dialog(app, card):
    """Right button on the card, then Converter para EPUB; returns the ConvertDialog."""
    card.control.content.on_secondary_tap_down(None)
    menu_item(card, "Converter para EPUB").on_click(None)
    return app.page.dialogs[-1].actions[-1].on_click.__self__  # Converter -> its dialog


def card_of(app, title):
    return next(card for card in app.gallery.cards if card.book.title == title)


def texts(dialog):
    return [line.value for line in dialog.summary.controls]


def test_convert_one_book(app, make_library, tmp_path, fake_cli):
    open_library(app, make_library, tmp_path)
    cli = ConvertingCli()
    fake_cli.set(cli)
    dom = card_of(app, "Dom Casmurro")
    dialog = open_convert_dialog(app, dom)
    assert dialog.dialog.title.value == "Converter para EPUB: Dom Casmurro"
    assert texts(dialog) == ["O PDF deste livro será convertido para EPUB."]
    assert not dialog.error_banner.visible and not dialog.replace.visible
    assert not dialog.btn_convert.disabled and dialog.btn_convert.content == "Converter"
    assert inspect.iscoroutinefunction(dialog.btn_convert.on_click)
    asyncio.run(dialog.btn_convert.on_click(None))
    assert app.page.dialogs == []  # closed: it runs in the background (status bar)
    assert cli.added == [dom.book.id]
    assert log_lines(app)[-1] == "Convertidos para EPUB: 1 de 1 livro(s)."


def test_convert_the_selected_books(app, make_library, tmp_path, fake_cli):
    open_library(app, make_library, tmp_path)
    cli = ConvertingCli()
    fake_cli.set(cli)
    gallery = app.gallery
    gestures(gallery.cards[0])[0](None)
    press_shift(app)
    gestures(gallery.cards[2])[0](None)
    press_shift(app, down=False)
    dialog = open_convert_dialog(app, gallery.cards[1])  # right button inside the selection
    assert dialog.dialog.title.value == "Converter 3 livros para EPUB"
    assert texts(dialog) == ["3 de 3 livros serão convertidos."]
    assert dialog.btn_convert.content == "Converter 3"
    asyncio.run(dialog.convert(None))
    assert sorted(cli.added) == sorted(card.book.id for card in gallery.cards[:3])


def test_right_button_outside_the_selection_converts_only_that_book(app, make_library,
                                                                    tmp_path, fake_cli):
    open_library(app, make_library, tmp_path)
    fake_cli.set(ConvertingCli())
    gallery = app.gallery
    gestures(gallery.cards[0])[0](None)
    dialog = open_convert_dialog(app, gallery.cards[3])
    assert dialog.books == [gallery.cards[3].book]


def test_books_with_epub_or_without_pdf(app, make_library, tmp_path, fake_cli):
    root = open_library(app, make_library, tmp_path)
    cli = ConvertingCli()
    fake_cli.set(cli)
    gallery = app.gallery
    dom, cortico = card_of(app, "Dom Casmurro"), card_of(app, "O Cortiço")
    cortico.book.formats["EPUB"] = cortico.book.formats["PDF"]  # already has one
    dom.book.format_path(root, "PDF").unlink()  # no PDF
    gestures(gallery.cards[0])[0](None)  # all four selected
    press_shift(app)
    gestures(gallery.cards[-1])[0](None)
    press_shift(app, down=False)
    dialog = open_convert_dialog(app, cortico)
    assert texts(dialog) == ["2 de 4 livros serão convertidos.",
                             "1 já têm EPUB (ficam como estão): O Cortiço.",
                             "1 não têm PDF (ficam de fora): Dom Casmurro."]
    assert dialog.replace.visible and dialog.btn_convert.content == "Converter 2"
    dialog.replace.value = True
    dialog.on_replace(None)
    assert dialog.btn_convert.content == "Converter 3"
    assert "serão convertidos de novo" in texts(dialog)[1]


def test_one_book_that_already_has_epub(app, make_library, tmp_path, fake_cli):
    open_library(app, make_library, tmp_path)
    fake_cli.set(ConvertingCli())
    cortico = card_of(app, "O Cortiço")
    cortico.book.formats["EPUB"] = cortico.book.formats["PDF"]
    dialog = open_convert_dialog(app, cortico)
    assert texts(dialog)[0].startswith("Este livro já tem EPUB")
    assert dialog.btn_convert.disabled
    assert dialog.replace.label == "Substituir o EPUB que ele já tem"
    dialog.replace.value = True
    dialog.on_replace(None)
    assert not dialog.btn_convert.disabled


def test_one_book_without_pdf(app, make_library, tmp_path, fake_cli):
    root = open_library(app, make_library, tmp_path)
    fake_cli.set(ConvertingCli())
    dom = card_of(app, "Dom Casmurro")
    dom.book.format_path(root, "PDF").unlink()
    dialog = open_convert_dialog(app, dom)
    assert texts(dialog) == ["Este livro não tem PDF para converter."]
    assert dialog.btn_convert.disabled
    asyncio.run(dialog.convert(None))  # even if clicked: explained, nothing runs
    assert dialog.error_banner.visible
    assert dialog.error.value == "Nenhum dos livros selecionados tem PDF para converter."
    assert len(app.page.dialogs) == 1


def test_problems_show_on_top_and_block_converting(app, make_library, tmp_path, fake_cli):
    open_library(app, make_library, tmp_path)
    card = app.gallery.cards[0]
    for tool, expected in ((None, "Calibre não encontrado"),
                           (ConvertingCli(has_converter=False), "ebook-convert")):
        fake_cli.set(tool)
        dialog = open_convert_dialog(app, card)
        assert dialog.error_banner.visible and expected in dialog.error.value
        assert dialog.btn_convert.disabled
        app.page.pop_dialog()
    fake_cli.set(ConvertingCli())
    app.busy = True
    dialog = open_convert_dialog(app, card)
    assert dialog.error.value.startswith("Aguarde")


def test_failures_open_a_window_with_the_reasons(app, make_library, tmp_path, fake_cli):
    open_library(app, make_library, tmp_path)
    fake_cli.set(ConvertingCli(fail_titles={"Dom Casmurro"}))
    dialog = open_convert_dialog(app, card_of(app, "Dom Casmurro"))
    asyncio.run(dialog.convert(None))
    [window] = app.page.dialogs
    assert window.title.value == "Conversão com erros"
    banner, line = window.content.controls
    assert banner.visible and "1 com erro" in banner.content.controls[1].value
    assert line.value == "• Dom Casmurro: ValueError: No text found"
    assert any("✗ Dom Casmurro" in text for text in log_lines(app))  # and in the log
    window.actions[0].on_click(None)
    assert app.page.dialogs == []
