"""Fast pins of T-07's run path (R-054; J-178): `t07.run`, `grid_cell`, `answer`, and `t07_lines`, on T-08's small synthetic
market (test/t08_small.py) with made-up inputs, nulls among them; about 2 s. The inputs' own code is held in
test/test_t07_places.py, the real setup's numbers in test/test_t07_synthetic.py (slow). A regression pin, not evidence:
a pin that moves is a change to the run's output, explained in the commit that moves it."""
import hashlib
from pathlib import Path

import polars as pl
import pytest
from t08_small import DAY, GROUPS, SPANS, digest

from neonrain.harness.trials import check_file
from neonrain.tokenharness import scoring, split
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket
from scripts.checks import t07, t07_lines
from scripts.checks import t08_synthetic as ts

PINS = {"run": "be580c8bdf21ad0a", "lines": "0a31161b175ecab5", "file": "bd75e740e25d8dbc"}
HASHES = ("f693e1ddb442b460", "6ee5b42ab480c7c2")
CONFIG = ts.SYNTHETIC_TARGET
MANIFEST = {"synthetic": "pins"}


@pytest.fixture(scope="module")
def small() -> tuple[TokenMarket, tg.Labels]:
    market = ts.synthetic(0, warmup_days=8).market
    return market, tg.labels(market, CONFIG)


@pytest.fixture(scope="module")
def ran(small: tuple[TokenMarket, tg.Labels]) -> tuple[pl.DataFrame, t07.Run]:
    """The labels' cells and the run on inputs that are plain functions of the cell: `new_money` tells the top label
    (so (b) differs from (a)), `momentum` is null at each 50th cell and `cost_distance` at each 40th."""
    market, labels = small
    n = pl.int_range(pl.len())
    inputs = labels.cells.select(
        *scoring.CELL_KEY, momentum=pl.when(n % 50 != 0).then((n % 11).cast(pl.Float64)),
        supply_in_profit=(n % 7).cast(pl.Float64), cost_distance=pl.when(n % 40 != 0).then((n % 13).cast(pl.Float64)),
        holder_concentration=(n % 17).cast(pl.Float64), new_money=(n % 3 + 2 * pl.col("y_top")).cast(pl.Float64),
        unknown_basis_share=(n % 5).cast(pl.Float64))
    return labels.cells, t07.run(market, labels, inputs, CONFIG, SPANS, GROUPS, t07.SYNTHETIC_CELL_LAUNCHES)


def test_the_run_is_as_pinned(ran: tuple[pl.DataFrame, t07.Run]) -> None:
    cells, found = ran
    assert found.folds == 2 and set(found.statistic) == {(f, g) for f in range(2) for g in range(GROUPS)}
    assert all(v["BSS_top_agg"] > 0.2 and abs(v["BSS_bot_agg"]) < 0.2 for v in found.statistic.values())
    assert found.nulls["null_momentum"] > 0 and found.nulls["null_aggregate"] > 0 and found.floor == 2
    assert found.tested.cells.columns == cells.columns  # no input reaches the harness's frames
    assert digest(found) == PINS["run"]


def test_the_lines_the_hashes_and_the_file_are_as_pinned(ran: tuple[pl.DataFrame, t07.Run], tmp_path: Path) -> None:
    _, found = ran
    built = t07_lines.lines(found, CONFIG.H)
    assert digest(built) == PINS["lines"]
    runs = t07_lines.hashes(CONFIG, SPANS, GROUPS, MANIFEST, found.floor)
    assert runs == HASHES
    path = tmp_path / "trials.tsv"
    t07_lines.write(path, found, day=DAY, horizon=CONFIG.H, runs=runs)
    check_file(path.read_text())
    assert hashlib.sha256(path.read_bytes()).hexdigest()[:16] == PINS["file"]


def test_the_floor_given_reaches_every_statistic(small: tuple[TokenMarket, tg.Labels], ran: tuple[pl.DataFrame, t07.Run],
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    (market, labels), (_, found) = small, ran
    train, test = found.tested, found.tested
    rows = test.cells.with_columns([(pl.col("t") % 5).cast(pl.Float64).alias(n) for n in t07.INPUTS["aggregate"]])
    edges, last = {n: [0.5, 1.5, 2.5, 3.5] for n in t07.INPUTS["aggregate"]}, tg.last_bin(CONFIG)
    launches = scoring.launches_in(test.cells)
    for floor, defined in ((launches, True), (launches + 1, False)):
        grid, _ = t07.grid_cell(train, test, (rows, rows), edges, last, floor)
        assert [v is not None for v in grid[2].values()] == [defined] * 2
    floors: list = []
    monkeypatch.setattr(t07, "edges_of", lambda *a: {})
    monkeypatch.setattr(t07, "grid_cell", lambda *a: floors.append(a[5:]) or ([{}, {}, {}], dict.fromkeys(found.nulls, 0)))
    t07.run(market, labels, labels.cells.select(*scoring.CELL_KEY), CONFIG, SPANS, GROUPS, 77)
    assert floors and set(floors) == {(77,)}


def test_an_undefined_grid_says_so_on_each_line(ran: tuple[pl.DataFrame, t07.Run], tmp_path: Path) -> None:
    _, found = ran
    metric = scoring.METRICS[0]
    blank = {c: {**v, metric: None} for c, v in found.momentum.items()}
    built = t07_lines.lines(found._replace(momentum=blank), CONFIG.H)
    reason = "no (fold, group) cell defined (TKH-21)"
    assert built.reasons == {metric: reason}
    line = next(line for line in built.momentum if line[0] == metric)
    assert line[1] is None and line[3].endswith(f"undefined: {reason}")
    path = tmp_path / "trials.tsv"
    t07_lines.write(path, found._replace(momentum=blank), day=DAY, horizon=CONFIG.H, runs=("a" * 16, "b" * 16))
    assert sum(reason in line for line in path.read_text().splitlines()) == 1


def test_the_real_run_s_defaults_are_the_frozen_grid(ran: tuple[pl.DataFrame, t07.Run]) -> None:
    import inspect
    given = inspect.signature(t07.run).parameters
    assert (given["groups"].default, given["floor"].default) == (split.GROUPS, 10) == (5, 10)


def test_an_answer_with_no_row_keeps_its_columns_types(ran: tuple[pl.DataFrame, t07.Run]) -> None:
    tested = ran[1].tested
    clim = scoring.climatology(tested, tg.last_bin(CONFIG))
    given = t07.answer(scoring.Frames(tested.cells.clear(), tested.holders.clear()), clim, {}, {})
    vectors = dict.fromkeys(("top_dist", "bot_dist", "sell_top", "sell_bot"), pl.List(pl.Float64))
    assert dict(list(given.cells.schema.items())[3:]) == {"p_top_now": pl.Float64, "p_bot_now": pl.Float64, **vectors}
    assert given.holders.schema["p_sell"] == pl.Float64
