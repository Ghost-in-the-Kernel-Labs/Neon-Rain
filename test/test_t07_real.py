"""T-07's real assembly (scripts/checks/t07_real.py, R-054): the truncation check catches a planted leak, the counts
on a hand-made grid, the dry report on stored windows, the manifest's four keys, and the one write. No real data."""
import importlib.util
from datetime import date
from pathlib import Path
from types import ModuleType, SimpleNamespace

import polars as pl
import pytest

from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import SWAPS, TokenMarket
from scripts.checks import launchfetch, t07, t07_lines, t07_real, t08_real
from test_t08_real import CREATED, ROOT, UNTIL, frames, index_of, quote
from test_t08_real_assembly import stored

FOUR = ("universe_index", "quote_usd", "launches_labelled", "address_labels")


def buy(launch: str, who: str, time: int, price: float) -> tuple:
    return ("sol", launch, time, time, 0, who, "buy", 100.0, 100.0 * price, f"{launch}-curve")


@pytest.fixture(scope="module")
def market() -> TokenMarket:
    """Two launches with buys at rising prices, hours apart; L2 ends after its buys."""
    plain = frames()
    launches = plain.launches.with_columns(end=pl.Series([None, CREATED + 20_000], dtype=pl.Int64),
                                           end_kind=pl.Series(["alive", "dead"]))
    rows = [buy(ln, f"h{k}", CREATED + 30 + 4_000 * k, 1.0 + k) for ln in ("L1", "L2") for k in range(4)]
    return TokenMarket(launches, plain.venues, pl.DataFrame(rows, schema=SWAPS, orient="row"),
                       plain.transfers.clear(), plain.labels, quote(), UNTIL)


CELLS = pl.DataFrame([("sol", ln, CREATED + s) for ln in ("L1", "L2") for s in (60, 5_000, 9_000, 25_000)],
                     schema={"chain": pl.String, "launch_id": pl.String, "t": pl.Int64}, orient="row")


def test_inputs_rebuilt_from_a_launch_alone_cut_at_its_cell_are_the_same(market: TokenMarket) -> None:
    found = t07.features(market, CELLS)
    assert found["momentum"].null_count() == 0 and found.height == 8
    assert t07_real.leaks(market, found, CELLS) == []


def test_a_planted_leak_is_named_by_its_cell(market: TokenMarket) -> None:
    found = t07.features(market, CELLS)
    here = (pl.col("launch_id") == "L2") & (pl.col("t") == CREATED + 5_000)
    ahead = found.with_columns(pl.when(here).then(pl.col("new_money") + 1).otherwise(pl.col("new_money")).alias(
        "new_money"))
    assert t07_real.leaks(market, ahead, CELLS) == [
        f"T-07: an input of sol:L2 at {CREATED + 5_000} differs when the market is cut there (a leak)"]


def test_the_market_cut_at_a_second_holds_what_was_known_then(market: TokenMarket) -> None:
    at = CREATED + 4_030
    cut = t07_real.truncated(market, at)
    assert cut.launches["end"].to_list() == [None, None]
    assert cut.swaps["time"].max() == at and cut.swaps.height == 4  # an event at the cell's second is known
    assert cut.quote_usd["time"].max() <= at
    row = market.quote_usd["time"].min()
    assert t07_real.truncated(market, row).quote_usd["time"].to_list() == [row]  # type: ignore[arg-type]
    for name in ("venues", "swaps", "transfers"):
        assert getattr(cut, name).columns == getattr(market, name).columns
    assert t07_real.truncated(market, CREATED + 20_000).launches["end"].to_list() == [None, CREATED + 20_000]
    assert t07_real.truncated(market, CREATED - 1).launches.height == 0
    later = market._replace(venues=market.venues.with_columns(start=pl.Series([CREATED, at + 1])),
                            transfers=frames().transfers)
    assert t07_real.truncated(later, at).venues["launch_id"].to_list() == ["L1"]
    assert t07_real.truncated(later, CREATED).transfers["time"].to_list() == [CREATED]
    assert t07_real.truncated(later, at + 1).venues.height == 2


def test_one_launchs_market_keeps_its_rows_the_labels_and_the_series(market: TokenMarket) -> None:
    whole = market._replace(transfers=frames().transfers)
    one, two = t07_real.only(whole, ("sol", "L1")), t07_real.only(whole, ("sol", "L2"))
    for part, name in ((one, "L1"), (two, "L2")):
        for frame in (part.launches, part.venues, part.swaps):
            assert frame["launch_id"].unique().to_list() == [name]
        assert part.quote_usd.equals(whole.quote_usd) and part.observed_until == UNTIL
    assert one.transfers.height == 2 and two.transfers.height == 0
    assert t07_real.only(whole, ("eth", "L1")).swaps.height == 0


def test_the_sampled_cells_are_even_in_time_order_with_both_ends() -> None:
    cells = pl.DataFrame([("sol", "L", t) for t in range(10, -1, -1)], schema=CELLS.schema, orient="row")
    assert [k[2] for k in t07_real.spread(cells, 3)] == [0, 5, 10]
    assert [k[2] for k in t07_real.spread(cells, 11)] == list(range(11))
    assert [k[2] for k in t07_real.spread(cells, 50)] == list(range(11))
    assert t07_real.TRUNCATION_CELLS == 200
    tied = pl.DataFrame([("sol", ln, 5) for ln in ("C", "A", "B")], schema=CELLS.schema, orient="row")
    assert [k[1] for k in t07_real.spread(tied, 3)] == ["A", "B", "C"]


def test_with_no_fold_the_counts_are_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(t07_real.split, "folds", lambda *a, **k: [])
    monkeypatch.setattr(t07_real.split, "launch_groups", lambda launches, groups: {})
    rows = pl.DataFrame({"chain": ["sol"], "launch_id": ["x"], "t": [0], **{n: [1.0] for n in t07.INPUTS["aggregate"]}})
    found = t07_real.counts(t07_real.Inputs(SimpleNamespace(launches=frames().launches), None, rows, {}))  # type: ignore[arg-type]
    assert (found["scored_launches"], found["grid_cells"], found["least_launches"]) == (0, 0, 0)


# Worked by hand: H is a day; design and least training two days, steps of two days, two groups. Four launches every half
# day for twelve days, one cell each an hour after its creation; `momentum` null on the first four.
def test_the_counts_are_the_runs_own_grid_and_nulls() -> None:
    day, names, slots = 86_400, t07.INPUTS["aggregate"], [k for k in range(24) for _ in range(4)]
    launches = pl.DataFrame({"chain": ["sol"] * 96, "launch_id": [f"L{k:02d}" for k in range(96)],
                             "created": [k * day // 2 for k in slots]}).with_columns(
                                 observed_until=pl.col("created") + day)
    rows = launches.select("chain", "launch_id", t=pl.col("created") + 3_600).with_columns(
        [pl.lit(1.0).alias(n) for n in names])
    rows = rows.with_columns(pl.when(pl.col("t") > 3_600).then(pl.col("momentum")).alias("momentum"))
    inputs = t07_real.Inputs(SimpleNamespace(launches=launches), None, rows, {})  # type: ignore[arg-type]
    found = t07_real.counts(inputs, {"design": 2 * day, "min_train": 2 * day, "step": 2 * day}, 2)
    assert (found["cells"], found["launches"], found["folds"], found["grid_cells"]) == (96, 96, 4, 8)
    assert found["nulls"] == {n: 4 if n == "momentum" else 0 for n in names}
    assert found["design_cells"] == {n: 12 if n == "momentum" else 16 for n in names}  # t under two days: four slots
    assert 0 < found["least_launches"] <= 8  # 16 launches a fold in two groups


def test_the_counts_score_only_the_grid_cells_at_the_floor(monkeypatch: pytest.MonkeyPatch) -> None:
    parts = [pl.DataFrame({"chain": ["sol"] * n, "launch_id": [f"{g}-{k}" for k in range(n)]}) for g, n in
             enumerate((10, 9))]
    monkeypatch.setattr(t07_real.split, "folds", lambda *a, **k: ["one"])
    monkeypatch.setattr(t07_real.split, "launch_groups", lambda launches, groups: {})
    monkeypatch.setattr(t07_real.split, "cell", lambda rows, fold, horizon, keys, group: (None, parts[group]))
    rows = pl.DataFrame({"chain": ["sol"], "launch_id": ["x"], "t": [0], **{n: [1.0] for n in t07.INPUTS["aggregate"]}})
    inputs = t07_real.Inputs(SimpleNamespace(launches=frames().launches), None, rows, {})  # type: ignore[arg-type]
    found = t07_real.counts(inputs, groups=2)
    assert (found["scored_launches"], found["grid_cells"], found["grid_cells_under_floor"],
            found["least_launches"]) == (10, 2, 1, 9)


def test_an_input_short_of_design_cells_stops_the_run() -> None:
    assert t07_real.short({"design_cells": {"momentum": 100, "new_money": 99}}) == [
        "T-07: new_money has 99 design-slice cells, fewer than 100 (R-054 (2) 1)"]


COUNTED = {"scored_launches": 80, "design_cells": {"momentum": 100}}


def test_the_dry_assembly_reports_and_hands_the_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    windows, _, quote_path, labels_path = stored(tmp_path)
    asked: list = []
    monkeypatch.setattr(t07_real, "counts", lambda given: asked.append(given) or COUNTED)
    monkeypatch.setattr(t07_real, "leaks", lambda *given: asked.append(given) or [])
    report, inputs = t07_real.assemble(windows, quote_path, labels_path, {"a": "1"},
                                       index_of(windows, [0], launchfetch.FILES))
    assert inputs is not None and inputs.market.launches["launch_id"].to_list() == ["L1"]
    assert inputs.manifest == {"a": "1", "address_labels": t08_real.labels_hash(inputs.market.labels)}
    assert asked[0] is inputs and asked[1][0] is inputs.market
    assert asked[1][1] is inputs.features and asked[1][2] is inputs.labels.cells
    assert inputs.features.height == inputs.labels.cells.height
    assert report == {"windows": 1, "all_launches": 2, "refused": [], "incomplete_transfers": 0, "market": COUNTED,
                      "undecided_by_count": False, "truncation_cells": min(200, inputs.labels.cells.height),
                      "contract_swaps": {"swaps": 0, "of": 3, "share": 0.0, "latest_age": None}}
    monkeypatch.setattr(t07_real, "counts", lambda inputs: {**COUNTED, "scored_launches": 79})
    assert t07_real.assemble(windows, quote_path, labels_path, {})[0]["undecided_by_count"]


def test_a_leak_or_a_short_input_refuses_and_hands_no_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    windows, _, quote_path, labels_path = stored(tmp_path)
    monkeypatch.setattr(t07_real, "counts", lambda inputs: {**COUNTED, "design_cells": {"momentum": 1}})
    monkeypatch.setattr(t07_real, "leaks", lambda market, found, cells: ["a leak"])
    report, inputs = t07_real.assemble(windows, quote_path, labels_path, {})
    assert inputs is None and len(report["refused"]) == 2 and report["refused"][1] == "a leak"


def test_missing_labels_or_series_refuse_and_a_changed_window_is_not_ready(tmp_path: Path) -> None:
    windows, _, quote_path, labels_path = stored(tmp_path)
    for path in (None, tmp_path / "none.parquet"):
        report, inputs = t07_real.assemble(windows, quote_path, path, {})
        assert inputs is None and report["refused"] == [t08_real.NO_LABELS]
    report, inputs = t07_real.assemble(windows, tmp_path / "none.parquet", labels_path, {})
    assert inputs is None and report["refused"][0].startswith("the SOL/USD series spans empty")
    index = index_of(windows, [0], launchfetch.FILES)
    (launchfetch.window_folder(windows, 0) / "swaps.parquet").write_bytes(b"changed")
    with pytest.raises(t08_real.NotReady, match="day_000/swaps.parquet.*index"):
        t07_real.assemble(windows, quote_path, labels_path, {}, index)


def test_the_manifest_is_exactly_four_keys_and_the_run_refuses_another(tmp_path: Path) -> None:
    assert t07_real.manifest_problems(list(FOUR)) == []
    assert t07_real.manifest_problems([*FOUR[1:], "quote_usd", "histories_index"]) == [
        "missing manifest key universe_index", "manifest key quote_usd given twice",
        "extra manifest key histories_index"]
    with pytest.raises(ValueError, match="^T-07: missing manifest key universe_index; missing manifest key quote_usd"):
        t07_real.run_once(t07_real.Inputs(None, None, None, {}), tmp_path / "t.tsv", date(2026, 1, 1), 0)  # type: ignore


def test_run_once_hands_the_harness_defaults_and_writes_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list = []
    monkeypatch.setattr(t07, "run", lambda *a, **k: calls.append((a, k)) or "found")
    monkeypatch.setattr(t07_lines, "write", lambda *a, **k: calls.append((a, k)) or [0, 0])
    manifest = dict.fromkeys(FOUR, "h")
    inputs = t07_real.Inputs("m", "l", "f", manifest)  # type: ignore[arg-type]
    assert t07_real.run_once(inputs, tmp_path / "t.tsv", date(2026, 1, 1), 19) == [0, 0]
    config = tg.TargetConfig()
    assert calls == [
        (("m", "l", "f", config, t08_real.REAL_SPANS), {}),  # no floor given: TKH-21's 10 (R-054 (2) 6)
        ((tmp_path / "t.tsv", "found"), {"day": date(2026, 1, 1), "horizon": 86_400, "extra": ("incomplete_transfers=19",),
                                         "runs": t07_lines.hashes(config, t08_real.REAL_SPANS, 5, manifest)})]


def cli() -> ModuleType:
    spec = importlib.util.spec_from_file_location("t07_cli", ROOT / "scripts" / "t07.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_command_runs_only_with_run_a_trials_path_and_the_whole_manifest(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    module, ran = cli(), []
    monkeypatch.setattr(t07_real, "assemble", lambda *a: ({"incomplete_transfers": 19}, "inputs"))
    monkeypatch.setattr(t07_real, "run_once", lambda *a: ran.append(a) or [0])
    for name in ("u", "q", "l"):
        (tmp_path / name).write_text(name)
    paths = ["real", "--windows", str(tmp_path), "--quote", str(tmp_path / "q")]
    whole = [*paths, "--labels", str(tmp_path / "l"), "--universe-index", str(tmp_path / "u")]
    trials = ["--trials", str(tmp_path / "t.tsv"), "--day", "2026-01-01"]
    assert module.main(paths) == 0 and "not run" in capsys.readouterr().err
    assert module.main([*whole, *trials]) == 0 and module.main([*whole, "--run"]) == 2
    assert module.main([*paths, "--run", *trials]) == 2 and ran == []
    assert module.main([*whole, "--run", *trials]) == 0
    assert ran == [("inputs", tmp_path / "t.tsv", date(2026, 1, 1), 19)]
    monkeypatch.setattr(t07_real, "assemble", lambda *a: ({"refused": ["x"]}, None))
    assert module.main([*whole, "--run", *trials]) == 1 and len(ran) == 1
