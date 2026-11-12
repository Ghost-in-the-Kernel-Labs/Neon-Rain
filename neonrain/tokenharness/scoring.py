"""The token harness's scoring (TKH-16 to TKH-21): what a model hands the harness, the climatology fitted on training
only, the proper scores and their skills, the effective-sample floor, and the dispersion over folds and groups.

A grid cell's labels are the two frames of the document's Precisions, item 7: the cells (`chain`, `launch_id`, `t`,
`created`, `y_top`, `y_bot`, `j_star`, `k_star`, `S_top`, `S_bot`, `rugged_in_window`; `S_top[j]` is defined for
j ≤ j_star and not null, the whole list null when Q(t) = 0) and the holder cells (`chain`, `launch_id`, `t`,
`holder_id`, `y_h`, `rugged_in_window`). Every reduction runs over rows
sorted by (chain, launch_id, t, holder_id), so a frame's row order cannot change a number (TKH-24).
"""
import bisect
import math
from typing import NamedTuple

import polars as pl

from neonrain.harness.dispersion import Dispersion, dispersion

CELL_KEY = ["chain", "launch_id", "t"]
HOLDER_KEY = [*CELL_KEY, "holder_id"]
MIN_LAUNCHES = 10
SUM_TOLERANCE = 1e-9
CLIP = 1e-6
EDGES = [k / 10 for k in range(1, 10)]  # the reliability bins [0, 0.1), …, [0.8, 0.9), [0.9, 1.0]
HOLDER_METRICS = ("BS_holder", "LS_holder", "LSS_holder", "REL_holder", "LS_holder_rugged")
SKILL_OF = {"BSS_top_now": "BS_top_now", "BSS_bot_now": "BS_bot_now", "LSS_top_dist": "LS_top_dist",
            "RPSS_top_dist": "RPS_top_dist", "LSS_bot_dist": "LS_bot_dist", "RPSS_bot_dist": "RPS_bot_dist",
            "SES_sell": "SE_sell", "LSS_holder": "LS_holder"}
# Decision: TKH-23 (one trials line per metric, in this order)
METRICS = ("BS_top_now", "BSS_top_now", "REL_top_now", "BS_bot_now", "BSS_bot_now", "REL_bot_now",
           "LS_top_dist", "LSS_top_dist", "RPS_top_dist", "RPSS_top_dist",
           "LS_bot_dist", "LSS_bot_dist", "RPS_bot_dist", "RPSS_bot_dist", "SE_sell", "SES_sell",
           "BS_holder", "LS_holder", "LSS_holder", "REL_holder", "LS_holder_rugged")


class ProbabilityRefused(ValueError):
    """A model's frame with a missing or extra row, a null, or a value outside its range (TKH-16)."""


class Frames(NamedTuple):
    """One grid cell's cell frame and holder frame: the test labels, or what a model hands the harness."""

    cells: pl.DataFrame
    holders: pl.DataFrame


class Climatology(NamedTuple):
    """TKH-17's reference, fitted on a grid cell's purged training cells only."""

    p_top: float
    p_bot: float
    top: list[float]
    bot: list[float]
    sell_top: list[float]
    sell_bot: list[float]
    p_sell: float


class Reliability(NamedTuple):
    """The curve, one (n_b, p̄_b, ȳ_b) per bin with None means where n_b = 0, and Murphy's REL."""

    curve: list[tuple[int, float | None, float | None]]
    rel: float


class Forecast(NamedTuple):
    """Forecasts as lists in row order: per test cell, then `p_sell` per holder cell."""

    p_top: list[float]
    p_bot: list[float]
    top: list[list[float]]
    bot: list[list[float]]
    sell_top: list[list[float]]
    sell_bot: list[list[float]]
    p_sell: list[float]


def has_length(column: str, length: int, entry: pl.Expr) -> pl.Expr:
    """A List[Float64] of `length` entries that all hold by `entry`; a null list does not hold."""
    found = pl.col(column)
    return ((found.list.len() == length) & found.list.eval(entry.fill_null(False)).list.all()).fill_null(False)


def good_distribution(column: str, length: int) -> pl.Expr:
    """A List[Float64] of `length` finite entries, each > 0, summing to 1 within 1e−9 (TKH-16)."""
    entry = pl.element().is_finite() & (pl.element() > 0)
    return has_length(column, length, entry) & ((pl.col(column).list.sum() - 1).abs() <= SUM_TOLERANCE)


def good_selling(column: str, length: int) -> pl.Expr:
    """A List[Float64] of `length` finite entries, each in [0, 1] (TKH-16)."""
    entry = pl.element().is_finite() & (pl.element() >= 0) & (pl.element() <= 1)
    return has_length(column, length, entry)


def good_probability(column: str) -> pl.Expr:
    """A finite Float64 in [0, 1] (TKH-16)."""
    value = pl.col(column)
    return (value.is_finite() & (value >= 0) & (value <= 1)).fill_null(False)


def good_open_probability(column: str) -> pl.Expr:
    """A finite Float64 strictly inside (0, 1) (TKH-16)."""
    value = pl.col(column)
    return (value.is_finite() & (value > 0) & (value < 1)).fill_null(False)


def cell_rules(last_bin: int) -> dict[str, tuple[pl.DataType, pl.Expr]]:
    """Each column of the cell frame: its type and the expression that holds for a good value."""
    vector = pl.List(pl.Float64)
    return {"p_top_now": (pl.Float64(), good_probability("p_top_now")),
            "p_bot_now": (pl.Float64(), good_probability("p_bot_now")),
            "top_dist": (vector, good_distribution("top_dist", last_bin + 1)),
            "bot_dist": (vector, good_distribution("bot_dist", last_bin + 1)),
            "sell_top": (vector, good_selling("sell_top", last_bin + 1)),
            "sell_bot": (vector, good_selling("sell_bot", last_bin + 1))}


def refuse_rows(frame: pl.DataFrame, expected: pl.DataFrame, key: list[str], name: str) -> None:
    """Refuse a frame without its key columns, with a row twice, or with a row missing or extra against the test
    rows, naming the first such row in key order."""
    absent = [column for column in key if column not in frame.columns]
    if absent:
        raise ProbabilityRefused(f"{name} frame: column '{absent[0]}' is missing (TKH-16)")
    twice = frame.select(key).filter(frame.select(key).is_duplicated())
    extra = pl.concat([twice, frame.select(key).join(expected.select(key), on=key, how="anti")])
    missing = expected.select(key).join(frame.select(key), on=key, how="anti")
    for found, what in ((missing, "missing"), (extra, "extra")):
        if found.height:
            raise ProbabilityRefused(f"{name} frame: row {found.sort(key).row(0)} is {what} (TKH-16)")


# Decision: TKH-16 (a missing or extra row, a null, or a value outside its range is refused)
def check_frame(frame: pl.DataFrame, expected: pl.DataFrame, rules: dict[str, tuple[pl.DataType, pl.Expr]],
                name: str) -> None:
    """Refuse `frame` unless it has one row per row of `expected` and every column holds by its rule; the message
    names the frame, the column and the first offending row in key order."""
    key = HOLDER_KEY if name == "holder" else CELL_KEY
    refuse_rows(frame, expected, key, name)
    for column, (kind, good) in rules.items():
        if column not in frame.columns or frame.schema[column] != kind:
            raise ProbabilityRefused(f"{name} frame: column '{column}' is missing or not {kind} (TKH-16)")
        bad = frame.filter(~good).sort(key)
        if bad.height:
            raise ProbabilityRefused(f"{name} frame, column '{column}': row {bad.select(key).row(0)} is null or "
                                     f"out of its range (TKH-16)")


def check_model(model: Frames, test: Frames, last_bin: int) -> None:
    """TKH-16 on both frames a model hands for one grid cell."""
    check_frame(model.cells, test.cells, cell_rules(last_bin), "cell")
    check_frame(model.holders, test.holders, {"p_sell": (pl.Float64(), good_open_probability("p_sell"))}, "holder")


def sell_means(labels: list[list[float | None] | None], reach: list[int], last_bin: int) -> list[float]:
    """Per bin, the mean of the defined labels (bins j ≤ reach, not null); 0 where none is defined (TKH-17)."""
    defined: list[list[float]] = [[] for _ in range(last_bin + 1)]
    for shares, top in zip(labels, reach):
        for j, share in enumerate((shares or [])[: top + 1]):
            if share is not None:
                defined[j].append(share)
    return [sum(found) / len(found) if found else 0.0 for found in defined]


def add_one(bins: list[int], last_bin: int) -> list[float]:
    """(n_j + 1) / (N + J + 1) for every bin j of 0…J (TKH-17)."""
    counts = [0] * (last_bin + 1)
    for found in bins:
        counts[found] += 1
    return [(count + 1) / (len(bins) + last_bin + 1) for count in counts]


# Decision: TKH-17 (climatology from the purged training cells only, add-one smoothed, p̄_h clipped and without the
# holder cells rugged in their window, TKH-18)
def climatology(train: Frames, last_bin: int) -> Climatology:
    """The reference of every skill for one grid cell. An empty training span, of cells or of holder cells not
    rugged in their window, is refused."""
    holders = train.holders.filter(~pl.col("rugged_in_window"))
    if train.cells.height == 0 or holders.height == 0:
        raise ValueError("an empty training span: climatology needs training cells and holder cells (TKH-17)")
    cells = train.cells.sort(CELL_KEY)
    rate = min(max(holders["y_h"].mean(), CLIP), 1 - CLIP)
    return Climatology(float(cells["y_top"].mean()), float(cells["y_bot"].mean()),
                       add_one(cells["j_star"].to_list(), last_bin), add_one(cells["k_star"].to_list(), last_bin),
                       sell_means(cells["S_top"].to_list(), cells["j_star"].to_list(), last_bin),
                       sell_means(cells["S_bot"].to_list(), cells["k_star"].to_list(), last_bin), float(rate))


def brier(p: list[float], y: list[int]) -> float | None:
    """BS = (1/n) Σ (p − y)²; undefined over no row (TKH-18)."""
    return sum((pi - yi) ** 2 for pi, yi in zip(p, y)) / len(p) if p else None


def log_score(p: list[float], y: list[int]) -> float | None:
    """LS = −(1/n) Σ [y ln p + (1 − y) ln(1 − p)]; undefined over no row (TKH-18)."""
    return -sum(math.log(pi) if yi else math.log(1 - pi) for pi, yi in zip(p, y)) / len(p) if p else None


# Decision: TKH-18 (ten bins, the last closed at 1; REL is Murphy's term)
def reliability(p: list[float], y: list[int]) -> Reliability | None:
    """The reliability curve over the bins [0, 0.1), …, [0.9, 1.0] and REL = (1/n) Σ_b n_b (p̄_b − ȳ_b)²."""
    if not p:
        return None
    members: list[list[tuple[float, int]]] = [[] for _ in range(len(EDGES) + 1)]
    for pi, yi in zip(p, y):
        members[bisect.bisect_right(EDGES, pi)].append((pi, yi))
    curve: list[tuple[int, float | None, float | None]] = []
    for found in members:
        n = len(found)
        curve.append((n, sum(f[0] for f in found) / n if n else None, sum(f[1] for f in found) / n if n else None))
    rel = sum(n * (mean - rate) ** 2 for n, mean, rate in curve if n) / len(p)
    return Reliability(curve, rel)


def level_log_score(q: list[list[float]], realized: list[int]) -> float | None:
    """The mean of −ln q[r] over rows (TKH-19)."""
    return sum(-math.log(row[r]) for row, r in zip(q, realized)) / len(q) if q else None


# Decision: TKH-19 (RPS over the J + 1 ordered bins, not divided by J)
def ranked_probability_score(q: list[list[float]], realized: list[int]) -> float | None:
    """The mean over rows of Σ_m (F_m − O_m)², F the running sum of q and O_m = 1 when m ≥ r."""
    if not q:
        return None
    total = 0.0
    for row, r in zip(q, realized):
        running = 0.0
        for m, entry in enumerate(row):
            running += entry
            total += (running - (1.0 if m >= r else 0.0)) ** 2
    return total / len(q)


def squared_errors(forecast: list[list[float]], labels: list[list[float | None] | None], reach: list[int]) -> list[float]:
    """(ŝ − S)² for every bin of every row whose label is defined: j ≤ reach and not null (TKH-20)."""
    return [(row[j] - share) ** 2 for row, shares, top in zip(forecast, labels, reach)
            for j, share in enumerate((shares or [])[: top + 1]) if share is not None]


def mean_or_none(values: list[float]) -> float | None:
    """The mean of the values; undefined over none."""
    return sum(values) / len(values) if values else None


def model_forecast(model: Frames) -> Forecast:
    """A model's frames as lists in key order."""
    cells = model.cells.sort(CELL_KEY)
    return Forecast(cells["p_top_now"].to_list(), cells["p_bot_now"].to_list(), cells["top_dist"].to_list(),
                    cells["bot_dist"].to_list(), cells["sell_top"].to_list(), cells["sell_bot"].to_list(),
                    model.holders.sort(HOLDER_KEY)["p_sell"].to_list())


def reference_forecast(clim: Climatology, cells: int, holders: int) -> Forecast:
    """TKH-17's climatology handed for every test row: the reference a skill is taken against (TKH-21)."""
    return Forecast([clim.p_top] * cells, [clim.p_bot] * cells, [clim.top] * cells, [clim.bot] * cells,
                    [clim.sell_top] * cells, [clim.sell_bot] * cells, [clim.p_sell] * holders)


def holder_scores(p: list[float], y: list[int], rugged: list[bool]) -> dict[str, float | None]:
    """BS, LS and REL of the holder event; the holder cells rugged in their window by LS only, apart (TKH-18)."""
    kept = [(pi, yi) for pi, yi, r in zip(p, y, rugged) if not r]
    apart = [(pi, yi) for pi, yi, r in zip(p, y, rugged) if r]
    found = reliability([k[0] for k in kept], [k[1] for k in kept])
    return {"BS_holder": brier([k[0] for k in kept], [k[1] for k in kept]),
            "LS_holder": log_score([k[0] for k in kept], [k[1] for k in kept]),
            "REL_holder": None if found is None else found.rel,
            "LS_holder_rugged": log_score([a[0] for a in apart], [a[1] for a in apart])}


def raw_scores(test: Frames, forecast: Forecast) -> dict[str, float | None]:
    """Every score of TKH-18 to TKH-20 that is not a skill, for one forecast on one grid cell's test rows."""
    cells = test.cells.sort(CELL_KEY)
    found: dict[str, float | None] = {}
    for side, p, q, reach in (("top", forecast.p_top, forecast.top, "j_star"),
                              ("bot", forecast.p_bot, forecast.bot, "k_star")):
        outcome = cells[f"y_{side}"].to_list()
        curve = reliability(p, outcome)
        found[f"BS_{side}_now"] = brier(p, outcome)
        found[f"REL_{side}_now"] = None if curve is None else curve.rel
        found[f"LS_{side}_dist"] = level_log_score(q, cells[reach].to_list())
        found[f"RPS_{side}_dist"] = ranked_probability_score(q, cells[reach].to_list())
    found["SE_sell"] = mean_or_none(
        squared_errors(forecast.sell_top, cells["S_top"].to_list(), cells["j_star"].to_list())
        + squared_errors(forecast.sell_bot, cells["S_bot"].to_list(), cells["k_star"].to_list()))
    holders = test.holders.sort(HOLDER_KEY)
    found |= holder_scores(forecast.p_sell, holders["y_h"].to_list(), holders["rugged_in_window"].to_list())
    return found


def skill(score: float | None, reference: float | None) -> float | None:
    """1 − score / score_clim; undefined when either is, or when the reference score is 0 (TKH-21)."""
    if score is None or reference is None or reference == 0:
        return None
    return 1 - score / reference


def launches_in(rows: pl.DataFrame) -> int:
    """The count of distinct launches a frame's rows come from."""
    return rows.select("chain", "launch_id").n_unique()


# Decision: TKH-21 (skill against TKH-17's climatology on the same rows; min_launches on each frame's own rows)
def scores(test: Frames, model: Frames, train: Frames, last_bin: int,
           min_launches: int = MIN_LAUNCHES) -> dict[str, float | None]:
    """Every metric of TKH-23 for one grid cell: the model's frames checked (TKH-16), its scores, and its skills
    against the climatology fitted on `train`. A frame whose rows come from fewer than `min_launches` launches
    leaves its own metrics undefined: the cell frame's, or the holder frame's (counted apart)."""
    check_model(model, test, last_bin)
    own = raw_scores(test, model_forecast(model))
    clim = climatology(train, last_bin)
    reference = raw_scores(test, reference_forecast(clim, test.cells.height, test.holders.height))
    found = own | {name: skill(own[base], reference[base]) for name, base in SKILL_OF.items()}
    thin = {False: launches_in(test.cells) < min_launches, True: launches_in(test.holders) < min_launches}
    return {metric: None if thin[metric in HOLDER_METRICS] else found[metric] for metric in METRICS}


# Decision: TKH-21 (HAR-08 by the equity dispersion; the memorization flag read on skill scores only)
def dispersions(grid: dict[tuple[int, int], dict[str, float | None]]) -> dict[str, Dispersion]:
    """Each metric's dispersion over the (fold, group) cells; the flag is cleared on every metric but a skill."""
    found: dict[str, Dispersion] = {}
    for metric in METRICS:
        spread = dispersion({key: values[metric] for key, values in grid.items()})
        found[metric] = spread if metric in SKILL_OF else spread._replace(fits_names=False)
    return found


def beats_climatology(found: Dispersion) -> bool:
    """A skill counts as beating climatology when its fold-axis mean is positive and its group-axis flag is not set
    (TKH-21, R-014)."""
    return found.folds is not None and found.folds.mean > 0 and not found.fits_names
