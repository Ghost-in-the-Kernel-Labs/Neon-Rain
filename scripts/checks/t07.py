"""T-07 (TODO 10.5): do the aggregate features add to crypto momentum on the top and bottom targets? The two models
of docs/RESULTS.md's "T-07", (a) `momentum` and (b) `aggregate`, run through the frozen token harness (R-054,
Precision 13 of docs/TOKENHARNESS.md). `scripts/t07.py` is the CLI; the trials lines are built and written in
`t07_lines`, the power probe in `t07_probe` (the real run imports no synthetic market).

The inputs of a cell: crypto momentum `ln(P_t / P(t − 3600))`, built here from the token harness's price path, and
the five aggregate inputs of `neonrain.actors.aggregates`, whose cells frame is built here from the same path (the
actors module may not read the token harness). Each model is one ridge logistic regression per target on the
indicators of each input's quintile bin, fitted by Newton's method in numpy. No clock is read.
"""
import math
from bisect import bisect_right
from typing import NamedTuple

import numpy as np
import polars as pl

from neonrain.actors import costbasis
from neonrain.actors.aggregates import CELLS, FEATURES, aggregates
from neonrain.harness.market import StampRefused
from neonrain.tokenharness import price as px
from neonrain.tokenharness import scoring, split
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket

# Decision: R-054 (2) 1, 3, 4, 6 (the model form, momentum's setting, W, the per-cell floor): each in the config hash
LOOKBACK = 3600  # momentum's: ln(P_t / P(t − 3600))
WINDOW = 3600  # new money's W, seconds
PENALTY = 1.0  # λ on the indicators; the intercept is unpenalised
ITERATIONS = 50  # Newton's fixed cap
TOLERANCE = 1e-10  # a step whose largest change is below this ends the fit early
QUANTILES = (0.2, 0.4, 0.6, 0.8)  # the quintile edges of each input, from the design slice
MIN_EDGE_CELLS = 100  # an input with fewer non-null design-slice cells stops the run (R-054 (2) 1)
MIN_CELL_LAUNCHES = scoring.MIN_LAUNCHES  # TKH-21's min_launches (10), not T-08's 2 (R-054 (2) 6)
SYNTHETIC_CELL_LAUNCHES = 2  # the probe's and the calibration's floor on the synthetic market (R-054 amended, 1)
MOMENTUM = "momentum"
INPUTS = {"momentum": [MOMENTUM], "aggregate": [MOMENTUM, *FEATURES]}  # (a)'s, (b)'s
TARGETS = {"BSS_top_agg": "y_top", "BSS_bot_agg": "y_bot"}  # Precision 13's order


class Run(NamedTuple):
    """A run's grid: TKH-23's scores of (a) and (b) and the two statistics by (fold, group) cell, every test cell's
    frames, the folds, the labels' counts, the test cells carrying climatology's (null momentum) and (a)'s (a null
    input of (b)) probability, the (fold, group) cells whose training labels were all equal (per target), and the
    per-cell floor."""

    momentum: dict[tuple[int, int], dict[str, float | None]]
    aggregate: dict[tuple[int, int], dict[str, float | None]]
    statistic: dict[tuple[int, int], dict[str, float | None]]
    tested: scoring.Frames
    folds: int
    counts: dict[str, int]
    nulls: dict[str, int]
    floor: int = MIN_CELL_LAUNCHES


def path(launch: px.Launch, times: list[int], prices: list[float], s: int) -> float | None:
    """P(s), TKH-06's price path: the death price from the end on, else the last qualifying print at or before s."""
    if launch.end is not None and s >= launch.end:
        return px.death_price(launch, times, prices)
    return px.last_print(times, prices, s)


# Decision: R-054 (2) 3 (P(t − 3600) the path at that second, or the launch's first qualifying print before then)
def momentum(launch: px.Launch, times: list[int], prices: list[float], t: int) -> float | None:
    """ln(P_t / P(t − LOOKBACK)); None when either price is missing or not above 0."""
    now = path(launch, times, prices, t)
    before = path(launch, times, prices, t - LOOKBACK)
    if before is None and prices:
        before = prices[0]
    return math.log(now / before) if now is not None and before is not None and now > 0 and before > 0 else None


def usd_place(launch: px.Launch, series: px.UsdSeries, t: int) -> tuple[float | None, int | None]:
    """The active venue's quote asset in USD at t and its row's time (R-052 (B) 6), or (None, None)."""
    venue = px.active(launch.venues, t)
    times = series.times.get(venue.quote_asset, []) if venue else []
    found = bisect_right(times, t)
    return (series.usd[venue.quote_asset][found - 1], times[found - 1]) if venue and found else (None, None)


def price_place(launch: px.Launch, kept: list[px.Trade], t: int) -> tuple:
    """P_t and its stamp: the place of its print, or the end's time with no key for a death price."""
    if launch.end is not None and t >= launch.end:
        value = path(launch, [k.time for k in kept], [k.price for k in kept], t)  # type: ignore[misc]
        return value, *((launch.end, None, None) if value is not None else (None, None, None))
    found = bisect_right([k.time for k in kept], t)
    last = kept[found - 1] if found else None
    return (last.price, last.time, last.height, last.index) if last else (None, None, None, None)


def cells_frame(market: TokenMarket, cells: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """At each label cell (chain, launch_id, t): the aggregates' cells frame (CELLS) and the momentum frame."""
    series, wanted, rows, moved = px.usd_series(market.quote_usd), {}, [], []
    for c, ln, t in cells.select(scoring.CELL_KEY).iter_rows():
        wanted.setdefault((c, ln), []).append(t)
    for launch in px.launches(market):
        kept = [trade for trade in launch.trades if trade.qualifies]
        times, prices = px.qualifying(launch)
        for t in wanted.get((launch.chain, launch.launch_id), []):
            usd = usd_place(launch, series, t)
            rows.append((launch.chain, launch.launch_id, t, launch.created, *price_place(launch, kept, t), *usd))
            moved.append((launch.chain, launch.launch_id, t, momentum(launch, times, prices, t)))
    schema = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, MOMENTUM: pl.Float64}
    return pl.DataFrame(rows, schema=CELLS, orient="row"), pl.DataFrame(moved, schema=schema, orient="row")


def features(market: TokenMarket, cells: pl.DataFrame) -> pl.DataFrame:
    """Every input of (b) at each label cell, keyed by (chain, launch_id, t); a feature stamped after its cell is
    refused (TKH-05)."""
    grid, moved = cells_frame(market, cells)
    held = costbasis.positions(market.swaps, market.transfers, market.labels)
    found = aggregates(held, market.swaps, market.labels, grid, WINDOW)
    for name in FEATURES:
        late = found.filter(pl.col(f"{name}_stamp_time") > pl.col("t"))
        if late.height:
            raise StampRefused(f"T-07: {name} at {late.row(0)[:3]} is stamped after its cell (TKH-05)")
    return moved.join(found.select(*scoring.CELL_KEY, *FEATURES), on=scoring.CELL_KEY, how="left").sort(
        scoring.CELL_KEY)


def edges_of(rows: pl.DataFrame, first: int, design: int) -> dict[str, list[float]]:
    """Each input's quintile edges over its non-null design-slice cells; an input with fewer than MIN_EDGE_CELLS
    raises, so there is no run (R-054 (2) 1)."""
    kind, found = split.design_slice(rows, first, design), {}
    for name in INPUTS["aggregate"]:
        values = kind[name].drop_nulls().to_numpy()
        if len(values) < MIN_EDGE_CELLS:
            raise ValueError(f"T-07: {name} has {len(values)} design-slice cells, fewer than {MIN_EDGE_CELLS}: no "
                             f"run (R-054 (2) 1); return to the ruling tier")
        found[name] = [float(q) for q in np.quantile(values, QUANTILES)]
    return found


def indicators(rows: pl.DataFrame, names: list[str], edges: dict[str, list[float]]) -> np.ndarray:
    """One column per (input, quintile bin): 1 where the row's value is in that bin (rows with no null input)."""
    blocks = []
    for name in names:
        found = np.searchsorted(edges[name], rows[name].to_numpy(), side="right")
        blocks.append(np.eye(len(edges[name]) + 1)[found])
    return np.hstack(blocks) if blocks else np.zeros((rows.height, 0))


def sigmoid(z: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + np.tanh(z / 2.0))  # no overflow at any z


# Decision: R-054 (2) 1 (ridge logistic, λ = 1 on the indicators, the intercept unpenalised, Newton, a fixed cap)
def fit(x: np.ndarray, y: np.ndarray, penalty: float = PENALTY, iterations: int = ITERATIONS) -> np.ndarray:
    """The coefficients (intercept first) minimising the log loss plus penalty/2 × the squared indicator weights."""
    if len(y) == 0:
        raise ValueError("T-07: a fit on no training cell")
    design = np.hstack([np.ones((len(y), 1)), x])
    ridge = np.full(design.shape[1], penalty)
    ridge[0] = 0.0
    beta = np.zeros(design.shape[1])
    for _ in range(iterations):
        p = sigmoid(design @ beta)
        gradient = design.T @ (p - y) + ridge * beta
        hessian = (design.T * (p * (1 - p))) @ design + np.diag(ridge)
        step = np.linalg.solve(hessian, gradient)
        beta = beta - step
        if np.max(np.abs(step)) < TOLERANCE:
            break
    return beta


def predict(beta: np.ndarray, x: np.ndarray) -> np.ndarray:
    return sigmoid(beta[0] + x @ beta[1:])


def predicted(beta: np.ndarray, rows: pl.DataFrame, names: list[str], edges: dict[str, list[float]]) -> list:
    """The model's probability for each row, None where one of its inputs is null."""
    known = rows.select(pl.all_horizontal([pl.col(n).is_not_null() for n in names])).to_series().to_list()
    filled = rows.with_columns([pl.col(n).fill_null(0.0) for n in names])
    return [float(p) if ok else None for p, ok in zip(predict(beta, indicators(filled, names, edges)), known)]


# Decision: R-054 (2) 2 (a null input of (b): (a)'s probability in both lines; null momentum: climatology's in both)
# Decision: R-054 amended, 4 (training labels all equal: climatology's probability in both, counted in the note)
def probabilities(train: pl.DataFrame, test: pl.DataFrame, edges: dict[str, list[float]], target: str,
                  clim: float) -> tuple[list[float], list[float], dict[str, int]]:
    """(a)'s and (b)'s probability of `target` for each test row, both fitted on the same training cells (every
    input of (b) non-null), with the null rules; and the counts of test cells carrying each fallback. Training
    labels all 0 or all 1 would send the unpenalised intercept off and the Hessian singular: then every test row
    takes climatology's probability in both, and the (fold, group) cell is counted as `equal_labels` (1)."""
    kept = train.drop_nulls(INPUTS["aggregate"])
    y = kept[target].to_numpy().astype(float)
    if len(y) and y.min() == y.max():
        return [clim] * test.height, [clim] * test.height, {"null_momentum": 0, "null_aggregate": 0,
                                                             "equal_labels": 1}
    pa, pb = (predicted(fit(indicators(kept, names, edges), y), test, names, edges) for names in INPUTS.values())
    a = [clim if p is None else p for p in pa]
    b = [x if p is None else p for x, p in zip(a, pb)]
    nulls = {"null_momentum": sum(p is None for p in pa),
             "null_aggregate": sum(p is None and q is not None for p, q in zip(pb, pa)), "equal_labels": 0}
    return a, b, nulls


def statistic(test: pl.DataFrame, a: list[float], b: list[float], target: str,
              floor: int = MIN_CELL_LAUNCHES) -> float | None:
    """S = 1 − BS(b) / BS(a) on the cell's test cells; None from fewer than `floor` launches (MIN_CELL_LAUNCHES on
    the real run, Precision 13) or with BS(a) 0."""
    if scoring.launches_in(test) < floor:
        return None
    y = test[target].to_list()
    return scoring.skill(scoring.brier(b, y), scoring.brier(a, y))


def answer(test: scoring.Frames, clim: scoring.Climatology, top: dict[tuple, float],
           bot: dict[tuple, float]) -> scoring.Frames:
    """The frames a model hands (TKH-16): its p_top_now and p_bot_now, climatology for every other part."""
    n, vector = test.cells.height, pl.List(pl.Float64)
    keys = test.cells.sort(scoring.CELL_KEY).select(scoring.CELL_KEY)
    order = list(keys.iter_rows())
    cells = keys.with_columns(
        pl.Series("p_top_now", [top[k] for k in order], pl.Float64),
        pl.Series("p_bot_now", [bot[k] for k in order], pl.Float64),
        pl.Series("top_dist", [clim.top] * n, vector), pl.Series("bot_dist", [clim.bot] * n, vector),
        pl.Series("sell_top", [clim.sell_top] * n, vector), pl.Series("sell_bot", [clim.sell_bot] * n, vector))
    holders = test.holders.sort(scoring.HOLDER_KEY).select(scoring.HOLDER_KEY)
    return scoring.Frames(cells, holders.with_columns(pl.Series("p_sell", [clim.p_sell] * holders.height,
                                                                pl.Float64)))


def grid_cell(train: scoring.Frames, test: scoring.Frames, rows: tuple[pl.DataFrame, pl.DataFrame],
              edges: dict[str, list[float]], last_bin: int, floor: int = MIN_CELL_LAUNCHES) -> tuple[list[dict],
                                                                                             dict[str, int]]:
    """One (fold, group) cell: (a)'s and (b)'s TKH-23 scores and the two statistics; the fallback counts (the
    equal-labels count per target)."""
    clim = scoring.climatology(train, last_bin)
    test_rows = rows[1].sort(scoring.CELL_KEY)
    keys = list(test_rows.select(scoring.CELL_KEY).iter_rows())
    given = {target: probabilities(rows[0], test_rows, edges, target, clim.p_top if target == "y_top" else
                                   clim.p_bot) for target in TARGETS.values()}
    found = []
    for model in (0, 1):
        top, bot = dict(zip(keys, given["y_top"][model])), dict(zip(keys, given["y_bot"][model]))
        found.append(scoring.scores(test, answer(test, clim, top, bot), train, last_bin))
    found.append({metric: statistic(test_rows, given[target][0], given[target][1], target, floor)
                  for metric, target in TARGETS.items()})
    counted = {k: given["y_top"][2][k] for k in ("null_momentum", "null_aggregate")}
    return found, {**counted, **{f"equal_labels_{m}": given[t][2]["equal_labels"] for m, t in TARGETS.items()}}


def run(market: TokenMarket, labels: tg.Labels, inputs: pl.DataFrame, config: tg.TargetConfig, spans: dict,
        groups: int = split.GROUPS, floor: int = MIN_CELL_LAUNCHES) -> Run:
    """Both models on every (fold, group) cell (TKH-13, TKH-14). `inputs` holds every input of (b) by (chain,
    launch_id, t): `features` on the real market, or the probe's arms. `floor` is the statistic's per-cell launch
    floor: TKH-21's 10 on the real run, SYNTHETIC_CELL_LAUNCHES on the probe (R-054 amended, 1)."""
    horizon, last_bin, columns = config.H, tg.last_bin(config), labels.cells.columns
    rows = labels.cells.join(inputs, on=scoring.CELL_KEY, how="left").sort(scoring.CELL_KEY)
    first, keys = split.first_created(market.launches), split.launch_groups(market.launches, groups)
    edges = edges_of(rows, first, spans["design"])
    grids: tuple[dict, dict, dict] = ({}, {}, {})
    nulls = {"null_momentum": 0, "null_aggregate": 0, **{f"equal_labels_{m}": 0 for m in TARGETS}}
    tested = []
    found = split.folds(first, split.last_observed(market.launches), horizon, **spans)
    for fold in found:
        for group in range(groups):
            (rc, rt), (hc, ht) = (split.cell(f, fold, horizon, keys, group) for f in (rows, labels.holders))
            train, test = scoring.Frames(rc.select(columns), hc), scoring.Frames(rt.select(columns), ht)
            scored, counted = grid_cell(train, test, (rc, rt), edges, last_bin, floor)
            for grid, value in zip(grids, scored):
                grid[(fold.number, group)] = value
            nulls = {k: nulls[k] + counted[k] for k in nulls}
            tested.append((test.cells, ht))
    every = scoring.Frames(*(pl.concat([t[n] for t in tested]).unique(maintain_order=True) for n in (0, 1)))
    return Run(*grids, every, len(found), labels.counts, nulls, floor)
