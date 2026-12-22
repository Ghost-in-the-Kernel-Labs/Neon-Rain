"""T-15's real assembly and its one write (scripts/checks/t15_real.py, scripts/t15.py, R-066, Precision 15): the leak
check, the counts, the note, the refusals. Hand-built fixtures; no real data."""
import importlib.util
import json
from datetime import date
from pathlib import Path
from types import ModuleType

import polars as pl
import pytest

from neonrain.actors.aggregates import FEATURES
from neonrain.harness.trials import TrialConflict
from neonrain.tokenharness import scoring
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket
from scripts.checks import launchfetch, t07, t07_real, t08_real, t15, t15_real
from test_t08_real import CREATED, ROOT, index_of
from test_t08_real_assembly import stored
from test_t15 import DAY, SPANS, at, market, rows, universe

__all__ = ["market"]  # the module's fixture
LIVE = {"L1": [100, 3_630, 4_000], "L2": [100, 3_629]}
TOP, BOT = t15.TARGETS


def test_every_input_is_there_at_the_live_cells_only(market: TokenMarket) -> None:
    found = t15_real.inputs_of(market, at({**LIVE, "L2": [100, 3_629, 9_000]}))
    assert found.columns == ["chain", "launch_id", "t", *t15.INPUTS["holders"]] and found.height == 5
    held = t07.features(market, at(LIVE))
    assert found.select(FEATURES).equals(held.select(FEATURES))


def test_a_planted_leak_in_either_kind_of_input_is_named_by_its_cell(market: TokenMarket) -> None:
    found = t15_real.inputs_of(market, at(LIVE))
    assert t15_real.leaks(market, found) == []
    here = (pl.col("launch_id") == "L1") & (pl.col("t") == CREATED + 100)
    for name in ("volume", "new_money"):
        ahead = found.with_columns(pl.when(here).then(pl.col(name) + 1).otherwise(pl.col(name)).alias(name))
        assert t15_real.leaks(market, ahead) == [
            f"T-15: an input of sol:L1 at {CREATED + 100} differs when the market is cut there (a leak)"]
    assert t15_real.leaks(market, ahead.filter(~here), 2) == []


def test_the_counts_are_the_runs_own_grid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(t07, "MIN_CELL_LAUNCHES", 9)  # two of the grid's cells have exactly nine launches
    launches, held = universe()
    held = held.with_columns(pl.when(pl.col("t") > DAY).then(pl.col("new_money")).alias("new_money"))
    found = t15_real.counts(held, launches, SPANS, 2)
    ran = t15.run(held, launches, DAY, SPANS, groups=2, floor=1)
    assert (found["live_cells"], found["launches"], found["folds"]) == (240, 240, ran.folds)
    assert found["grid_cells"] == 2 * ran.folds
    assert found["nulls"] == {n: 12 if n == "new_money" else 0 for n in t15.INPUTS["holders"]}
    assert found["design_cells"] == {n: 108 if n == "new_money" else 120 for n in t15.INPUTS["holders"]}
    keys = t15.split.launch_groups(launches, 2)
    folds = t15.split.folds(0, 20 * DAY, DAY, **SPANS)
    sizes = [t15.split.cell(held, f, DAY, keys, g)[1].height for f in folds for g in (0, 1)]  # one cell a launch
    assert found["least_launches"] == min(sizes) and found["grid_cells_under_floor"] == sizes.count(8) == 1
    assert sizes.count(9) == 2


COUNTED = {"design_cells": {"momentum": 100}, "live_cells": 5}


def given(market: TokenMarket) -> t15_real.Base:
    cells = at(LIVE).with_columns(y_top=pl.lit(1), y_bot=pl.lit(0))
    return t15_real.Base(market, cells, t15.live_rows(cells, t15.activity(market, cells)), 19)


def test_the_assembly_adds_the_holder_inputs_and_refuses_a_leak_or_a_short_input(
        market: TokenMarket, monkeypatch: pytest.MonkeyPatch) -> None:
    base = given(market)
    asked: list = []
    monkeypatch.setattr(t15_real, "counts", lambda rows, launches: asked.append((rows, launches)) or COUNTED)
    report, found = t15_real.assemble(base)
    assert report == {**COUNTED, "incomplete_transfers": 19, "refused": [], "truncation_cells": 5}
    assert found is not None and found.columns == [*base.rows.columns, *FEATURES]
    assert found.drop(FEATURES).equals(base.rows) and asked[0][0] is found and asked[0][1] is market.launches
    monkeypatch.setattr(t15_real, "leaks", lambda market, held: ["a leak"])
    monkeypatch.setattr(t15_real, "counts", lambda rows, launches: {"design_cells": {"age": 99}})
    report, found = t15_real.assemble(base)
    assert found is None and len(report["refused"]) == 2 and report["refused"][1] == "a leak"


def test_the_base_reads_the_stored_windows_or_is_not_ready(tmp_path: Path) -> None:
    windows, _, quote_path, labels_path = stored(tmp_path)
    index = index_of(windows, [0], launchfetch.FILES)
    found = t15_real.base(windows, quote_path, labels_path, index)
    assert found.market.launches["launch_id"].to_list() == ["L1"] and found.incomplete == 0
    assert found.rows.columns == [*scoring.CELL_KEY, *t15.ACTIVITY, "y_turn_top", "y_turn_bot"]
    assert 0 < found.rows.height <= found.cells.height
    with pytest.raises(t08_real.NotReady, match="labelling pass"):
        t15_real.base(windows, quote_path, tmp_path / "none.parquet")
    short = tmp_path / "short.parquet"
    pl.read_parquet(quote_path).head(1).write_parquet(short)
    with pytest.raises(t08_real.NotReady, match="SOL/USD series"):
        t15_real.base(windows, short, labels_path)
    (launchfetch.window_folder(windows, 0) / "swaps.parquet").write_bytes(b"changed")
    with pytest.raises(t08_real.NotReady, match="day_000/swaps.parquet.*index"):
        t15_real.base(windows, quote_path, labels_path, index)


def ran(s: float | None = 0.25) -> t15.Run:
    """Two folds by two groups; ten cells over four launches (three, three, two, two), turn top on two of them."""
    cells = {(f, g): t15.Cell(s, None if s is None else 0.5, 0.1, 0.2, 3, 1) for f in (0, 1) for g in (0, 1)}
    return t15.Run({TOP: cells, BOT: cells}, rows(10, 4, {"y_turn_top": [0, 1, 0, 1] + [0] * 6}), 2, 2)


def test_the_lines_carry_precision_15s_note_in_its_order() -> None:
    first, second = t15_real.lines(ran(), 19)
    assert (first[0], first[1], second[0]) == (TOP, 0.25, BOT) and first[2].groups.mean == 0.25
    assert first[3] == ("folds=2; live_cells=10; launches=4; positive_launches=2; largest_launch_share=0.3000; "
                        "skill_a=0.5000; null_holders=12; equal_labels=4; incomplete_transfers=19")
    metric, mean, spread, note = t15_real.lines(ran(None), 0)[0]
    assert (metric, mean, spread) == (TOP, None, None)
    assert "skill_a=undefined; " in note
    assert note.endswith("incomplete_transfers=0; undefined: no (fold, group) cell defined (Precision 15)")
    assert t15_real.largest_share(rows(10, 4).clear()) == 0.0
    assert t15_real.largest_share(rows(10, 1, {"chain": ["sol"] * 6 + ["avax"] * 4})) == 0.6  # an id is a chain's own


def test_the_lines_are_written_once_and_a_clash_writes_nothing(tmp_path: Path) -> None:
    path, day = tmp_path / "trials.tsv", date(2026, 1, 1)
    assert t15_real.write(path, t15_real.lines(ran(), 19), "abc", day, DAY) == [0, 0]
    before = path.read_bytes()
    text = before.decode().splitlines()
    assert [line.split("\t")[:5] for line in text[1:]] == [["abc", "2026-01-01", "86400", m, "0.25"] for m in (TOP, BOT)]
    with pytest.raises(TrialConflict, match="T-15: numbers differ .*BSS_turn_top.*BSS_turn_bot.*nothing was written"):
        t15_real.write(path, t15_real.lines(ran(0.5), 19), "abc", day, DAY)
    assert path.read_bytes() == before


def test_the_hash_moves_with_the_manifest_and_holds_every_constant(monkeypatch: pytest.MonkeyPatch) -> None:
    first = t15_real.config_hash({"a": "1"})
    assert first == t15_real.config_hash({"a": "1"}) != t15_real.config_hash({"a": "2"})
    asked: list = []
    monkeypatch.setattr(t15_real.trials, "config_hash", lambda **given: asked.append(given) or "h")
    assert t15_real.config_hash({"a": "1"}) == "h"
    assert asked == [{
        "inputs": ["momentum", "prints", "volume", "since", "age", *FEATURES], "model_name": "holders",
        "target": tg.TargetConfig()._asdict(), "split": {"groups": 5, **t08_real.REAL_SPANS}, "data_manifest": {"a": "1"},
        "hyperparameters": {
            "live": 3600, "lookback": 3600, "window": 3600, "penalty": 1.0, "iterations": 50, "tolerance": 1e-10,
            "quantiles": [0.2, 0.4, 0.6, 0.8], "min_edge_cells": 100, "min_cell_launches": 10,
            "targets": ["y_turn_top", "y_turn_bot"], "against": ["momentum", "prints", "volume", "since", "age"]}}]


def test_a_result_says_the_reading_and_what_stands_beside_it() -> None:
    found = t15_real.result(ran(), TOP)
    assert found["reading"] == "undecided" and found["distrust_first"] and found["rate"] == 0.2
    assert found["group_means"] == {0: 0.25, 1: 0.25} and found["largest_launch_share"] == 0.3
    assert (found["skill_a"], found["rel_a"], found["rel_b"]) == (0.5, 0.1, pytest.approx(0.2))
    assert not t15_real.result(ran(0.15), TOP)["distrust_first"]
    none = t15_real.result(ran(None), TOP)
    assert none["skill_a"] is None and not none["distrust_first"]


MANIFEST = {"universe_index": "u", "quote_usd": "q", "launches_labelled": "l"}


def test_the_run_uses_the_harness_defaults_and_the_whole_manifest(market: TokenMarket, tmp_path: Path,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    base, calls = given(market), []
    monkeypatch.setattr(t15, "run", lambda *a: calls.append(a) or ran())
    path = tmp_path / "t.tsv"
    with pytest.raises(ValueError, match="^T-15: missing manifest key quote_usd; missing manifest key launches_labelled$"):
        t15_real.run_once(base.rows, base, {"universe_index": "u"}, path, date(2026, 1, 1))
    assert calls == [] and not path.exists()
    found = t15_real.run_once(base.rows, base, MANIFEST, path, date(2026, 1, 1))
    assert calls[0][0] is base.rows and calls[0][1] is market.launches
    assert calls[0][2:] == (DAY, t08_real.REAL_SPANS)  # no groups or floor given: five, and TKH-21's 10
    assert found["trials_so_far"] == [0, 0] and found[TOP]["reading"] == "undecided" and BOT in found
    whole = {**MANIFEST, "address_labels": t08_real.labels_hash(market.labels)}
    assert list(whole) == list(t07_real.MANIFEST_KEYS)
    lines = path.read_text().splitlines()
    assert lines[1].startswith(t15_real.config_hash(whole)) and lines[1].split("\t")[2] == "86400"
    assert "incomplete_transfers=19" in lines[1]


def cli() -> ModuleType:
    spec = importlib.util.spec_from_file_location("t15_cli", ROOT / "scripts" / "t15.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_command_runs_only_with_every_path_and_a_probe_that_allows_it(
        market: TokenMarket, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    module, made = cli(), []
    monkeypatch.setattr(t15_real, "base", lambda *a: "given")
    monkeypatch.setattr(t15_real, "assemble", lambda base: ({}, "rows"))
    monkeypatch.setattr(t15_real, "run_once", lambda *a: made.append(a) or {})
    for name in ("q", "l", "u"):
        (tmp_path / name).write_text(name)
    (tmp_path / "yes").write_text(json.dumps({"run_allowed": True}))
    (tmp_path / "no").write_text(json.dumps({"run_allowed": False}))
    data = ["real", "--windows", str(tmp_path), "--quote", str(tmp_path / "q"), "--labels", str(tmp_path / "l")]
    index, trials = ["--universe-index", str(tmp_path / "u")], ["--trials", str(tmp_path / "t"), "--day", "2026-01-01"]
    yes = ["--probe", str(tmp_path / "yes")]
    assert module.main(data) == 0 and "not run" in capsys.readouterr().err
    for short in ([*index, *trials], [*index, *yes], [*yes, *trials], [*index, *trials, "--probe", str(tmp_path / "no")]):
        assert module.main([*data, "--run", *short]) == 2
    assert made == []
    assert module.main([*data, "--run", *index, *trials, *yes]) == 0
    hashes = {k: t08_real.sha256(tmp_path / f) for k, f in zip(MANIFEST, "uql")}
    assert made == [("rows", "given", hashes, tmp_path / "t", date(2026, 1, 1))]
    monkeypatch.setattr(t15_real, "assemble", lambda base: ({"refused": ["x"]}, None))
    assert module.main([*data, "--run", *index, *trials, *yes]) == 1 and len(made) == 1


def test_the_probe_command_hands_the_live_rows_and_writes_every_seed(
        market: TokenMarket, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    module, base, asked = cli(), given(market), []
    monkeypatch.setattr(t15_real, "base", lambda *a: base)
    monkeypatch.setattr(module.t15_probe, "probe", lambda *a: asked.append(a) or {"passes": True, "seeds": [1]})
    out = tmp_path / "out.json"
    assert module.main(["probe", "--windows", "w", "--quote", "q", "--labels", "l", "--out", str(out)]) == 0
    assert asked[0][0] is base.rows and asked[0][1] is market.launches and asked[0][2:] == (DAY, t08_real.REAL_SPANS)
    assert json.loads(out.read_text())["seeds"] == [1] and json.loads(capsys.readouterr().out) == {"passes": True}
