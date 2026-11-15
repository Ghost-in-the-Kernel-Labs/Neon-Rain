"""T-07's power probe (R-054 (2); docs/RESULTS.md's "T-07", its rule written before any seed runs): the arms' inputs on
the synthetic market (T-08's setup: `t08_synthetic`'s market after its 24-day warm-up, the 8-day design slice, five
groups, a scratch trials path; the frozen synthetic code untouched), one seed's numbers from a run's grid, the
reading "T-07" gives a seed, and the rule over the planted and absent arms, per target. `scripts/t07.py` runs the
seeds; the reading and the rule only read numbers, so they are tested on hand-made ones.

The arms: `absent`, the five aggregate inputs replaced by seeded standard normal noise; `planted_top` and
`planted_bot`, `supply_in_profit` replaced by the target's label plus normal noise of that arm's own sd (PLANTED_SD),
the other four noise, each read on its own target only (R-054 amended, 3 iv); `real`, the synthetic market's own
features, reported only. Momentum is the market's own in every arm. The statistic's per-cell floor is 2 launches
here (R-054 amended, 1), the real run's 10. "Beyond its sd" is one-sided: mean > sd, the group-axis sd of TKH-21's
dispersion (R-054 (2) 8, as R-053)."""
import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from typing import NamedTuple

import numpy as np
import polars as pl

from neonrain.actors.aggregates import FEATURES
from neonrain.harness.dispersion import dispersion
from neonrain.tokenharness import split
from neonrain.tokenharness import targets as tg
from scripts.checks import t07, t07_lines
from scripts.checks import t08_synthetic as ts
from scripts.checks.t07 import MOMENTUM, TARGETS, Run

CALIBRATION_SEEDS = (0, 1, 2)
PROBE_SEEDS = tuple(range(3, 13))
# Decision: R-054's second amendment (each planted arm's noise sd, set once on seeds 0 to 2 as the rung of SD_LADDER
# whose mean planted S̄ is nearest 0.03 inside AIM_BAND, then frozen). Measured 2026-11-14 with `scripts/t07.py
# calibrate` (floor 2, scratch trials), before any of seeds 3 to 12 ran; the mean planted S̄ over seeds 0 to 2:
#   sd     0.5     1       1.25    1.5     1.75    2       4        8        16       32
#   top    0.2965  0.0690  0.0405  0.0195  0.0123  0.0085  −0.0049  −0.0090  −0.0101  −0.0108
#   bot    0.3840  0.0977  0.0599  0.0368  0.0232  0.0133  −0.0071  −0.0132  −0.0149  −0.0145
# Nearest 0.03: top 1.5 (0.01954, |d| 0.010457, against 1.25's 0.010489), bottom 1.5 (0.03677); both in the band, no
# midpoint needed. Frozen.
PLANTED_NOISE_SD_TOP: float | None = 1.5
PLANTED_NOISE_SD_BOT: float | None = 1.5
CALIBRATION_AIM = 0.03  # the planted S̄'s mean over seeds 0 to 2 the sd is set for
SD_LADDER = (0.5, 1.0, 1.25, 1.5, 1.75, 2.0, 4.0, 8.0, 16.0, 32.0)  # the rungs tried (R-054's second amendment, 1)
AIM_BAND = (0.01, 0.06)  # the nearest rung must lie inside, ends included; else a midpoint (at most MIDPOINTS)
MIDPOINTS = 3
FLOOR = t07.SYNTHETIC_CELL_LAUNCHES
STREAMS = {"absent": 0, "planted_top": 1, "planted_bot": 2, "real": 3}  # each arm's noise stream
PLANTED = {"BSS_top_agg": "planted_top", "BSS_bot_agg": "planted_bot"}  # the arm planted for each target
LABEL = {"planted_top": "y_top", "planted_bot": "y_bot"}


def planted_sd() -> dict[str, float | None]:
    """Each planted arm's frozen noise sd."""
    return {"planted_top": PLANTED_NOISE_SD_TOP, "planted_bot": PLANTED_NOISE_SD_BOT}
# Decision: R-054 (2) (the probe's rule, fixed before seeds 3 to 12 run; nothing tuned on a failure)
ABSENT_AT_MOST = 2  # absent seeds with S̄ > its sd
POWER_AT_LEAST = 5  # planted seeds reading "adds something" or "weak" for a real null to close by itself
# "T-07"'s thresholds (R-054 (2) 5, 6), unchanged
THETA = 0.02
MIN_LAUNCHES = 80
MIN_FOLDS = 4
READINGS = ("adds something", "weak", "adds nothing", "undecided")


class Seed(NamedTuple):
    """One seed's numbers for one target: S̄ and its sd (group axis), S's fold-axis mean, the groups with a defined
    S, the folds, and the launches of the scored rows (every test cell)."""

    s: float | None
    s_sd: float | None
    s_folds: float | None
    groups: int
    folds: int
    launches: int


def beyond(mean: float | None, sd: float | None) -> bool:
    """One-sided: mean > sd; an undefined mean or sd is never beyond."""
    return mean is not None and sd is not None and mean > sd


def undefined(seed: Seed, groups: int) -> bool:
    """A seed whose statistic is undefined: S̄ or its sd missing, fewer than 4 folds, or a group with no defined
    cell ("T-07"'s "undecided" clauses but the launch floor, as R-053's fourth round reads them)."""
    return seed.s is None or seed.s_sd is None or seed.folds < MIN_FOLDS or seed.groups < groups


def numbers(found: Run, metric: str) -> Seed:
    """A seed's numbers for one target's metric from its run's grid."""
    s = dispersion({cell: values[metric] for cell, values in found.statistic.items()})
    return Seed(s.groups.mean if s.groups else None, s.groups.sd if s.groups else None,
                s.folds.mean if s.folds else None, s.groups.count if s.groups else 0, found.folds,
                found.tested.cells.select("chain", "launch_id").unique().height)


def reading(seed: Seed, groups: int, launch_floor: int = MIN_LAUNCHES) -> str:
    """"T-07"'s reading: "undecided", "adds something", "adds nothing" or "weak"."""
    if seed.launches < launch_floor or seed.folds < MIN_FOLDS or seed.groups < groups or seed.s is None:
        return "undecided"
    if seed.s >= THETA and beyond(seed.s, seed.s_sd) and seed.s_folds is not None and seed.s_folds > 0:
        return "adds something"
    if seed.s <= 0 or not beyond(seed.s, seed.s_sd):
        return "adds nothing"
    return "weak"


def mean_of(values: list[float | None]) -> tuple[float | None, int]:
    """The mean of the defined values and how many it averages."""
    kept = [v for v in values if v is not None]
    return (sum(kept) / len(kept) if kept else None), len(kept)


def counts(seeds: list[Seed], groups: int) -> dict[str, dict[str, int]]:
    """How many seeds each reading gives, with "T-07"'s 80-launch floor and without it (the power reads without)."""
    found = {}
    for name, floor in (("with_launch_floor", MIN_LAUNCHES), ("without_launch_floor", 0)):
        read = [reading(x, groups, floor) for x in seeds]
        found[name] = {r: read.count(r) for r in READINGS}
    return found


def evaluate_target(planted: list[Seed], absent: list[Seed], groups: int) -> dict:
    """The rule for one target: at most ABSENT_AT_MOST absent seeds beyond their sd (an undefined seed is not), and
    the planted mean of S̄ above the absent mean (each over its defined seeds); the counts and the power."""
    (s_planted, n_planted), (s_absent, n_absent) = mean_of([x.s for x in planted]), mean_of([x.s for x in absent])
    ok_absent = [x for x in absent if not undefined(x, groups)]
    checks = {"A": sum(1 for x in ok_absent if beyond(x.s, x.s_sd)) <= ABSENT_AT_MOST,
              "P": s_planted is not None and s_absent is not None and s_planted > s_absent}
    tally = {"planted": counts(planted, groups), "absent": counts(absent, groups)}
    power = tally["planted"]["without_launch_floor"]["adds something"] + \
        tally["planted"]["without_launch_floor"]["weak"]
    return {"checks": checks, "passes": all(checks.values()), "mean_s": {"planted": s_planted, "absent": s_absent},
            "seeds_averaged": {"planted": n_planted, "absent": n_absent}, "counts": tally, "power": power,
            "null_closes_by_itself": power >= POWER_AT_LEAST,
            "undefined_seeds": {"planted": sum(undefined(x, groups) for x in planted), "absent": len(absent) -
                                len(ok_absent)}}


def evaluate(arms: dict[str, dict[str, list[Seed]]], groups: int) -> dict:
    """The rule on each target (`arms[arm][metric]`, arm planted, absent or real); the probe passes when it holds on
    both, and a failure returns to the ruling tier. The real arm's counts are reported only."""
    per = {metric: evaluate_target(arms["planted"][metric], arms["absent"][metric], groups) for metric in TARGETS}
    real = {metric: counts(arms["real"][metric], groups) for metric in TARGETS} if "real" in arms else {}
    passes = all(found["passes"] for found in per.values())
    return {"targets": per, "real": real, "passes": passes, "returns_to_ruling_tier": not passes,
            "power": {metric: found["power"] for metric, found in per.items()}}


def arm_inputs(real: pl.DataFrame, cells: pl.DataFrame, arm: str, seed: int, sd: float | None) -> pl.DataFrame:
    """An arm's inputs at each label cell: `real` itself, or its momentum beside seeded noise (R-054 (2))."""
    if arm == "real":
        return real
    rows = cells.select("chain", "launch_id", "t", "y_top", "y_bot").sort("chain", "launch_id", "t").join(
        real.select("chain", "launch_id", "t", MOMENTUM), on=["chain", "launch_id", "t"], how="left")
    noise = np.random.default_rng([seed, STREAMS[arm]]).standard_normal((rows.height, len(FEATURES)))
    columns = {name: noise[:, i] for i, name in enumerate(FEATURES)}
    if arm in LABEL:
        if sd is None:
            raise ValueError("T-07: the planted arm needs the noise's sd (R-054 (2))")
        columns["supply_in_profit"] = rows[LABEL[arm]].to_numpy() + sd * noise[:, 0]
    return rows.select("chain", "launch_id", "t", MOMENTUM).with_columns(
        [pl.Series(name, values, pl.Float64) for name, values in columns.items()])


def measured(seed: int, sds: dict[str, float | None], arms: tuple[str, ...],
             floor: int = FLOOR) -> list[tuple[str, Run, dict[str, str]]]:
    """Each arm's run on one seed of the synthetic market (T-08's setup), a planted arm at its own sd in `sds`, at
    the per-cell floor `floor`, and its manifest."""
    market = ts.synthetic(seed).market
    labels = tg.labels(market, ts.SYNTHETIC_TARGET)
    real = t07.features(market, labels.cells)
    found = []
    for arm in arms:
        sd = sds.get(arm)
        said = f"; noise_sd={sd}" if arm in LABEL else ""
        manifest = {"synthetic": f"seed={seed}; warmup_days={ts.WARMUP_DAYS}; t07_arm={arm}{said}"}
        inputs = arm_inputs(real, labels.cells, arm, seed, sd)
        found.append((arm, t07.run(market, labels, inputs, ts.SYNTHETIC_TARGET, ts.SYNTHETIC_SPANS, floor=floor),
                      manifest))
    return found


def measured_all(seeds: tuple[int, ...], sds: dict[str, float | None], arms: tuple[str, ...], workers: int) -> list:
    """`measured` for each seed, side by side in fresh processes (polars's pool does not survive a fork)."""
    if workers <= 1:
        return [measured(seed, sds, arms) for seed in seeds]
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        return list(pool.map(measured, seeds, [sds] * len(seeds), [arms] * len(seeds)))


def write_seed(path: Path, found: Run, manifest: dict[str, str], day: date) -> list[int]:
    """A seed's arm's lines, (a)'s and (b)'s under their config hashes (the run's floor among them), to a scratch
    trials path."""
    runs = t07_lines.hashes(ts.SYNTHETIC_TARGET, ts.SYNTHETIC_SPANS, split.GROUPS, manifest, found.floor)
    return t07_lines.write(path, found, day=day, horizon=ts.SYNTHETIC_TARGET.H, runs=runs)


def calibrate(trials: Path, sd: float, day: date, workers: int) -> dict:
    """Both planted arms on seeds 0 to 2 at noise sd `sd`, each read on its own target: each seed's planted S̄ and
    their mean, beside the aim of about 0.03 (R-054 amended, 3 (ix)). Lines go to the scratch `trials`; nothing here
    sets a constant."""
    found: dict[str, list] = {metric: [] for metric in TARGETS}
    sds: dict[str, float | None] = {arm: sd for arm in LABEL}
    for runs in measured_all(CALIBRATION_SEEDS, sds, tuple(PLANTED.values()), workers):
        for arm, run, manifest in runs:
            write_seed(trials, run, manifest, day)
            metric = next(m for m, a in PLANTED.items() if a == arm)
            found[metric].append(numbers(run, metric).s)
    return {"noise_sd": sd, "floor": FLOOR, "aim": CALIBRATION_AIM, "seeds": list(CALIBRATION_SEEDS),
            "planted_s": found, "mean": {metric: mean_of(values)[0] for metric, values in found.items()}}


def nearest(means: dict[float, float | None]) -> float | None:
    """The rung whose mean planted S̄ is nearest CALIBRATION_AIM, the larger sd on a tie (R-054's second amendment,
    2); None when no mean is defined."""
    kept = [sd for sd in sorted(means, reverse=True) if means[sd] is not None]
    return min(kept, key=lambda sd: abs(means[sd] - CALIBRATION_AIM)) if kept else None  # type: ignore[operator]


def chosen(means: dict[float, float | None]) -> float | None:
    """The nearest rung when its mean lies in AIM_BAND (ends included), else None: then `midpoint` is measured
    (R-054's second amendment, 2 and 3)."""
    sd = nearest(means)
    return sd if sd is not None and AIM_BAND[0] <= means[sd] <= AIM_BAND[1] else None  # type: ignore[operator]


def midpoint(means: dict[float, float | None]) -> float | None:
    """The midpoint of the two neighbouring rungs (by sd) whose means straddle CALIBRATION_AIM, the next rung to
    measure (R-054's second amendment, 3); None when no neighbours straddle it."""
    kept = [(sd, m) for sd, m in sorted(means.items()) if m is not None]
    for (low, a), (high, b) in zip(kept, kept[1:]):
        if (a - CALIBRATION_AIM) * (b - CALIBRATION_AIM) < 0:
            return (low + high) / 2
    return None


def probe(trials: Path, out: Path, day: date, workers: int) -> dict:
    """Seeds 3 to 12 in every arm: each run's lines to `trials`, then the rule evaluated and written to `out`."""
    sds = planted_sd()
    if None in sds.values():
        raise ValueError("T-07: the planted noise sds are not calibrated (scripts/t07.py calibrate, seeds 0 to 2)")
    arms: dict[str, dict[str, list[Seed]]] = {a: {m: [] for m in TARGETS} for a in ("planted", "absent", "real")}
    for runs in measured_all(PROBE_SEEDS, sds, tuple(STREAMS), workers):
        for arm, run, manifest in runs:
            write_seed(trials, run, manifest, day)
            for metric in TARGETS:
                if arm == PLANTED[metric]:
                    arms["planted"][metric].append(numbers(run, metric))
                elif arm in ("absent", "real"):
                    arms[arm][metric].append(numbers(run, metric))
    result = evaluate(arms, split.GROUPS)
    result = {"floor": FLOOR, **result}
    out.write_text(json.dumps({"seeds": list(PROBE_SEEDS), "noise_sd": sds, **result,
                               "seeds_numbers": {a: {m: [x._asdict() for x in v] for m, v in by.items()}
                                                 for a, by in arms.items()}}, indent=1) + "\n")
    return result
