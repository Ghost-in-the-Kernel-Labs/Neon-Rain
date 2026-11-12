"""scripts/checks/token_score.py: each TODO item scored from facts and placed in a tier; models named only in the
tier map (R-039)."""
from pathlib import Path

import pytest

from scripts import token_score as cli
from scripts.checks import token_score

ROOT = Path(__file__).resolve().parent.parent

TIERS = """# Tiers

| Tier | Model | Most points | Tool calls | Gets |
| --- | --- | --- | --- | --- |
| Small | Claude Haiku | 3 | 40 | a |
| Mid | Claude Sonnet | 1,007 | 120 | b |
| Strong | Claude Opus | - | - | c |

The ruling tier: Claude Fable.
"""

CLAUDE = """# x

| Task | Start here | Contract | Tests |
| --- | --- | --- | --- |
| Alpha beta (the first) | `neonrain/alpha/m.py`, `docs/A.md` | R-001 | `test/test_a.py` |
| Beta | `scripts/fetch/` | | |
| Gamma | `neonrain/zzz.py` | | |

## When X happens, read Y
"""

TODO = """# TODO

## Phase 1

### 1.1 First
Plan: change `neonrain/alpha/m.py` and `scripts/fetch/f.py`; `fetch()` and `a b.py` are not paths.
Check: `test/test_a.py` passes,
and more.

### 1.2 Second
Plan: nothing named.

### 1.3 Third
Plan: Ghost's call on `theGhost.md` and `docs/HARNESS.md`; HAR-09, R-002 and HAR-09 again.
Check: by eye.

### 1.4 Fourth
Plan: `scripts/fetch/g.py`.

## Phase 2
"""


def write(root: Path, files: dict[str, str]) -> Path:
    """Writes each file under root, its folders made; returns root."""
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small repository: the routing table, three items, a tier map, files of known sizes."""
    return write(tmp_path, {"CLAUDE.md": CLAUDE, "TODO.md": TODO, "docs/rules/tiers.md": TIERS, "docs/A.md": "a" * 80_000,
                            "neonrain/alpha/m.py": "m" * 400, "scripts/fetch/f.py": "f" * 40, "scripts/fetch/g.py": "g" * 40,
                            "scripts/fetch/n.md": "n" * 4000, "test/test_a.py": "t" * 40})


def test_the_report_places_each_item(repo: Path) -> None:
    assert token_score.report(repo) == [
        "1.1: small (Claude Haiku, 40 tool calls), 2 points: working set 20,130 tokens (+2), layers neonrain/alpha, scripts (+2), "
        "a mechanical pass line (-2); rows: Alpha beta 20,100; Beta 20; contracts: none; pinned: none",
        "1.2: unplaced (names no file): a mid-tier agent scores it and writes the facts it used",
        "1.3: strong (Claude Opus), 3 points: a contract or a pinned file (+3); waits on Ghost; rows: none; "
        "contracts: HAR-09, R-002; pinned: theGhost.md, docs/HARNESS.md",
        "1.4: small (Claude Haiku, 40 tool calls), 0 points: nothing; rows: Beta 20; contracts: none; pinned: none",
    ]


def test_the_facts_of_an_item(repo: Path) -> None:
    body = token_score.items(TODO)[0][1]
    found = token_score.facts(body, CLAUDE, repo)
    assert found == token_score.Facts(("neonrain/alpha/m.py", "scripts/fetch/f.py", "test/test_a.py"),
                                      (("Alpha beta (the first)", 20_100), ("Beta", 20)), 20_130,
                                      ("neonrain/alpha", "scripts"), (), (), True, False)


def test_items_are_cut_at_the_next_heading() -> None:
    found = token_score.items(TODO)
    assert [item for item, _ in found] == ["1.1", "1.2", "1.3", "1.4"]
    assert found[1][1] == "### 1.2 Second\nPlan: nothing named.\n\n"
    assert found[0][1].startswith("### 1.1 First\n") and found[0][1].endswith("and more.\n\n")


def test_the_last_item_runs_to_the_end() -> None:
    assert token_score.items("### 1.1 A\nbody") == [("1.1", "### 1.1 A\nbody")]


def test_the_tiers_are_read_from_the_map() -> None:
    assert token_score.tiers(TIERS) == [token_score.Tier("small", "Claude Haiku", 3, 40),
                                        token_score.Tier("mid", "Claude Sonnet", 1007, 120),
                                        token_score.Tier("strong", "Claude Opus", None, None)]
    assert token_score.tiers("| Other | table |\n| --- | --- |\n| a | b |\n") == []


def test_the_projects_tier_map() -> None:
    ladder = token_score.tiers((ROOT / "docs/rules/tiers.md").read_text())
    assert [(t.name, t.most_points, t.tool_calls) for t in ladder] == [("small", 3, 40), ("mid", 7, 120), ("strong", None, None)]


@pytest.mark.parametrize(("points", "waits", "tier"), [(0, False, "small"), (3, False, "small"), (4, False, "mid"),
                                                       (1007, False, "mid"), (1008, False, "strong"), (0, True, "strong")])
def test_a_tier_by_its_edges(points: int, waits: bool, tier: str) -> None:
    assert token_score.tier_of(points, waits, token_score.tiers(TIERS)).name == tier


def test_the_points() -> None:
    def make(tokens: int, layers: int, contract: bool, pinned: bool, mechanical: bool, waits: bool) -> token_score.Facts:
        return token_score.Facts((), (), tokens, tuple(f"l{n}" for n in range(layers)), ("R-001",) if contract else (),
                                 ("theGhost.md",) if pinned else (), mechanical, waits)

    assert token_score.score(make(0, 0, False, False, True, False)) == (None, [])
    assert token_score.score(make(0, 0, False, False, False, True)) == (0, [])
    assert token_score.score(make(1, 0, False, False, False, False)) == (0, [])
    assert token_score.score(make(29_999, 1, False, False, False, False)) == (2, ["working set 29,999 tokens (+2)"])
    assert token_score.score(make(9_999, 3, False, True, False, False)) == (
        7, ["layers l0, l1, l2 (+4)", "a contract or a pinned file (+3)"])
    assert token_score.score(make(10_000, 0, True, False, True, False)) == (
        2, ["working set 10,000 tokens (+1)", "a contract or a pinned file (+3)", "a mechanical pass line (-2)"])
    assert token_score.score(make(5, 0, False, False, True, False)) == (0, ["a mechanical pass line (-2)"])


@pytest.mark.parametrize("name", ["scripts/fetch/", "TODO.md", "a.py", "a.json", "a.tsv", "a.toml", "a.lock", "a.sh"])
def test_a_path(name: str) -> None:
    assert token_score.paths(f"x `{name}` y `{name}`") == [name]


@pytest.mark.parametrize("name", ["fetch()", "a b.py", "model=", "features", "a.txt"])
def test_not_a_path(name: str) -> None:
    assert token_score.paths(f"x `{name}` y") == []


@pytest.mark.parametrize(("row", "path", "covered"), [
    ("a/b.py", "a/b.py", True), ("b.py", "a/b.py", True), ("a/", "a/b.py", True), ("a/b.py", "a/", True),
    ("a/c.py", "a/b.py", False), ("a", "a/b.py", False), ("a/b.py", "a", False), ("b/", "a/b.py", False)])
def test_a_row_covers_a_path(row: str, path: str, covered: bool) -> None:
    assert token_score.covers(row, path) is covered


@pytest.mark.parametrize(("path", "found"), [("neonrain/harness/split.py", "neonrain/harness"), ("neonrain/x.py", None),
                                             ("scripts/a.py", "scripts"), ("harness/trials.tsv", "harness"),
                                             ("scripts", None), ("test/test_a.py", None), ("docs/A.md", None)])
def test_a_layer(path: str, found: str | None) -> None:
    assert token_score.layer(path) == found


@pytest.mark.parametrize("pin", ["theGhost.md", "docs/HARNESS.md", "docs/ROADMAP.md", "neonrain/harness/split.py",
                                 "harness/goldens/a.json", "harness/token_goldens/a.json", "test/mirror_har07.py", "test/test_harness_adversarial.py",
                                 "requirements.lock", ".claude/agents/a.md"])
def test_a_pinned_file(tmp_path: Path, pin: str) -> None:
    found = token_score.facts(f"`{pin}`", "", tmp_path)
    assert found.pinned == (pin,)
    assert found.tokens == 0 and found.rows == ()


@pytest.mark.parametrize("contract", ["R-1", "HAR-12", "MOD-04", "AGT-02", "NL-04", "P-07", "D-001"])
def test_a_contract(tmp_path: Path, contract: str) -> None:
    assert token_score.facts(f"see {contract}, J-001, XR-2", "", tmp_path).contracts == (contract,)


@pytest.mark.parametrize("text", ["it waits on Ghost", "it wait on Ghost", "ask Ghost", "asks Ghost", "goes to Ghost",
                                  "Ghost's call", "Ghost decides", "Ghost's word", "Ghost's answer", "Ghost's approval",
                                  "Ghost approves", "Ghost's choice"])
def test_a_wait_on_ghost(tmp_path: Path, text: str) -> None:
    assert token_score.facts(text, "", tmp_path).waits


@pytest.mark.parametrize("text", ["Ghost-Core", "for Ghost to see", "Fable's rulings on open questions"])
def test_not_a_wait(tmp_path: Path, text: str) -> None:
    assert not token_score.facts(text, "", tmp_path).waits


@pytest.mark.parametrize(("check", "mechanical"), [("Check: `test_results` reads it", True), ("Check: `scripts/a.py` runs", True),
                                                   ("Check: `.venv/bin/pytest` passes", True), ("Check: `model=` first", False),
                                                   ("Plan: `test/a.py`\nCheck: by eye", False), ("Check: by eye\nPlan: `test/a.py`", False),
                                                   ("Plan: `test/a.py`", False), ("Check: by eye,\n`test/a.py` too", True)])
def test_a_mechanical_pass_line(tmp_path: Path, check: str, mechanical: bool) -> None:
    assert token_score.facts(check, "", tmp_path).mechanical is mechanical


def test_a_folder_opens_its_python_files(repo: Path) -> None:
    assert token_score.files_of("scripts/fetch/", repo) == [repo / "scripts/fetch/f.py", repo / "scripts/fetch/g.py"]
    assert token_score.files_of("docs/A.md", repo) == [repo / "docs/A.md"]
    assert token_score.files_of("neonrain/zzz.py", repo) == []
    assert token_score.tokens([repo / "test/test_a.py", repo / "test/test_a.py", repo / "scripts/fetch/f.py"]) == 20
    assert token_score.tokens([repo / "neonrain/alpha/m.py"]) == 100


def test_the_routing_rows() -> None:
    assert token_score.routing_rows(CLAUDE) == [
        ("Alpha beta (the first)", ["neonrain/alpha/m.py", "docs/A.md"], ["neonrain/alpha/m.py", "docs/A.md", "test/test_a.py"]),
        ("Beta", ["scripts/fetch/"], ["scripts/fetch/"]), ("Gamma", ["neonrain/zzz.py"], ["neonrain/zzz.py"])]
    assert token_score.routing_rows("| Task | Other |\n| --- | --- |\n| a | b |\n") == []


def test_a_number() -> None:
    assert [token_score.number(c) for c in ["1,200", "40", "", "-"]] == [1200, 40, None, None]


def instructions(root: Path, rule: str, extra: dict[str, str]) -> Path:
    """A repository whose instruction files name no model, but for the given rule text and files."""
    files = {"docs/rules/tiers.md": TIERS, "docs/rules/a.md": rule, "CLAUDE.md": "a pinned Claude Haiku scorer",
             "docs/HANDOFF.md": "the Haiku scorer", "docs/ESCALATIONS.md": "x\n| Date |\nSonnet", "docs/NAVIGATION-LOG.md": "x\n## Entries\nOpus"}
    return write(root, files | extra)


def test_models_only_in_the_map(tmp_path: Path) -> None:
    assert token_score.models(TIERS) == ["Haiku", "Sonnet", "Opus", "Fable"]
    assert token_score.stray_models(instructions(tmp_path, "the mid tier; Opusy", {})) == []


@pytest.mark.parametrize(("path", "text", "name"), [("docs/rules/a.md", "a Fable instance", "Fable"), ("CLAUDE.md", "a Haiku agent", "Haiku"),
                                                    ("docs/HANDOFF.md", "Claude Sonnet", "Sonnet"),
                                                    ("docs/ESCALATIONS.md", "Opus\n| Date |", "Opus"),
                                                    ("docs/NAVIGATION-LOG.md", "Opus\n## Entries\n", "Opus"),
                                                    ("docs/NAVIGATION-LOG.md", "x\n## Entries\nOpus\n## Entries\n", None)])
def test_a_model_named_outside_the_map(tmp_path: Path, path: str, text: str, name: str | None) -> None:
    root = instructions(tmp_path, "", {path: text})
    expected = [f"{path} names {name}: name the tier (docs/rules/tiers.md maps tiers to models, R-039)"] if name else []
    assert token_score.stray_models(root) == expected


def test_two_models_named(tmp_path: Path) -> None:
    root = instructions(tmp_path, "Opus or Sonnet", {})
    assert token_score.stray_models(root) == [
        "docs/rules/a.md names Sonnet, Opus: name the tier (docs/rules/tiers.md maps tiers to models, R-039)"]


def test_the_project_names_tiers_not_models() -> None:
    assert token_score.stray_models(ROOT) == []


def test_the_command(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, {"docs/HANDOFF.md": "", "docs/ESCALATIONS.md": "", "docs/NAVIGATION-LOG.md": ""})
    assert cli.main(repo) == 0
    assert capsys.readouterr().out.splitlines() == token_score.report(repo)
    write(repo, {"docs/HANDOFF.md": "Opus"})
    assert cli.main(repo) == 1
    assert "docs/HANDOFF.md names Opus" in capsys.readouterr().err
