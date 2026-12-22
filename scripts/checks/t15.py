"""T-15 (TODO 10.9; docs/RESULTS.md's "T-15", R-066): on a live token, do the holder features tell a turn beyond the
token's activity? The rows (live cells), the two turn targets, (a)'s five inputs, the two models on every (fold,
group) cell, and the reading. The model, its fit and the holder features are T-07's (`t07`), imported unchanged; the
real assembly and the one write are in `t15_real`, the power probe in `t15_probe`, the CLI is `scripts/t15.py`.

A live cell has a qualifying print in (t − 3600, t]. Its inputs in (a): momentum (T-07's), the prints and their USD
volume in that window, the seconds since the last print, and the launch's age. No clock is read.
"""
from bisect import bisect_right
from typing import NamedTuple

import numpy as np
import polars as pl

from neonrain.actors.aggregates import FEATURES
from neonrain.harness.dispersion import Dispersion, dispersion
from neonrain.tokenharness import price as px
from neonrain.tokenharness import scoring, split
from neonrain.tokenharness.market import TokenMarket
from scripts.checks import t07

# Decision: R-066 (1), (2), (3), (4): the rows, the targets, the baseline, the thresholds
LIVE = 3600  # seconds: a cell with a qualifying print in (t − LIVE, t] is live
ACTIVITY = [t07.MOMENTUM, "prints", "volume", "since", "age"]
INPUTS = {"activity": ACTIVITY, "holders": [*ACTIVITY, *FEATURES]}  # (a)'s, (b)'s
TARGETS = {"BSS_turn_top": "y_turn_top", "BSS_turn_bot": "y_turn_bot"}  # Precision 15's order
THETA = 0.02
MIN_FOLDS = 4
MIN_LAUNCHES = 80
MIN_POSITIVE = 30  # scored launches on which the target is ever 1
MIN_GROUPS_ABOVE = 4  # groups whose own mean is above 0, for "adds something"
READINGS = ("adds something", "weak", "adds nothing", "undecided")


class Cell(NamedTuple):
    """One (fold, group) cell's numbers for one target: S, (a)'s skill over the training rate, both models' REL (all
    None when the cell is undefined), the test cells carrying (a)'s probability for a null input of (b), and whether
    its training labels were all equal."""

    s: float | None
    skill_a: float | None
    rel_a: float | None
    rel_b: float | None
    null_holders: int
    equal_labels: int


class Run(NamedTuple):
    """A run: each metric's cells by (fold, group), the test cells of the defined ones, the folds and the groups."""

    grid: dict[str, dict[tuple[int, int], Cell]]
    scored: pl.DataFrame
    folds: int
    groups: int


class Numbers(NamedTuple):
    """What the reading of one target reads: S's group-axis mean and sd, its fold-axis mean, the groups with a defined
    cell and those above 0, the folds, the scored launches and those on which the target is ever 1."""

    s: float | None
    s_sd: float | None
    s_folds: float | None
    groups: int
    above: int
    folds: int
    launches: int
    positive: int


def activity(market: TokenMarket, cells: pl.DataFrame) -> pl.DataFrame:
    """(a)'s five inputs at each live cell among `cells`, keyed by (chain, launch_id, t); a cell with no qualifying
    print in (t − LIVE, t] has no row. A print's USD volume is its tokens times its USD price."""
    wanted: dict[tuple, list[int]] = {}
    for c, ln, t in cells.select(scoring.CELL_KEY).iter_rows():
        wanted.setdefault((c, ln), []).append(t)
    rows = []
    for launch in px.launches(market):
        times, prices = px.qualifying(launch)
        usd = [k.token_amount * k.price for k in launch.trades if k.qualifies]  # type: ignore[operator]
        for t in wanted.get((launch.chain, launch.launch_id), []):
            low, high = bisect_right(times, t - LIVE), bisect_right(times, t)
            if high > low:
                rows.append((launch.chain, launch.launch_id, t, t07.momentum(launch, times, prices, t), high - low,
                             sum(usd[low:high]), t - times[high - 1], t - launch.created))
    schema = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, **dict.fromkeys(ACTIVITY, pl.Float64)}
    return pl.DataFrame(rows, schema=schema, orient="row").sort(scoring.CELL_KEY)


# Decision: R-066 (2) (a flat price, 1 on both of the frozen labels, is 0 on both turns)
def turns(cells: pl.DataFrame) -> pl.DataFrame:
    """The label cells' keys with the turn top and the turn bottom, from the harness's y_top and y_bot."""
    return cells.select(*scoring.CELL_KEY, (pl.col("y_top") * (1 - pl.col("y_bot"))).alias("y_turn_top"),
                        (pl.col("y_bot") * (1 - pl.col("y_top"))).alias("y_turn_bot"))


def live_rows(cells: pl.DataFrame, found: pl.DataFrame) -> pl.DataFrame:
    """The live cells with their turns and (a)'s inputs `found`; a null input of (a) or a null label is refused, since
    a live cell has a print and so a price."""
    rows = found.join(turns(cells), on=scoring.CELL_KEY, how="left").sort(scoring.CELL_KEY)
    missing = [name for name in (*ACTIVITY, *TARGETS.values()) if rows[name].null_count()]
    if missing:
        raise ValueError(f"T-15: null {missing} on a live cell")
    return rows


def edges_of(rows: pl.DataFrame, first: int, design: int) -> dict[str, list[float]]:
    """Each input's quintile edges over its non-null live design-slice cells; fewer than T-07's floor raises."""
    kind, found = split.design_slice(rows, first, design), {}
    for name in INPUTS["holders"]:
        values = kind[name].drop_nulls().to_numpy()
        if len(values) < t07.MIN_EDGE_CELLS:
            raise ValueError(f"T-15: {name} has {len(values)} design-slice cells, fewer than {t07.MIN_EDGE_CELLS}")
        found[name] = [float(q) for q in np.quantile(values, t07.QUANTILES)]
    return found


def grid_cell(train: pl.DataFrame, test: pl.DataFrame, edges: dict[str, list[float]], target: str,
              floor: int) -> Cell:
    """One (fold, group) cell of one target: both models fitted on the training cells with every input of (b), scored
    on the same test cells. Training labels all equal give the training rate in both; a null input of (b) gives (a)'s
    probability; a cell from fewer than `floor` launches is undefined."""
    kept, y = train.drop_nulls(INPUTS["holders"]), test[target].to_list()
    rate, labels = float(train[target].mean()), kept[target].to_numpy().astype(float)  # type: ignore[arg-type]
    equal = len(labels) == 0 or labels.min() == labels.max()
    if equal:
        a = b = [rate] * test.height
        nulls = 0
    else:
        a, given = (t07.predicted(t07.fit(t07.indicators(kept, names, edges), labels), test, names, edges)
                    for names in INPUTS.values())
        b, nulls = [x if p is None else p for x, p in zip(a, given)], sum(p is None for p in given)
    if scoring.launches_in(test) < floor:
        return Cell(None, None, None, None, nulls, int(equal))
    bs_a = scoring.brier(a, y)
    rel_a, rel_b = (scoring.reliability(p, y).rel for p in (a, b))  # type: ignore[union-attr]
    return Cell(scoring.skill(scoring.brier(b, y), bs_a), scoring.skill(bs_a, scoring.brier([rate] * len(y), y)),
                rel_a, rel_b, nulls, int(equal))


def run(rows: pl.DataFrame, launches: pl.DataFrame, horizon: int, spans: dict, groups: int = split.GROUPS,
        floor: int = t07.MIN_CELL_LAUNCHES) -> Run:
    """Both models on every (fold, group) cell (TKH-13, TKH-14). `rows` holds the live cells, their turns and every
    input of (b): the real ones, or the probe's stand-ins. The groups are the whole universe's, so they are T-07's. The folds' test
    spans do not meet, so no cell is scored twice."""
    first, keys = split.first_created(launches), split.launch_groups(launches, groups)
    edges = edges_of(rows, first, spans["design"])
    folds = split.folds(first, split.last_observed(launches), horizon, **spans)
    grid: dict[str, dict[tuple[int, int], Cell]] = {metric: {} for metric in TARGETS}
    tested = [rows.clear()]
    for fold in folds:
        for group in range(groups):
            train, test = split.cell(rows, fold, horizon, keys, group)
            for metric, target in TARGETS.items():
                grid[metric][(fold.number, group)] = grid_cell(train, test, edges, target, floor)
            tested += [test] if scoring.launches_in(test) >= floor else []
    return Run(grid, pl.concat(tested), len(folds), groups)


def spread(found: Run, metric: str, field: str = "s") -> Dispersion:
    """The dispersion of one number of a metric's cells over the folds and the groups (HAR-08)."""
    return dispersion({cell: getattr(value, field) for cell, value in found.grid[metric].items()})


def group_means(found: Run, metric: str) -> dict[int, float]:
    """Each group's mean S over its defined cells; a group with none is left out."""
    held: dict[int, list[float]] = {}
    for (_, group), value in found.grid[metric].items():
        if value.s is not None:
            held.setdefault(group, []).append(value.s)
    return {group: sum(values) / len(values) for group, values in sorted(held.items())}


def positives(found: Run, metric: str) -> int:
    """The scored launches on which the metric's target is ever 1."""
    return scoring.launches_in(found.scored.filter(pl.col(TARGETS[metric]) == 1))


def numbers(found: Run, metric: str) -> Numbers:
    """What the reading of one target reads, from the run."""
    s, means = spread(found, metric), group_means(found, metric)
    return Numbers(s.groups.mean if s.groups else None, s.groups.sd if s.groups else None,
                   s.folds.mean if s.folds else None, len(means), sum(m > 0 for m in means.values()), found.folds,
                   scoring.launches_in(found.scored), positives(found, metric))


# Decision: R-066 (4) ("T-15"'s reading, in its order; "beyond its sd" is one-sided)
def reading(n: Numbers, groups: int = split.GROUPS) -> str:
    """"undecided", "adds something", "adds nothing" or "weak"."""
    if (n.folds < MIN_FOLDS or n.groups < groups or n.launches < MIN_LAUNCHES or n.positive < MIN_POSITIVE
            or n.s is None or n.s_sd is None or n.s_folds is None):
        return "undecided"
    if n.s <= 0 or n.s <= n.s_sd:
        return "adds nothing"
    return "adds something" if n.s >= THETA and n.s_folds > 0 and n.above >= MIN_GROUPS_ABOVE else "weak"
