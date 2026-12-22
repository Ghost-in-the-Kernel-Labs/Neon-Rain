"""T-15's power probe (docs/RESULTS.md's "T-15", R-066 (5), its rule written before any seed runs): the real market's
live cells, labels and activity, with stand-ins for the five holder inputs; no real holder feature is read here.

The arms: `absent`, the five are seeded standard normal noise; `planted_top` and `planted_bot`, supply in profit is
the target's label plus normal noise of that target's sd, the other four noise, each read on its own target. The sd is
the smallest rung of SD_LADDER whose mean S over seeds 0 to 2 is at or below CEILING (none: the largest), then seeds 3
to 12 run once. "Beyond its sd" is one-sided. Pure functions of the rows given: no clock, no file.
"""
import numpy as np
import polars as pl

from neonrain.actors.aggregates import FEATURES
from scripts.checks import t15
from scripts.checks.t15 import TARGETS, Numbers

# Decision: R-066 (5) (the probe's rule, fixed before any seed runs; nothing tuned on a failure)
CALIBRATION_SEEDS = (0, 1, 2)
PROBE_SEEDS = tuple(range(3, 13))
SD_LADDER = (1.0, 1.5, 2.0, 3.0, 4.0, 6.0)
CEILING = 0.04
ABSENT_AT_MOST = 2
POWER_AT_LEAST = 5
STREAMS = {"absent": 0, "BSS_turn_top": 1, "BSS_turn_bot": 2}  # each arm's noise stream; a planted arm by its metric
PLANTED_INPUT = "supply_in_profit"


def stand_ins(rows: pl.DataFrame, arm: str, seed: int, sd: float) -> pl.DataFrame:
    """`rows` with the five holder inputs as the arm's seeded stand-ins; a holder input already there is refused."""
    held = [name for name in FEATURES if name in rows.columns]
    if held:
        raise ValueError(f"T-15: the probe was given real holder inputs: {held}")
    noise = np.random.default_rng([seed, STREAMS[arm]]).standard_normal((rows.height, len(FEATURES)))
    columns = {name: noise[:, i] for i, name in enumerate(FEATURES)}
    if arm != "absent":
        columns[PLANTED_INPUT] = rows[TARGETS[arm]].to_numpy() + sd * columns[PLANTED_INPUT]
    return rows.with_columns([pl.Series(name, values, pl.Float64) for name, values in columns.items()])


def measured(rows: pl.DataFrame, launches: pl.DataFrame, horizon: int, spans: dict, arm: str, seed: int,
             sd: float) -> dict[str, Numbers]:
    """One arm of one seed: each target's numbers."""
    found = t15.run(stand_ins(rows, arm, seed, sd), launches, horizon, spans)
    return {metric: t15.numbers(found, metric) for metric in TARGETS}


def mean_of(values: list[float | None]) -> float | None:
    """The mean of the defined values; None when there is none."""
    kept = [v for v in values if v is not None]
    return sum(kept) / len(kept) if kept else None


def chosen(means: dict[float, float | None]) -> float:
    """The smallest rung whose mean S is at or below CEILING; the largest rung when none is."""
    fit = [sd for sd, mean in sorted(means.items()) if mean is not None and mean <= CEILING]
    return fit[0] if fit else max(means)


def beyond(n: Numbers) -> bool:
    return n.s is not None and n.s_sd is not None and n.s > n.s_sd


def evaluate(planted: list[Numbers], absent: list[Numbers]) -> dict:
    """The rule on one target: at most ABSENT_AT_MOST absent seeds beyond their sd, the planted mean above the absent
    one, each arm's readings, and the power: the planted seeds that read "adds something" or "weak"."""
    s_planted, s_absent = mean_of([n.s for n in planted]), mean_of([n.s for n in absent])
    late = sum(beyond(n) for n in absent)
    read = {name: [t15.reading(n) for n in seeds] for name, seeds in (("planted", planted), ("absent", absent))}
    above = s_planted is not None and s_absent is not None and s_planted > s_absent
    return {"passes": late <= ABSENT_AT_MOST and above, "absent_beyond_sd": late,
            "mean_s": {"planted": s_planted, "absent": s_absent},
            "readings": {name: {r: found.count(r) for r in t15.READINGS} for name, found in read.items()},
            "power": sum(r in ("adds something", "weak") for r in read["planted"])}


def verdict(targets: dict[str, dict]) -> dict:
    """Over both targets: the probe passes when each does; the run is allowed when it passes and the power is at least
    POWER_AT_LEAST on one; the targets whose "adds nothing" closes nothing."""
    passes, power = all(t["passes"] for t in targets.values()), {m: t["power"] for m, t in targets.items()}
    return {"passes": passes, "power": power,
            "run_allowed": passes and any(p >= POWER_AT_LEAST for p in power.values()),
            "null_closes_nothing": [m for m, p in power.items() if p < POWER_AT_LEAST]}


def calibrate(rows: pl.DataFrame, launches: pl.DataFrame, horizon: int, spans: dict) -> dict[str, dict]:
    """Each target's mean planted S over seeds 0 to 2 on every rung, and the sd chosen."""
    out = {}
    for metric in TARGETS:
        means = {sd: mean_of([measured(rows, launches, horizon, spans, metric, seed, sd)[metric].s
                              for seed in CALIBRATION_SEEDS]) for sd in SD_LADDER}
        out[metric] = {"means": means, "sd": chosen(means)}
    return out


def probe(rows: pl.DataFrame, launches: pl.DataFrame, horizon: int, spans: dict) -> dict:
    """The calibration, then seeds 3 to 12 in the absent arm and each planted arm, and the rule's answer."""
    scale = calibrate(rows, launches, horizon, spans)
    absent = [measured(rows, launches, horizon, spans, "absent", seed, 0.0) for seed in PROBE_SEEDS]
    found, seeds = {}, {}
    for metric in TARGETS:
        planted = [measured(rows, launches, horizon, spans, metric, seed, scale[metric]["sd"])[metric]
                   for seed in PROBE_SEEDS]
        found[metric] = evaluate(planted, [n[metric] for n in absent])
        seeds[metric] = {"planted": [n._asdict() for n in planted], "absent": [n[metric]._asdict() for n in absent]}
    return {**verdict(found), "calibration": scale, "targets": found, "seeds": seeds}
