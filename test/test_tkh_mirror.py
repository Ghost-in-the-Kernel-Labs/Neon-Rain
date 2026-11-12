"""TKH-27: on the synthetic market's goldens seed, the harness and the blind mirror (test/mirror_tkh.py, written from
docs/TOKENHARNESS.md alone, never edited) agree on the price path, the grid and its counts, every label of TKH-08 to
TKH-11 and every score of TKH-17 to TKH-21: integers exactly, floats within a relative 1e−12.

The frames go to the mirror as lists of dicts (its inputs). The mirror's grid takes one observed_until, so it is
called once per launch with the launch's own (TKH-03). Scores are compared on every (fold, group) cell of the default
grid with `min_launches` = 1 on both sides, so that no metric is left undefined by the floor."""
import functools
import math
from collections import Counter

import mirror_tkh as mirror
import polars as pl
import pytest

from neonrain.tokenharness import price as px
from neonrain.tokenharness import scoring, split
from neonrain.tokenharness import synthetic as sy
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket
from neonrain.tokenharness.scoring import Frames

J = tg.last_bin(tg.DEFAULTS)
H = tg.DEFAULTS.H
RELATIVE = 1e-12
CELL = ("chain", "launch_id", "t")
RUGGED = (sy.TokenMarketConfig().rugged, 0.15)  # the goldens config, and the earlier generator's share of rugs
pytestmark = pytest.mark.parametrize("rugged", [RUGGED[0], pytest.param(RUGGED[1], marks=pytest.mark.slow)])


@functools.cache
def harness(rugged: float) -> tuple[TokenMarket, tg.Labels]:
    market, _ = sy.build(sy.TokenMarketConfig(rugged=rugged), sy.GOLDENS_SEED)
    return market, tg.labels(market)


@functools.cache
def mirrored(rugged: float) -> tuple[list[tuple], Counter, list[dict], list[dict], dict]:
    """The mirror's grid, counts, cell frame and holder frame, and its price output."""
    m, _ = harness(rugged)
    launches, venues, swaps = m.launches.to_dicts(), m.venues.to_dicts(), m.swaps.to_dicts()
    quotes = m.quote_usd.to_dicts()
    priced = mirror.mirror_price(launches, venues, swaps, quotes, 20.0)
    cells: list[tuple] = []
    counts: Counter = Counter()
    for launch in sorted(launches, key=lambda row: (row["chain"], row["launch_id"])):
        found = mirror.mirror_grid([launch], priced, launch["observed_until"])
        cells += found["cells"]
        counts.update(found["counts"])
    frame, holders = mirror.mirror_labels(launches, venues, swaps, m.transfers.to_dicts(), m.labels.to_dicts(),
                                          quotes, cells, None, priced)
    return cells, counts, frame, holders, priced


def close(a: object, b: object) -> bool:
    """Integers (and booleans, None) exactly; floats within a relative 1e−12; lists entry by entry."""
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, float):
        return a == b or abs(a - b) <= RELATIVE * max(abs(a), abs(b))
    return a == b and type(a) is type(b)


def test_the_price_paths_agree(rugged: float) -> None:
    m, _ = harness(rugged)
    paths = mirrored(rugged)[4]["paths"]
    for launch in px.launches(m):
        times, prices = px.qualifying(launch)
        theirs = paths[f"{launch.chain}:{launch.launch_id}"]
        assert times == theirs["times"] and close(prices, theirs["prices"])
        for s in range(launch.created, launch.observed_until + 1, 1800):
            assert close(px.price_at(launch, s), mirror.mirror_price_at(theirs, s)), (launch.launch_id, s)


def test_the_grid_and_its_counts_agree(rugged: float) -> None:
    _, labels = harness(rugged)
    cells, counts, frame, holders, _ = mirrored(rugged)
    assert labels.cells.select(CELL).rows() == cells
    for name in ("dropped_no_price", "dropped_no_quote", "died_in_window", "rugged_in_window"):
        assert labels.counts[name] == counts[name], name
    assert labels.counts["dropped_no_holders"] == sum(row["no_holders"] for row in frame)
    assert labels.counts["dropped_dust_holders"] == sum(row["dropped_dust_holders"] for row in frame)
    assert labels.counts["sales_unpriced"] == sum(row["sales_unpriced"] for row in frame)
    assert labels.holders.height == len(holders)


def test_every_cell_label_agrees(rugged: float) -> None:
    _, labels = harness(rugged)
    frame = mirrored(rugged)[2]
    columns = ["y_top", "y_bot", "j_star", "k_star", "S_top", "S_bot", "rugged_in_window"]
    for ours, theirs in zip(labels.cells.iter_rows(named=True), frame):
        assert all(close(ours[c], theirs[c]) for c in [*CELL, "created", *columns]), (ours["launch_id"], ours["t"])


def test_every_holder_label_agrees(rugged: float) -> None:
    _, labels = harness(rugged)
    theirs = sorted(mirrored(rugged)[3], key=lambda r: (r["chain"], r["launch_id"], r["t"], r["holder_id"]))
    keys = ["chain", "launch_id", "t", "holder_id", "y_h", "rugged_in_window"]
    assert labels.holders.select(keys).rows() == [tuple(row[k] for k in keys) for row in theirs]


def vector(decay: float) -> list[float]:
    """A fixed level distribution: geometric over the bins, normalized, every entry above 0."""
    raw = [decay ** min(j, 60) + 1e-6 for j in range(J + 1)]
    return [x / math.fsum(raw) for x in raw]


def rule(cell: dict) -> dict:
    """The fixed hand rule both sides score: top now likelier on an older cell, fixed vectors."""
    old = cell["t"] - cell["created"] >= 6 * 3600
    return {"p_top_now": 0.9 if old else 0.3, "p_bot_now": 0.85 if old else 0.6, "top_dist": vector(0.5),
            "bot_dist": vector(0.7), "sell_top": [0.01] * (J + 1), "sell_bot": [0.02] * (J + 1)}


def p_sell(row: dict) -> float:
    return 0.05 if row["t"] // 3600 % 2 else 0.3


def model(test: Frames) -> Frames:
    """The rule as the frames a model hands the harness (TKH-16)."""
    vectors = pl.List(pl.Float64)
    cells = [{**{k: row[k] for k in CELL}, **rule(row)} for row in test.cells.iter_rows(named=True)]
    schema = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, "p_top_now": pl.Float64,
              "p_bot_now": pl.Float64, "top_dist": vectors, "bot_dist": vectors, "sell_top": vectors, "sell_bot": vectors}
    holders = test.holders.select(*CELL, "holder_id").with_columns(
        pl.when(pl.col("t") // 3600 % 2 == 1).then(0.05).otherwise(0.3).alias("p_sell"))
    return Frames(pl.DataFrame(cells, schema=schema), holders)


def pick(rows: dict, frame: pl.DataFrame, key: list[str]) -> list[dict]:
    """The mirror's rows for the keys of a harness frame, in the frame's order."""
    return [rows[k] for k in frame.select(key).rows()]


@functools.cache
def score_pairs(rugged: float) -> list[tuple[int, int, str, float | None, float | None]]:
    """(fold, group, metric, harness, mirror) for every metric of every grid cell of the default grid."""
    m, labels = harness(rugged)
    _, _, frame, holders, _ = mirrored(rugged)
    by_cell = {tuple(row[k] for k in CELL): row for row in frame}
    holder_key = [*CELL, "holder_id"]
    by_holder = {tuple(row[k] for k in holder_key): row for row in holders}
    groups = split.launch_groups(m.launches)
    pairs = []
    for fold in split.folds(split.first_created(m.launches), split.last_observed(m.launches), H):
        for group in range(split.GROUPS):
            train = Frames(*(split.cell(f, fold, H, groups, group)[0] for f in (labels.cells, labels.holders)))
            test = Frames(*(split.cell(f, fold, H, groups, group)[1] for f in (labels.cells, labels.holders)))
            ours = scoring.scores(test, model(test), train, J, min_launches=1)
            test_cells = [{**row, **rule(row)} for row in pick(by_cell, test.cells, list(CELL))]
            test_holders = [{**row, "p_sell": p_sell(row)} for row in pick(by_holder, test.holders, holder_key)]
            theirs = mirror.mirror_scores(test_cells, test_holders, pick(by_cell, train.cells, list(CELL)),
                                          pick(by_holder, train.holders, holder_key), J, min_launches=1)
            pairs += [(fold.number, group, name, ours[name], theirs[name]) for name in scoring.METRICS]
    return pairs


# At 9.6's first round, with plain float sums in scoring.py, RPSS_bot_dist differed from the mirror by a relative
# 1.2e−12 on this seed at rugged = 0.15 (the skill's ratio amplified ~1e−13 of rounding in ~10⁵ squared terms).
# Every sum of a score is now math.fsum (the coordinator's summation rule); both configs are held here.
def test_every_score_agrees_on_every_grid_cell(rugged: float) -> None:
    pairs = score_pairs(rugged)
    assert [p for p in pairs if not close(p[3], p[4])] == []
    assert sum(p[3] is not None for p in pairs) > 100
