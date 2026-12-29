"""Rebuilding the structure of a book (headings, paragraphs, chapters) from PDF lines."""
from types import SimpleNamespace

from src.converting import layout
from src.converting.layout import build_blocks, join_lines, split_chapters

HEIGHT = 600


class Page:
    """A page written line by line, like the PDF reader gives them."""

    def __init__(self, number, height=HEIGHT):
        self.number, self.width, self.height = number, 420, height
        self.lines, self.images = [], []
        self.y = height - 100  # baseline of the next line (below the running header)

    def line(self, text, size=11, left=40, right=None, bold=False, gap=0.0, y=None):
        if y is None:
            self.y -= gap
            y = self.y
            self.y -= size * 1.3
        right = right if right is not None else 380  # justified: the full width
        self.lines.append(SimpleNamespace(text=text, size=size, bold=bold, left=left,
                                          right=right, bottom=y, top=y + size))
        return self

    def picture(self, top, whole_page=False):
        self.images.append(SimpleNamespace(top=top, whole_page=whole_page, href="x.jpg"))
        return self


def texts(blocks):
    return [(block.kind, block.text) for block in blocks]


def test_join_lines_and_hyphens():
    assert join_lines("uma palavra", "seguinte") == "uma palavra seguinte"
    assert join_lines("extraordi-", "nária") == "extraordinária"
    assert join_lines("extraordi\ufffe", "nária") == "extraordinária"  # PDFium's mark
    assert join_lines("ano 2020-", "2021") == "ano 2020- 2021"  # not a word
    assert join_lines("São Paulo -", "Rio") == "São Paulo - Rio"
    words = layout.vocabulary(["Seja bem-vindo ao livro"])
    assert join_lines("seja bem-", "vindo", words) == "seja bem-vindo"  # a compound
    assert join_lines("seja bem\ufffe", "vindo", words) == "seja bem-vindo"


def test_paragraphs_end_at_indent_gap_or_short_line():
    page = (Page(1)
            .line("Primeiro parágrafo começa aqui com recuo", left=54)
            .line("e continua na linha seguinte até o fim do")
            .line("parágrafo, que termina aqui.", right=200)  # short: ends here
            .line("Segundo parágrafo, com recuo de novo e", left=54)
            .line("mais uma linha.")
            .line("Terceiro depois de um espaço maior entre os", gap=14)
            .line("parágrafos, sem recuo.", right=180))
    assert texts(build_blocks([page])) == [
        ("p", "Primeiro parágrafo começa aqui com recuo e continua na linha seguinte até o "
              "fim do parágrafo, que termina aqui."),
        ("p", "Segundo parágrafo, com recuo de novo e mais uma linha."),
        ("p", "Terceiro depois de um espaço maior entre os parágrafos, sem recuo."),
    ]


def test_headings_by_size_and_bold_subheadings():
    page = (Page(1)
            .line("Capítulo 1", size=20, bold=True, right=150)
            .line("O começo de tudo", size=15, right=200)
            .line("Um parágrafo normal do livro com o tamanho do corpo", left=54)
            .line("do texto, que é o mais comum em todo o livro.", right=250)
            .line("Uma lembrança", bold=True, right=120, gap=10)
            .line("Mais um parágrafo normal, com o texto corrido do", left=54)
            .line("livro, e ainda mais texto para ser o corpo.", right=250))
    assert [kind for kind, _text in texts(build_blocks([page]))] == ["h1", "h2", "p", "h3", "p"]


def test_a_heading_on_two_lines_is_one_heading():
    page = (Page(1).line("O Grande Livro", size=20).line("das Coisas", size=20)
            .line("Texto do livro com bastante conteúdo para ser o corpo principal", left=54)
            .line("de todas as páginas do livro inteiro até o fim.", right=250))
    assert texts(build_blocks([page]))[0] == ("h1", "O Grande Livro das Coisas")


def test_running_headers_and_page_numbers_are_dropped():
    pages = []
    for number in range(1, 5):
        page = Page(number).line("Histórias do Interior", size=8, y=HEIGHT - 30)
        page.line(f"Texto da página {number} sem fim de frase e", left=54)
        page.line("continua", right=120)
        page.line(str(number), size=8, y=20)
        pages.append(page)
    [block] = build_blocks(pages)
    assert block.text == ("Texto da página 1 sem fim de frase e continua Texto da página 2 "
                          "sem fim de frase e continua Texto da página 3 sem fim de frase e "
                          "continua Texto da página 4 sem fim de frase e continua")


def test_a_paragraph_goes_on_in_the_next_page_only_if_it_did_not_end():
    first = Page(1).line("Uma frase que fica pela metade no fim da", left=54).line("página e")
    second = (Page(2).line("continua aqui até o ponto final.", right=200)
              .line("Outro parágrafo começa com recuo.", left=54, right=220))
    third = Page(3).line("Este começa numa página nova.", left=54, right=200)
    assert [text for _kind, text in texts(build_blocks([first, second, third]))] == [
        "Uma frase que fica pela metade no fim da página e continua aqui até o ponto final.",
        "Outro parágrafo começa com recuo.",
        "Este começa numa página nova.",
    ]


def test_list_items_are_separate_paragraphs():
    page = Page(1).line("• Primeiro item").line("• Segundo item").line("1. Um número")
    assert len(build_blocks([page])) == 3


def test_pictures_stay_where_they_were():
    page = (Page(1).line("Texto acima da figura, que termina aqui.", right=220)
            .picture(top=HEIGHT - 100)
            .line("Texto abaixo da figura.", right=200, y=HEIGHT - 300))
    blocks = build_blocks([page])
    assert [block.kind for block in blocks] == ["p", "img", "p"]
    assert blocks[1].image.href == "x.jpg"


def test_headings_everywhere_means_the_body_size_was_wrong():
    """Only big text (e.g. a children's book): no headings invented."""
    page = Page(1).line("Texto", size=30).line("Mais texto grande do livro", size=30)
    page.line("nota", size=8)
    assert all(kind == "p" for kind, _text in texts(build_blocks([page])))


def test_chapters_at_the_top_headings():
    page = (Page(1).line("Prefácio sem título antes dos capítulos.", right=250)
            .line("Capítulo 1", size=20).line("Texto do um.", left=54, right=150)
            .line("Capítulo 2", size=20).line("Texto do dois.", left=54, right=150))
    chapters = split_chapters(build_blocks([page]))
    assert [chapter.title for chapter in chapters] == ["Início", "Capítulo 1", "Capítulo 2"]


def test_without_headings_chapters_every_few_pages(monkeypatch):
    monkeypatch.setattr(layout, "PAGES_PER_PART", 2)
    pages = [Page(n).line(f"Página {n} termina aqui.", right=200) for n in range(1, 6)]
    chapters = split_chapters(build_blocks(pages))
    assert [chapter.title for chapter in chapters] == [
        "Páginas 1–2", "Páginas 3–4", "Página 5"]


def test_long_chapters_are_split_in_parts(monkeypatch):
    monkeypatch.setattr(layout, "MAX_CHAPTER_CHARS", 50)
    page = Page(1).line("Capítulo 1", size=20)
    for number in range(6):
        page.line(f"Parágrafo número {number} do capítulo, que", left=54)
        page.line("termina aqui.", right=150)
    chapters = split_chapters(build_blocks([page]))
    assert [chapter.part for chapter in chapters] == [1, 2, 3, 4]
    assert {chapter.title for chapter in chapters} == {"Capítulo 1"}
