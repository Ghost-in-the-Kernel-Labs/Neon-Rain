"""T-08 (TODO 10.4 (b)): does a wallet's own history predict its selling? The two models of docs/RESULTS.md's "T-08",
(a) `pooled_hazard` and (b) `own_history`, run through the frozen token harness, and their trials lines (R-051,
R-052 (B), R-053, Precisions 11, 12 and 14 of docs/TOKENHARNESS.md). `scripts/t08.py` is the CLI; the trials lines are built and
written in `t08_lines`, the synthetic market's inputs in `t08_synthetic` (the real run imports no synthetic market).

What the run is given (`Inputs`): the market (TKH-03); the sampled wallet-entries (`chain`, `launch_id`,
`holder_id`, `capped`, `history_from`); each entry's fetched history of trades in other tokens (`chain`,
`launch_id`, `holder_id` the entry, `token`, `time`, `height`, `index`, `side`, `token_amount`); the data manifest.
Every history row must be strictly earlier than the entry's first buy here and than the cell it informs (the
per-row stamp assertion, R-052 (C) 2). Costs come from `neonrain.actors.costbasis`. No clock is read.
"""
import random
from bisect import bisect_right
from typing import NamedTuple

import numpy as np
import polars as pl

from neonrain.actors import costbasis
from neonrain.harness.dispersion import Dispersion, dispersion
from neonrain.harness.market import StampRefused
from neonrain.tokenharness import price as px
from neonrain.tokenharness import scoring, split
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import Ledger, TokenMarket, chain_labels, strictly_earlier, transfer_rows

# Decision: R-051, R-052 (B) 3, 8, 9 (Precision 11 as amended): the run's constants, each in the config hash
DELTA = 0.01  # a past position's event: a sell of at least δ of the trade-built balance just before it
MIN_PAST = 3  # a wallet is scored with at least 3 past positions
STRATUM = (0.05, 0.95)  # (a)'s probability, both ends included
OWN_EDGES = (0.25, 0.5, 0.75)  # the own chance's bins
QUANTILES = (0.2, 0.4, 0.6, 0.8)  # the quintile edges of each base coordinate, from the design slice
MIN_EDGE_CELLS = 100  # a coordinate with fewer non-null design-slice cells stops the run (R-053 (3))
SHRINK = {"pooled": 2.0, "own": 5.0}  # hyperparameters: (a) toward p̄_h, (b) toward (a)
MIN_CELL_LAUNCHES = 2  # replaces min_launches for the three metrics (Precision 11)
OWN_METRICS = {"LSS_holder_own": (False,), "LSS_holder_own_capped": (True,), "LSS_holder_own_all": (False, True)}
BASE = ("multiple", "held", "share", "age")
INPUTS = ["unrealized_multiple", "time_held", "position_share", "launch_age"]
LSD = "LSD_holder_own"  # S minus the mean of S over the curve shuffles, uncapped (Precision 12)
SHUFFLE_SEEDS = tuple(range(20))  # the curve shuffles' seeds 0 to 19 (R-053 (2))
# Decision: R-052 (C) 9 (2026-11-18): S on the uncapped stratum's rows of entries that are not never-movers
MOVED = "LSS_holder_own_moved"  # Precision 14 (the ruling's "Precision 13"; 13 is T-07's)
# Decision: J-125 (the coordinator's ruling 1: polars' default sort is unstable, so one entry's rows at one place came
# in no fixed order): at one place, by token, then side, "buy" before "sell" (a buy and a sell of one token in one
# transaction open the position before the sell is read against it), then amount; the order is total
PLACE_TIES = ("token", "side", "token_amount")
Place = tuple[int, int, int]
Curve = tuple[list[float], list[float]]
Key = tuple[str, str, str]
PLACE = ["time", "height", "index"]


class Inputs(NamedTuple):
    """What a T-08 run reads; the real data's loader and `synthetic` both give one."""

    market: TokenMarket
    entries: pl.DataFrame
    history: pl.DataFrame
    manifest: dict[str, str]


class Run(NamedTuple):
    """A run's grid: TKH-23's scores of (a) and (b) and the three statistics by (fold, group) cell, the scored rows
    of every test cell by metric, the folds, the labels' counts and the report values: the dispersion of each
    cell's mean shuffled S, the largest wallet's share of the uncapped scored rows (R-052 (C) 3, 4), and the
    never-movers (`never_falls`), sorted (R-052 (C) 9)."""

    pooled: dict[tuple[int, int], dict[str, float | None]]
    own: dict[tuple[int, int], dict[str, float | None]]
    statistic: dict[tuple[int, int], dict[str, float | None]]
    scored: dict[str, pl.DataFrame]
    tested: scoring.Frames
    folds: int
    counts: dict[str, int]
    shuffled: Dispersion | None
    largest_share: float | None
    never: tuple[Key, ...] = ()


def past_positions(trades: list[tuple], first_buy: int) -> list[tuple[str, float, bool]]:
    """A wallet's past positions from its history's trades (token, time, height, index, side, amount) in place
    order: one per other token, opened at its first buy; its event the first sell of at least δ of the balance the
    trades built just before it, else censored at the first buy here. A sell before any buy is ignored."""
    state: dict[str, list] = {}  # token → [opened, balance, closed]
    for token, time, _, _, side, amount in trades:
        held = state.get(token)
        if side == "buy":
            if held is None:
                state[token] = [time, amount, None]
            elif held[2] is None:
                held[1] += amount
        elif held is not None and held[2] is None:
            if amount >= DELTA * held[1]:
                held[2] = time
            else:
                held[1] -= amount
    return [(token, float((first_buy if closed is None else closed) - opened), closed is not None)
            for token, (opened, _, closed) in sorted(state.items())]


def km(records: list[tuple[str, float, bool]]) -> Curve:
    """Kaplan–Meier: each event's value ascending and the survival just after it; a censored record at a tie
    leaves the risk set after the events."""
    values, survival, s, at_risk = [], [], 1.0, len(records)
    for _, value, event in sorted(records, key=lambda r: (r[1], not r[2])):
        if event:
            s *= 1 - 1 / at_risk
            values.append(value)
            survival.append(s)
        at_risk -= 1
    return values, survival


def surviving(curve: Curve, x: float) -> float:
    found = bisect_right(curve[0], x)
    return curve[1][found - 1] if found else 1.0


def own_chance(curve: Curve, held: float, horizon: int) -> float:
    """1 − S(τ + H) / S(τ), 1 when S(τ) is 0 (R-052 (B) 10)."""
    before = surviving(curve, held)
    return 1.0 if before == 0 else 1 - surviving(curve, held + horizon) / before


def first_buys(swaps: pl.DataFrame) -> dict[tuple[str, str, str], Place]:
    """Each (chain, launch, holder)'s first buy's place."""
    found: dict[tuple[str, str, str], Place] = {}
    for c, ln, h, *place in swaps.filter(pl.col("side") == "buy").sort("time", "height", "index").select(
            "chain", "launch_id", "holder_id", "time", "height", "index").iter_rows():
        found.setdefault((c, ln, h), tuple(place))  # type: ignore[arg-type]
    return found


def check_stamp(key: tuple[str, str, str], t: int, first: Place, latest: Place | None) -> None:
    """R-052 (C) 2: the entry's latest history row is strictly earlier than its first buy here and than the cell."""
    if latest is None:
        return
    chain = key[0]
    if not (strictly_earlier(latest[0], (chain, *latest[1:]), first[0], (chain, *first[1:]))
            and strictly_earlier(latest[0], (chain, *latest[1:]), t, None)):
        raise StampRefused(f"{key} at {t}: a history row at {latest} is not strictly earlier than the first buy "
                           f"{first} and the cell (R-052 (C) 2)")


def costs(market: TokenMarket) -> dict[tuple[str, str, str], tuple[list[int], list[float | None]]]:
    """Each holder's avg_cost after each event (`costbasis.positions`), for `position_at`'s rule: the last event
    with time ≤ t."""
    found: dict[tuple[str, str, str], tuple[list[int], list[float | None]]] = {}
    for c, ln, h, time, avg in costbasis.positions(market.swaps, market.transfers, market.labels).select(
            "chain", "launch_id", "holder_id", "time", "avg_cost").iter_rows():
        times, avgs = found.setdefault((c, ln, h), ([], []))
        times.append(time)
        avgs.append(avg)
    return found


def histories(inputs: Inputs) -> dict[tuple[str, str, str], list[tuple]]:
    """Each entry's history rows in place order; rows at one place by PLACE_TIES."""
    found: dict[tuple[str, str, str], list[tuple]] = {}
    for c, ln, h, *rest in inputs.history.sort("time", "height", "index", *PLACE_TIES).select(
            "chain", "launch_id", "holder_id", "token", "time", "height", "index", "side",
            "token_amount").iter_rows():
        found.setdefault((c, ln, h), []).append(tuple(rest))
    return found


def entry_curves(inputs: Inputs, entries: dict, firsts: dict) -> tuple[dict, dict, dict]:
    """Each entry with a first buy here: its Kaplan–Meier curve, its past positions' count, and its latest history
    row's place (None with no history)."""
    kept = histories(inputs)
    curves, counts, latest = {}, {}, {}
    for key in entries:
        if key in firsts:
            records = past_positions([r for r in kept.get(key, []) if r[0] != key[1]], firsts[key][0])
            curves[key], counts[key] = km(records), len(records)
            latest[key] = tuple(kept[key][-1][1:4]) if kept.get(key) else None
    return curves, counts, latest


def coordinates(inputs: Inputs, labels: tg.Labels, horizon: int) -> tuple[pl.DataFrame, dict]:
    """One row per holder cell of a sampled wallet-entry at or after its first buy here: the label, the stratum,
    the past positions' count, the coordinates of Precision 11 (the multiple null when undefined), whether its
    launch ends in the window (iv); and each entry's Kaplan–Meier curve."""
    market = inputs.market
    entries = {(c, ln, h): capped for c, ln, h, capped in
               inputs.entries.select("chain", "launch_id", "holder_id", "capped").iter_rows()}
    firsts, cost = first_buys(market.swaps), costs(market)
    curves, counts, latest = entry_curves(inputs, entries, firsts)
    launches = {(x.chain, x.launch_id): (x, px.qualifying(x)) for x in px.launches(market)}
    series, rows, ledger = px.usd_series(market.quote_usd), [], None
    for c, ln, t, h, y in labels.holders.sort(scoring.HOLDER_KEY).select(*scoring.HOLDER_KEY, "y_h").iter_rows():
        key = (c, ln, h)
        if key not in curves or firsts[key][0] > t:
            continue
        check_stamp(key, t, firsts[key], latest[key])
        launch, (times, prices) = launches[(c, ln)]
        if ledger is None or ledger[0] != (c, ln):
            mine = market.transfers.filter((pl.col("chain") == c) & (pl.col("launch_id") == ln))
            ledger = ((c, ln), Ledger(transfer_rows(mine)), chain_labels(market.labels, c))
        held = ledger[1].at(t, ledger[2], f"{c}:{ln}")
        price = (px.death_price(launch, times, prices) if launch.end is not None and t >= launch.end
                 else px.last_print(times, prices, t))
        usd = px.active_usd(launch, series, t)
        stamps, avgs = cost.get(key, ([], []))
        found = bisect_right(stamps, t)
        avg = avgs[found - 1] if found else None
        multiple = price / (usd * avg) if price is not None and usd and avg else None
        ends = launch.end is not None and t < launch.end <= t + horizon
        rows.append((c, ln, t, h, y, entries[key], counts[key], multiple, float(t - firsts[key][0]),
                     held.balances.get(h, 0.0) / held.held if held.held > 0 else 0.0, float(t - launch.created),
                     ends))
    schema = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, "holder_id": pl.String, "y_h": pl.Int64,
              "capped": pl.Boolean, "past": pl.Int64, "multiple": pl.Float64, "held": pl.Float64,
              "share": pl.Float64, "age": pl.Float64, "ends_in_window": pl.Boolean}
    return pl.DataFrame(rows, schema=schema, orient="row"), curves


def edges_of(rows: pl.DataFrame, first: int, design: int) -> dict[str, list[float]]:
    """Each base coordinate's quintile edges over the design slice's holder cells of scored entries under (iv); a
    coordinate with fewer than MIN_EDGE_CELLS non-null cells raises, so there is no run (R-053 (3))."""
    kind = split.design_slice(rows, first, design).filter((pl.col("past") >= MIN_PAST) & ~pl.col("ends_in_window"))
    found = {}
    for name in BASE:
        values = kind[name].drop_nulls().to_numpy()
        if len(values) < MIN_EDGE_CELLS:
            raise ValueError(f"T-08: {name} has {len(values)} design-slice cells of scored entries, fewer than "
                             f"{MIN_EDGE_CELLS}: no run (R-053 (3)); return to the ruling tier")
        found[name] = [float(q) for q in np.quantile(values, QUANTILES)]
    return found


def bins(row: dict, edges: dict[str, list[float]]) -> tuple[int, ...]:
    """The base bins; a null multiple is its own bin after the others (R-052 (B) 6)."""
    return tuple(len(edges[n]) + 1 if row[n] is None else bisect_right(edges[n], row[n]) for n in BASE)


def own_bin(row: dict, curves: dict, horizon: int, mapping: dict | None) -> int:
    key = (row["chain"], row["launch_id"], row["holder_id"])
    return bisect_right(OWN_EDGES, own_chance(curves[(mapping or {}).get(key, key)], row["held"], horizon))


def fit_cell(train: list[dict], test: list[dict], p_bar: float, edges: dict, curves: dict, horizon: int,
             weights: dict[str, float], mapping: dict | None = None) -> list[tuple[float, float]]:
    """(a)'s and (b)'s probability for each test row, both fitted on the training rows of scored entries under (iv)
    (R-052 (B) 3, 9); an unscored test row's (b) is (a)'s."""
    tally: dict[tuple, list[int]] = {}
    for row in train:
        if row["past"] >= MIN_PAST and not row["ends_in_window"]:
            base = bins(row, edges)
            tally.setdefault(base, []).append(row["y_h"])
            tally.setdefault((base, own_bin(row, curves, horizon, mapping)), []).append(row["y_h"])
    found = []
    for row in test:
        base = bins(row, edges)
        seen = tally.get(base, [])
        pa = (sum(seen) + weights["pooled"] * p_bar) / (len(seen) + weights["pooled"])
        if row["past"] < MIN_PAST:
            found.append((pa, pa))
            continue
        mine = tally.get((base, own_bin(row, curves, horizon, mapping)), [])
        found.append((pa, (sum(mine) + weights["own"] * pa) / (len(mine) + weights["own"])))
    return found


def statistic(test: list[dict], probabilities: list[tuple[float, float]], capped: tuple[bool, ...]) -> tuple:
    """S = 1 − LS(b) / LS(a) on the stratum's rows (Precision 11 (i) to (iv)); None from fewer than 2 launches or
    with LS(a) 0; and the rows."""
    kept = [(row, p) for row, p in zip(test, probabilities) if row["past"] >= MIN_PAST and row["capped"] in capped
            and STRATUM[0] <= p[0] <= STRATUM[1] and not row["ends_in_window"]]
    if len({(r["chain"], r["launch_id"]) for r, _ in kept}) < MIN_CELL_LAUNCHES:
        return None, [r for r, _ in kept]
    ys = [r["y_h"] for r, _ in kept]
    return scoring.skill(scoring.log_score([p[1] for _, p in kept], ys),
                         scoring.log_score([p[0] for _, p in kept], ys)), [r for r, _ in kept]


def answer(test: scoring.Frames, clim: scoring.Climatology, sell: dict[tuple, float]) -> scoring.Frames:
    """The frames a model hands (TKH-16): climatology for every part but `p_sell`, the model's where it has one."""
    n, vector = test.cells.height, pl.List(pl.Float64)
    cells = test.cells.sort(scoring.CELL_KEY).select(scoring.CELL_KEY).with_columns(
        pl.lit(clim.p_top).alias("p_top_now"), pl.lit(clim.p_bot).alias("p_bot_now"),
        pl.Series("top_dist", [clim.top] * n, vector), pl.Series("bot_dist", [clim.bot] * n, vector),
        pl.Series("sell_top", [clim.sell_top] * n, vector), pl.Series("sell_bot", [clim.sell_bot] * n, vector))
    keys = test.holders.sort(scoring.HOLDER_KEY).select(scoring.HOLDER_KEY)
    return scoring.Frames(cells, keys.with_columns(pl.Series("p_sell", [sell.get(k, clim.p_sell) for k in
                                                                         keys.iter_rows()], pl.Float64)))


def mappings(rows: pl.DataFrame) -> list[dict]:
    """One curve shuffle per seed of SHUFFLE_SEEDS: each scored entry mapped to another's curve (Precision 12)."""
    keys = sorted({(r[0], r[1], r[3]) for r in rows.filter(pl.col("past") >= MIN_PAST).iter_rows()})
    found = []
    for seed in SHUFFLE_SEEDS:
        shuffled = keys[:]
        random.Random(seed).shuffle(shuffled)
        found.append(dict(zip(keys, shuffled)))
    return found


def lsd(own: float | None, shuffled: list[float | None]) -> tuple[float | None, float | None]:
    """The cell's LSD_holder_own (S minus the shuffles' mean S) and that mean; None when S or a shuffle is."""
    if own is None or any(s is None for s in shuffled):
        return None, None
    mean = sum(shuffled) / len(shuffled)  # type: ignore[arg-type]
    return own - mean, mean


def largest_share(uncapped: list[dict]) -> float | None:
    """The largest wallet's share of the uncapped scored rows (R-052 (C) 4); None with none."""
    tallies = [sum(1 for r in uncapped if r["holder_id"] == h) for h in {r["holder_id"] for r in uncapped}]
    return max(tallies) / len(uncapped) if uncapped else None


def latest(frame: pl.DataFrame, who: str) -> dict[Key, tuple[int, int, int]]:
    """Each (chain, launch_id, `who`)'s last place (time, height, index) in the frame."""
    ordered = frame.sort(PLACE).select("chain", "launch_id", who, *PLACE)
    return {(c, ln, h): (t, height, index) for c, ln, h, t, height, index in ordered.iter_rows()}


def never_falls(entries: pl.DataFrame, swaps: pl.DataFrame, transfers: pl.DataFrame) -> set[Key]:
    """The never-movers: wallet-entries with no transfer out of their address placed after their last buy in the
    launch (the dry assembly's phantom bound, R-057 as amended 2026-11-18 (3), and MOVED's rows, R-052 (C) 9)."""
    holders = entries["holder_id"].unique().to_list()
    buys = latest(swaps.filter((pl.col("side") == "buy") & pl.col("holder_id").is_in(holders)), "holder_id")
    outs = latest(transfers.filter(pl.col("from_id").is_in(holders)), "from_id")
    keys = entries.select("chain", "launch_id", "holder_id").iter_rows()
    return {key for key in keys if key not in outs or outs[key] <= buys[key]}


def statistics_of(test: list[dict], probabilities: list[tuple[float, float]], never: set[Key]) -> dict[str, tuple]:
    """Precision 11's three statistics and MOVED (Precision 14: the uncapped rows of the entries that are not
    never-movers), each (S, its rows)."""
    found = {metric: statistic(test, probabilities, capped) for metric, capped in OWN_METRICS.items()}
    moved = [(r, q) for r, q in zip(test, probabilities) if (r["chain"], r["launch_id"], r["holder_id"]) not in never]
    found[MOVED] = statistic([r for r, _ in moved], [q for _, q in moved], (False,))
    return found


def run(inputs: Inputs, config: tg.TargetConfig, spans: dict, groups: int = split.GROUPS,
        weights: dict[str, float] | None = None) -> Run:
    """Both models on every (fold, group) cell (TKH-13, TKH-14), the statistics (`statistics_of`), and the curve-
    shuffle control (R-052 (C) 3, Precision 12): (b) again with each scored entry's curve swapped for another's, once
    per shuffle seed, its mean subtracted from the uncapped S as LSD_holder_own."""
    weights, market, horizon = weights or SHRINK, inputs.market, config.H
    labels, last_bin = tg.labels(market, config), tg.last_bin(config)
    rows, curves = coordinates(inputs, labels, horizon)
    first, keys = split.first_created(market.launches), split.launch_groups(market.launches, groups)
    edges = edges_of(rows, first, spans["design"])
    shuffles, never = mappings(rows), never_falls(inputs.entries, market.swaps, market.transfers)
    pooled, own, stat, swapped = {}, {}, {}, {}
    scored: dict[str, list] = {m: [] for m in (*OWN_METRICS, MOVED)}
    tested: list[tuple[pl.DataFrame, pl.DataFrame]] = []
    found = split.folds(first, split.last_observed(market.launches), horizon, **spans)
    for fold in found:
        for group in range(groups):
            at = (fold.number, group)
            (tc, tt), (hc, ht), (rc, rt) = (split.cell(f, fold, horizon, keys, group) for f in
                                            (labels.cells, labels.holders, rows))
            train, test = scoring.Frames(tc, hc), scoring.Frames(tt, ht)
            clim = scoring.climatology(train, last_bin)
            train_rows, test_rows = rc.to_dicts(), rt.sort(scoring.HOLDER_KEY).to_dicts()
            p = fit_cell(train_rows, test_rows, clim.p_sell, edges, curves, horizon, weights)
            sell = {tuple(r[k] for k in scoring.HOLDER_KEY): q for r, q in zip(test_rows, p)}
            pooled[at] = scoring.scores(test, answer(test, clim, {k: q[0] for k, q in sell.items()}), train, last_bin)
            own[at] = scoring.scores(test, answer(test, clim, {k: q[1] for k, q in sell.items()}), train, last_bin)
            stat[at] = {}
            for metric, (stat[at][metric], kept) in statistics_of(test_rows, p, never).items():
                scored[metric] += kept
            again = [statistic(test_rows, fit_cell(train_rows, test_rows, clim.p_sell, edges, curves, horizon,
                                                   weights, mapping), (False,))[0] for mapping in shuffles]
            stat[at][LSD], swapped[at] = lsd(stat[at]["LSS_holder_own"], again)
            tested.append((tt, ht))
    frames = {m: pl.DataFrame(v, schema=rows.schema) for m, v in scored.items()}
    every = scoring.Frames(*(pl.concat([t[n] for t in tested]).unique(maintain_order=True) for n in (0, 1)))
    return Run(pooled, own, stat, frames, every, len(found), labels.counts, dispersion(swapped),
               largest_share(scored["LSS_holder_own"]), tuple(sorted(never)))
