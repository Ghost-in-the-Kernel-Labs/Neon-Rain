"""T-16 (TODO 10.9; docs/RESULTS.md's "T-16", R-067): does T-15's turn top hold on launches no trial has seen, against a
baseline that knows the age? The two models are T-15's, fitted once on the old sample (`freeze`) with age in twenty
bins, and only read on the new launches (`run`), by creation week and launch group. The real assembly and the one
write are in `t16_real`, the power probe in `t16_probe`, the capped fetch in `t16_fetch`; the CLI is `scripts/t16.py`.
Pure functions of the rows given: no clock, no file.
"""
from typing import NamedTuple

import numpy as np
import polars as pl

from neonrain.tokenharness import scoring, split
from scripts.checks import t07, t15

# Decision: R-067 (1) to (4): the new launches' span, the frozen fit, age's bins, the one target, the reading
FIRST_NEW = 1793836800  # 2026-11-05 00:00 UTC: the first new creation day, and the end of the training
WEEK = 7 * 86400
AGE_QUANTILES = tuple(k / 20 for k in range(1, 20))
TARGET = "y_turn_top"
METRICS = ("BSS_turn_top_new", "BSS_turn_top_high")  # Precision 16's order
HIGH = 0.8  # `_high`: P_t at least this share of the launch's highest qualifying print up to t
THETA = 0.02
MIN_LAUNCHES = 700
MIN_POSITIVE = 100
MIN_WEEKS = 4
MIN_GROUPS_ABOVE = 4
READINGS = ("confirmed", "not confirmed", "undecided")


class Frozen(NamedTuple):
    """Both models as fitted on the old sample: (a)'s and (b)'s coefficients, every input's edges, the training rate
    of the target and the training cells fitted on."""

    activity: np.ndarray
    holders: np.ndarray
    edges: dict[str, list[float]]
    rate: float
    cells: int


# Decision: R-067 (2), (3) (one fit, on the old cells whose label ends before `until`; age's edges from those cells)
def freeze(rows: pl.DataFrame, first: int, horizon: int, until: int = FIRST_NEW) -> Frozen:
    """T-15's two models fitted on the live cells of `rows` with t + horizon < until, with every input of (b). The
    edges are T-15's, the design slice from `first`, but for age's: twenty bins over the training cells."""
    train = rows.filter(pl.col("t") + horizon < until)
    edges = t15.edges_of(train, first, split.DESIGN)
    edges["age"] = sorted({float(q) for q in np.quantile(train["age"].to_numpy(), AGE_QUANTILES)})
    kept = train.drop_nulls(t15.INPUTS["holders"])
    labels = kept[TARGET].cast(pl.Float64).to_numpy()
    if len(labels) == 0 or labels.min() == labels.max():
        raise ValueError("T-16: the training labels are all equal, or there is none")
    a, b = (t07.fit(t07.indicators(kept, names, edges), labels) for names in t15.INPUTS.values())
    return Frozen(a, b, edges, float(train[TARGET].mean()), kept.height)  # type: ignore[arg-type]


def predictions(frozen: Frozen, rows: pl.DataFrame) -> pl.DataFrame:
    """`rows` with (a)'s and (b)'s probability of the target, `p_a` and `p_b`; a null input of (b) takes (a)'s, and is
    marked in `null_holders`."""
    a, given = (t07.predicted(beta, rows, names, frozen.edges)
                for beta, names in zip((frozen.activity, frozen.holders), t15.INPUTS.values()))
    b = [x if p is None else p for x, p in zip(a, given)]
    return rows.with_columns(p_a=pl.Series(a), p_b=pl.Series(b),
                             null_holders=pl.Series([p is None for p in given]))


def cell(test: pl.DataFrame, rate: float, floor: int) -> t15.Cell:
    """One (week, group) cell: S, (a)'s skill over the training rate and both REL, undefined under `floor` launches."""
    nulls = int(test["null_holders"].sum())
    if scoring.launches_in(test) < floor:
        return t15.Cell(None, None, None, None, nulls, 0)
    a, b, y = test["p_a"].to_list(), test["p_b"].to_list(), test[TARGET].to_list()
    rel_a, rel_b = (scoring.reliability(p, y).rel for p in (a, b))  # type: ignore[union-attr]
    bs_a = scoring.brier(a, y)
    return t15.Cell(scoring.skill(scoring.brier(b, y), bs_a), scoring.skill(bs_a, scoring.brier([rate] * len(y), y)),
                    rel_a, rel_b, nulls, 0)


def placed(rows: pl.DataFrame, launches: pl.DataFrame, first: int, groups: int) -> pl.DataFrame:
    """`rows` with each cell's creation week from `first` and its launch's hashed group (TKH-14's)."""
    keys = split.launch_groups(launches, groups)
    held = launches.select("chain", "launch_id", week=(pl.col("created") - first) // WEEK, key=split.launch_key())
    held = held.with_columns(group=pl.col("key").replace_strict(keys)).drop("key")
    return rows.join(held, on=["chain", "launch_id"], how="left")


def run(frozen: Frozen, rows: pl.DataFrame, launches: pl.DataFrame, first: int = FIRST_NEW,
        groups: int = split.GROUPS, floor: int = t07.MIN_CELL_LAUNCHES) -> dict[str, t15.Run]:
    """The frozen models read on the new live cells `rows` (`of_high` among their columns): each metric's grid by
    (week, group) and its scored cells. Its `folds` are the weeks with a defined cell."""
    read = placed(predictions(frozen, rows), launches, first, groups)
    out = {}
    for metric, part in zip(METRICS, (read, read.filter(pl.col("of_high") >= HIGH))):
        grid, tested = {}, [part.clear()]
        for (week, group), test in sorted(part.partition_by("week", "group", as_dict=True).items()):
            grid[(week, group)] = cell(test, frozen.rate, floor)
            tested += [test] if grid[(week, group)].s is not None else []
        weeks = {week for (week, _), value in grid.items() if value.s is not None}
        out[metric] = t15.Run({metric: grid}, pl.concat(tested), len(weeks), groups)
    return out


def positives(found: t15.Run) -> int:
    """The scored launches on which the target is ever 1."""
    return scoring.launches_in(found.scored.filter(pl.col(TARGET) == 1))


def numbers(found: t15.Run, metric: str) -> t15.Numbers:
    """What the reading reads, from one metric's run; `folds` counts weeks."""
    s, means = t15.spread(found, metric), t15.group_means(found, metric)
    return t15.Numbers(s.groups.mean if s.groups else None, s.groups.sd if s.groups else None,
                       s.folds.mean if s.folds else None, len(means), sum(m > 0 for m in means.values()), found.folds,
                       scoring.launches_in(found.scored), positives(found))


# Decision: R-067 (4) ("T-16"'s reading: no "weak"; "beyond its sd" is one-sided)
def reading(n: t15.Numbers, groups: int = split.GROUPS) -> str:
    """"undecided", "confirmed" or "not confirmed"."""
    if (n.launches < MIN_LAUNCHES or n.positive < MIN_POSITIVE or n.folds < MIN_WEEKS or n.groups < groups
            or n.s is None or n.s_sd is None or n.s_folds is None):
        return "undecided"
    good = n.s >= THETA and n.s > n.s_sd and n.above >= MIN_GROUPS_ABOVE and n.s_folds > 0
    return "confirmed" if good else "not confirmed"
