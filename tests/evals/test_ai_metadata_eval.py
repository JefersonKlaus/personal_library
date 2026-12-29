"""The measuring itself (evals/ai_metadata.py), without asking the AI."""
from evals import ai_metadata as evaluation
from src.core.models import ImportOptions
from src.importing.ai_metadata import AiBook, apply_answer
from src.importing.analysis import build_entry


def test_perfect_answers_get_everything_right(tmp_path):
    """Every case can be passed: the right answer, put into the book by the app, has no
    mistakes (otherwise the case would measure the app and not the AI)."""
    for case in evaluation.load_cases():
        expected = case["expected"]
        assert set(expected) <= set(evaluation.FIELDS)
        first = {k: v[0] if isinstance(v, list) and k != "authors" else v
                 for k, v in expected.items()}
        entry = build_entry(evaluation.make_case_pdf(case, tmp_path), ImportOptions())
        authors = [name for name in first.get("authors", []) if name != "Unknown"]
        answer = AiBook(**{**{k: v for k, v in first.items() if v is not None},
                           "authors": authors, "confidence": 0.9})
        apply_answer(entry, answer, fixed={})
        assert evaluation.mistakes(entry, expected) == {}, case["file"]


def test_what_counts_as_a_mistake():
    assert evaluation.is_right("title", "MEMORIAS póstumas", "Memórias Póstumas")
    assert evaluation.is_right("publisher", "Editora Ática", "Ática")
    assert evaluation.is_right("publisher", "Panini", ["Panini Comics", "Panini"])
    assert evaluation.is_right("authors", ["B", "A"], ["A", "B"])
    assert not evaluation.is_right("authors", ["A"], ["A", "B"])
    assert not evaluation.is_right("year", None, 1999)
    assert not evaluation.is_right("series", "Dune", "")  # invented
