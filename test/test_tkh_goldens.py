"""TKH-28 (TODO 9.7): the token harness's goldens, what writes and checks them, and what catches a harness change that
moves one. The writing and checking are tried on small invented files in tmp_path; the harness on the synthetic token
market of goldens.CONFIG (seed GOLDENS_SEED) is computed once for the module (3 s) and compared with
`harness/token_goldens/` when that directory is written. The equity goldens are test_golden_files.py's."""
import json
from pathlib import Path

import polars as pl
import pytest

from neonrain.tokenharness import goldens, scoring, trials
from neonrain.tokenharness.scoring import Frames

GHOST = (
    "### R-002: One\n- **Status:** in force\n\n"
    "### R-003: Two\n- **Status:** proposed\n\n"
    "### R-020: Four\n- **Status:** in force\n"
)
FILES = {"a.json": '{"x": 1}\n', "b.json": '{"y": 2}\n'}
COMPUTED: dict[str, dict[str, str]] = {}


@pytest.fixture
def computed() -> dict[str, str]:
    """The goldens of goldens.CONFIG, computed once for the module."""
    if "market" not in COMPUTED:
        COMPUTED["market"] = goldens.compute()
    return COMPUTED["market"]


@pytest.fixture
def root() -> Path:
    return Path(__file__).resolve().parent.parent


# --- Writing: the freeze, a change, a decision in force ---------------------------------------------------------------


def test_the_first_write_is_the_freeze_and_the_index_keeps_hash_and_step(tmp_path: Path) -> None:
    assert goldens.write(tmp_path, FILES, GHOST) == ["a.json", "b.json"]
    index = json.loads((tmp_path / "index.json").read_text())
    assert index["harness_version"] == trials.HARNESS_VERSION
    assert index["files"]["a.json"] == {"sha256": goldens.sha256(FILES["a.json"]), "changed_by": "9.7"}
    assert (tmp_path / "a.json").read_text() == FILES["a.json"]
    assert goldens.check(tmp_path, FILES, GHOST) == []


def test_a_second_write_of_the_same_text_changes_nothing(tmp_path: Path) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    before = (tmp_path / "index.json").read_text()
    assert goldens.write(tmp_path, FILES, GHOST) == []
    assert (tmp_path / "index.json").read_text() == before


def test_a_change_without_a_decision_is_refused_and_nothing_is_written(tmp_path: Path) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    with pytest.raises(goldens.GoldenChange, match=r"a\.json would change"):
        goldens.write(tmp_path, FILES | {"a.json": "new\n"}, GHOST)
    with pytest.raises(goldens.GoldenChange, match=r"b\.json would change"):
        goldens.write(tmp_path, {"a.json": FILES["a.json"]}, GHOST)
    assert (tmp_path / "a.json").read_text() == FILES["a.json"] and (tmp_path / "b.json").is_file()


@pytest.mark.parametrize("decision", ["R-003", "R-099", "nope"])
def test_a_decision_not_in_force_is_refused(tmp_path: Path, decision: str) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    with pytest.raises(goldens.GoldenChange, match="not an entry in force"):
        goldens.write(tmp_path, FILES | {"a.json": "new\n"}, GHOST, decision)


def test_a_change_under_a_decision_keeps_the_decision_and_leaves_the_other_golden_at_its_step(tmp_path: Path) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    assert goldens.write(tmp_path, FILES | {"a.json": "new\n"}, GHOST, "R-020") == ["a.json"]
    by = {name: entry["changed_by"] for name, entry in goldens.recorded(tmp_path).items()}
    assert by == {"a.json": "R-020", "b.json": "9.7"}


def test_a_removed_golden_under_a_decision_is_deleted(tmp_path: Path) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    assert goldens.write(tmp_path, {"a.json": FILES["a.json"]}, GHOST, "R-020") == ["b.json"]
    assert not (tmp_path / "b.json").exists() and sorted(goldens.recorded(tmp_path)) == ["a.json"]


# --- Checking: every way the directory and the harness disagree -------------------------------------------------------


def test_a_missing_directory_and_a_missing_golden_are_caught(tmp_path: Path) -> None:
    assert goldens.check(tmp_path / "none", FILES, GHOST) == [
        "index.json is missing from none/ (TKH-28)", "a.json is missing from none/ (TKH-28)",
        "b.json is missing from none/ (TKH-28)"]
    goldens.write(tmp_path, FILES, GHOST)
    (tmp_path / "b.json").unlink()
    assert goldens.check(tmp_path, FILES, GHOST) == [f"b.json is missing from {tmp_path.name}/ (TKH-28)"]


def test_a_number_that_moved_names_its_golden_and_its_first_line(tmp_path: Path) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    assert goldens.check(tmp_path, FILES | {"a.json": '{"x": 2}\n'}, GHOST) == [
        'a.json differs from the harness\'s output, line 1: golden "{"x": 1}", harness "{"x": 2}" (TKH-28, R-002)']


def test_a_golden_edited_by_hand_is_caught_even_when_the_harness_agrees_with_the_edit(tmp_path: Path) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    (tmp_path / "a.json").write_text("edited\n")
    assert goldens.check(tmp_path, FILES | {"a.json": "edited\n"}, GHOST) == [
        "a.json was edited by hand: its hash is not the index's"]


def test_an_unindexed_golden_and_an_index_entry_the_harness_does_not_give_are_caught(tmp_path: Path) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    (tmp_path / "c.json").write_text("c\n")
    assert goldens.check(tmp_path, FILES | {"c.json": "c\n"}, GHOST) == ["c.json is not in index.json"]
    assert goldens.check(tmp_path, {"a.json": FILES["a.json"]}, GHOST) == [
        "b.json is in index.json and is no golden of the harness"]


def test_a_change_under_a_decision_no_longer_in_force_is_caught(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(trials, "HARNESS_VERSION", "2")
    goldens.write(tmp_path, FILES, GHOST)
    goldens.write(tmp_path, FILES | {"a.json": "new\n"}, GHOST, "R-020")
    proposed = GHOST.replace("R-020: Four\n- **Status:** in force", "R-020: Four\n- **Status:** proposed")
    assert goldens.check(tmp_path, FILES | {"a.json": "new\n"}, proposed) == [
        "a.json was changed by R-020, which is not in force in theGhost.md"]


def test_a_change_under_a_decision_needs_a_raised_harness_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    goldens.write(tmp_path, FILES | {"a.json": "new\n"}, GHOST, "R-020")
    files = FILES | {"a.json": "new\n"}
    version = trials.HARNESS_VERSION
    assert goldens.check(tmp_path, files, GHOST) == [
        f"a.json changed under a decision, and harness_version is still {version} (TKH-22, TKH-28)"]
    monkeypatch.setattr(trials, "HARNESS_VERSION", "2")
    goldens.write(tmp_path, files | {"b.json": "newer\n"}, GHOST, "R-020")
    assert goldens.check(tmp_path, files | {"b.json": "newer\n"}, GHOST) == []


def test_goldens_of_another_harness_version_are_caught(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    goldens.write(tmp_path, FILES, GHOST)
    version = trials.HARNESS_VERSION
    monkeypatch.setattr(trials, "HARNESS_VERSION", "2")
    assert goldens.check(tmp_path, FILES, GHOST) == [f"index.json is for harness version {version}"]


# --- The model: climatology and the hand rule -------------------------------------------------------------------------


def test_the_hand_rule_doubles_a_cell_within_a_day_of_creation_halves_the_rest_and_never_passes_one() -> None:
    cells = pl.DataFrame({"t": [100, 86_499, 86_500, 500_000], "created": [0, 100, 100, 0]})
    assert goldens.hand_rule(cells, 0.25) == [0.5, 0.5, 0.125, 0.125]
    assert goldens.hand_rule(cells, 0.75) == [1.0, 1.0, 0.375, 0.375]


def test_the_model_hands_the_climatology_for_every_part_but_the_top_now_rate() -> None:
    def frames(rows: int) -> Frames:
        cells = pl.DataFrame({"chain": ["c"] * rows, "launch_id": [str(i) for i in range(rows)],
                              "t": [10 * i for i in range(rows)], "created": [0] * rows,
                              "y_top": [i % 2 for i in range(rows)], "y_bot": [1] * rows, "j_star": [i % 3 for i in range(rows)],
                              "k_star": [0] * rows, "S_top": [[0.5, None, None, None]] * rows,
                              "S_bot": [[0.5, None, None, None]] * rows, "rugged_in_window": [False] * rows})
        holders = cells.select("chain", "launch_id", "t").with_columns(
            pl.Series("holder_id", ["h"] * rows), pl.Series("y_h", [i % 2 for i in range(rows)]),
            pl.lit(False).alias("rugged_in_window"))
        return Frames(cells, holders)

    train, test = frames(8), frames(4)
    clim = scoring.climatology(train, 3)
    made = goldens.model(test, train, 3)
    assert made.cells["p_top_now"].to_list() == [min(clim.p_top * 2, 1.0)] * 4  # every test t is within a day of created
    assert made.cells["p_bot_now"].to_list() == [clim.p_bot] * 4
    assert made.cells["top_dist"].to_list() == [clim.top] * 4
    assert made.holders["p_sell"].to_list() == [clim.p_sell] * 4
    scoring.check_model(made, test, 3)  # the harness accepts what the model hands


# --- The harness on the synthetic token market ------------------------------------------------------------------------


def test_the_goldens_are_five_files_of_canonical_text(computed: dict[str, str]) -> None:
    assert sorted(computed) == ["token_cells.json", "token_config_hash.json", "token_dispersion.json",
                                "token_labels.json", "token_splits.json"]
    for text in computed.values():
        assert text.endswith("}\n") or text.endswith("]\n")
        assert goldens.dumped(json.loads(text)) == text  # sorted keys, one space, 12 digits: the text is canonical


def test_two_generations_are_identical(computed: dict[str, str]) -> None:
    assert goldens.compute() == computed


def test_the_numbers_are_defined_and_the_grid_is_two_folds_by_five_groups(computed: dict[str, str]) -> None:
    cells = json.loads(computed["token_cells.json"])
    assert [(c["fold"], c["group"]) for c in cells] == [(f, g) for f in range(2) for g in range(5)]
    assert all(c["train_cells"] > c["test_cells"] >= 0 for c in cells)
    top = json.loads(computed["token_dispersion.json"])["BSS_top_now"]
    assert top["folds"]["count"] == 2 and top["groups"]["count"] >= 2  # not every cell undefined (min_launches 3)
    config = json.loads(computed["token_config_hash.json"])
    assert config["harness_version"] == trials.HARNESS_VERSION and len(config["hash"]) == 16
    assert config["config"]["split"]["seed"] == 5 and config["config"]["model"]["name"] == "hand-rule"


@pytest.mark.slow  # runs the whole harness on the golden market (3 s): before a push, not in the fast loop
def test_the_goldens_of_the_repository_are_the_harnesss_output(root: Path, computed: dict[str, str]) -> None:
    directory = root / "harness" / "token_goldens"
    if not (directory / goldens.INDEX).is_file():
        pytest.xfail("harness/token_goldens/ is not written: the freeze waits on harness_version 1 (TKH-22)")
    assert goldens.check(directory, computed, (root / "theGhost.md").read_text()) == []


def named(found: list[str]) -> list[str]:
    """The golden each line of check names."""
    return [line.split(" differs")[0] for line in found]


@pytest.mark.slow  # runs the whole harness on the golden market (3 s each)
def test_a_broken_score_is_caught_in_the_cells_and_their_dispersion(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, computed: dict[str, str]) -> None:
    goldens.write(tmp_path, computed, GHOST)
    monkeypatch.setattr(scoring, "brier", lambda p, y: 0.25)
    assert named(goldens.check(tmp_path, goldens.compute(), GHOST)) == ["token_cells.json", "token_dispersion.json"]


@pytest.mark.slow
def test_a_changed_hand_rule_is_caught_in_the_cells_and_their_dispersion(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, computed: dict[str, str]) -> None:
    goldens.write(tmp_path, computed, GHOST)
    monkeypatch.setitem(goldens.RULE, "old_factor", 0.75)
    found = named(goldens.check(tmp_path, goldens.compute(), GHOST))
    assert found == ["token_cells.json", "token_config_hash.json", "token_dispersion.json"]


@pytest.mark.slow
def test_a_changed_group_seed_is_caught_in_the_splits(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, computed: dict[str, str]) -> None:
    goldens.write(tmp_path, computed, GHOST)
    monkeypatch.setattr(goldens, "GROUP_SEED", 0)
    assert "token_splits.json" in named(goldens.check(tmp_path, goldens.compute(), GHOST))


@pytest.mark.slow
def test_a_changed_label_rule_is_caught_in_the_labels(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, computed: dict[str, str]) -> None:
    goldens.write(tmp_path, computed, GHOST)
    monkeypatch.setattr(goldens, "TARGET", goldens.TARGET._replace(epsilon=0.10))
    assert "token_labels.json" in named(goldens.check(tmp_path, goldens.compute(), GHOST))
