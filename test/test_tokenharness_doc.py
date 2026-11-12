"""docs/TOKENHARNESS.md holds its invariant ids, unique and in order, each with its test named (TODO 9.1, R-042)."""
from pathlib import Path

from scripts.checks import tokenharness_doc

DOC = "## TKH-01 One · held by `test/test_a.py`\n\n## TKH-02 Two · held by `test/test_b.py`, `test/x.py`\n"


def test_the_real_document_holds(root: Path) -> None:
    text = (root / "docs" / "TOKENHARNESS.md").read_text()
    assert tokenharness_doc.problems(text, root / "neonrain" / "tokenharness") == []


def test_a_clean_document_holds(tmp_path: Path) -> None:
    assert tokenharness_doc.problems(DOC, tmp_path / "absent") == []


def test_a_duplicate_and_a_gap_are_caught() -> None:
    assert tokenharness_doc.numbering_problems(DOC + "## TKH-02 Again · held by `test/c.py`\n") == [
        "TKH-02 appears 2 times", "invariant 3 is TKH-02, expected TKH-03"
    ]
    assert tokenharness_doc.numbering_problems("## TKH-01 a\n\n## TKH-03 c\n") == ["invariant 2 is TKH-03, expected TKH-02"]


def test_an_invariant_without_its_test_is_caught() -> None:
    assert tokenharness_doc.holder_problems("## TKH-01 One\n") == ["TKH-01 names no test on its heading"]
    assert tokenharness_doc.holder_problems("## TKH-01 One · held by test/test_a.py\n") == ["TKH-01 names no test on its heading"]


def test_a_reference_to_no_invariant_is_caught(tmp_path: Path) -> None:
    (tmp_path / "market.py").write_text("# TKH-01\n# TKH-07\n")
    assert tokenharness_doc.unknown(DOC, tmp_path) == [f"{tmp_path.name}/ names TKH-07, which docs/TOKENHARNESS.md does not have"]


def test_the_code_naming_only_known_invariants_holds(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text('"""TKH-01, TKH-02"""\n')
    assert tokenharness_doc.unknown(DOC, tmp_path) == []


def test_every_file_of_the_code_is_read(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("# TKH-07\n")
    (tmp_path / "b.py").write_text("# TKH-01\n")
    assert tokenharness_doc.unknown(DOC, tmp_path) == [f"{tmp_path.name}/ names TKH-07, which docs/TOKENHARNESS.md does not have"]
