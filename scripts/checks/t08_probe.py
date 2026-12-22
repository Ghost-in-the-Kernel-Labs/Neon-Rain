"""T-08's reproduction probe (R-053 as amended by the ruling tier's third and fourth rounds): one seed's numbers
from a run's grid, the reading R-051 (as amended) gives a seed, and the probe's rule over the planted and absent
arms. `scripts/t08.py probe` runs the seeds; this module only reads numbers, so it is tested on hand-made ones.

"Beyond its sd" is one-sided everywhere (item 1): mean > sd, the group-axis sd of TKH-21's dispersion. The fourth
round: the 80-launch floor is dropped on the synthetic market (item 7 reads the counts without it), fewer than 4 folds
or a group with no defined cell makes a seed undefined, and P2 and A2 average the seeds whose S̄ is defined."""
import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from typing import NamedTuple

from neonrain.harness.dispersion import Dispersion, dispersion
from neonrain.tokenharness import split
from scripts.checks import t08, t08_lines
from scripts.checks import t08_synthetic as ts
from scripts.checks.t08 import LSD, Run

# Decision: R-053 as amended, item 5 (the probe's rule, final; fixed before seeds 3 to 12 were measured)
PROBE_SEEDS = tuple(range(3, 13))  # seeds 0 to 2 are spent (the slow test's)
SECOND_SEEDS = tuple(range(13, 23))  # Decision: R-057 (2) 3 (the second probe, after the real run; the same rule)
ARMS = {"planted": 0.5, "absent": 0.0}  # π, the stable share
P1_AT_LEAST = 8  # planted seeds with L̄ > 0
A1_AT_MOST = 2  # absent seeds with S̄ > its sd
G_AT_MOST = 1  # absent seeds with L̄ > 0 and L̄ > its sd
UNDEFINED_AT_MOST = 2  # undefined seeds in either arm; more returns to the ruling tier
POWER_AT_LEAST = 5  # item 7: planted seeds reading "adds something" or "weak" for a null to close by itself
ITEM7_READS = "without_launch_floor"  # Decision: R-053's second amendment, item 1 (the floor dropped on the probe)
# R-051's thresholds (docs/RESULTS.md "T-08"), unchanged
ADDS_AT_LEAST = 0.02
MIN_LAUNCHES = 80
MIN_FOLDS = 4
CRITERION = "LSS_holder_own"


class Seed(NamedTuple):
    """One seed's numbers: S̄ and its sd, L̄ (`d`, of LSD) and its sd (group axis), S's fold-axis mean, the groups
    with a defined S, the folds, and the launches of the uncapped scored rows."""

    s: float | None
    s_sd: float | None
    d: float | None
    d_sd: float | None
    s_folds: float | None
    groups: int
    folds: int
    launches: int


def beyond(mean: float | None, sd: float | None) -> bool:
    """One-sided: mean > sd; an undefined mean or sd is never beyond (item 5)."""
    return mean is not None and sd is not None and mean > sd


def undefined(seed: Seed, groups: int) -> bool:
    """A seed whose statistic is undefined: S̄, L̄ or either sd missing, or (the fourth round, item 1) R-051's other
    "undecided" clauses: fewer than 4 folds, or a group with no defined cell."""
    return None in (seed.s, seed.s_sd, seed.d, seed.d_sd) or seed.folds < MIN_FOLDS or seed.groups < groups


def numbers(found: Run, groups: int) -> Seed:
    """A seed's numbers from its run's grid."""
    def spread(metric: str) -> Dispersion:
        return dispersion({cell: values[metric] for cell, values in found.statistic.items()})
    s, d = spread(CRITERION), spread(LSD)
    rows = found.scored[CRITERION]
    return Seed(s.groups.mean if s.groups else None, s.groups.sd if s.groups else None,
                d.groups.mean if d.groups else None, d.groups.sd if d.groups else None,
                s.folds.mean if s.folds else None, s.groups.count if s.groups else 0, found.folds,
                rows.select("chain", "launch_id").unique().height)


def reading(seed: Seed, groups: int, launch_floor: int = MIN_LAUNCHES) -> str:
    """R-051's reading as amended by R-053 (2): "undecided", "adds something", "adds nothing" or "weak"."""
    if seed.launches < launch_floor or seed.folds < MIN_FOLDS or seed.groups < groups or seed.s is None:
        return "undecided"
    if seed.s >= ADDS_AT_LEAST and beyond(seed.s, seed.s_sd) and seed.s_folds is not None and seed.s_folds > 0:
        return "adds something"
    if (seed.s <= 0 or not beyond(seed.s, seed.s_sd)) and not beyond(seed.d, seed.d_sd):
        return "adds nothing"  # L̄ > its sd ≥ 0 makes it "weak" instead (R-053 (2))
    return "weak"


def mean_of(values: list[float | None]) -> float | None:
    kept = [v for v in values if v is not None]
    return sum(kept) / len(kept) if kept else None


def defined_count(values: list[float | None]) -> int:
    """How many values a `mean_of` averages (the fourth round, item 3: printed beside each mean)."""
    return sum(1 for v in values if v is not None)


def evaluate(planted: list[Seed], absent: list[Seed], groups: int) -> dict:
    """The probe's rule (item 5) and the finding's counts (items 6 and 7). P2 and A2 average the seeds whose S̄ is
    defined (the fourth round, item 3); an undefined seed counts against P1 and is not beyond for A1 and G."""
    s_planted, s_absent = mean_of([x.s for x in planted]), mean_of([x.s for x in absent])
    ok_planted = [x for x in planted if not undefined(x, groups)]
    ok_absent = [x for x in absent if not undefined(x, groups)]
    checks = {
        "P1": sum(1 for x in ok_planted if x.d is not None and x.d > 0) >= P1_AT_LEAST,
        "P2": s_planted is not None and s_planted > 0,
        "A1": sum(1 for x in ok_absent if beyond(x.s, x.s_sd)) <= A1_AT_MOST,
        "A2": s_planted is not None and s_absent is not None and s_absent < s_planted,
        "G": sum(1 for x in ok_absent if x.d is not None and x.d > 0 and beyond(x.d, x.d_sd)) <= G_AT_MOST}
    undefined_seeds = {arm: len(seeds) - len(ok) for arm, seeds, ok in
                       (("planted", planted, ok_planted), ("absent", absent, ok_absent))}
    readings, counts, power = {}, {}, {}
    # Decision: R-053's second amendment, item 1: the counts are given with R-051's 80-launch floor and without it;
    # item 7 reads them without it (the floor guards the real result against a thin sample)
    for name, floor in (("with_launch_floor", MIN_LAUNCHES), ("without_launch_floor", 0)):
        readings[name] = {arm: [reading(x, groups, floor) for x in seeds] for arm, seeds in
                          (("planted", planted), ("absent", absent))}
        counts[name] = {arm: {r: found.count(r) for r in ("adds something", "weak", "adds nothing", "undecided")}
                        for arm, found in readings[name].items()}
        power[name] = counts[name]["planted"]["adds something"] + counts[name]["planted"]["weak"]
    passes = all(checks[k] for k in ("P1", "P2", "A1", "A2"))
    to_ruling = not passes or not checks["G"] or max(undefined_seeds.values()) > UNDEFINED_AT_MOST
    return {"checks": checks, "passes": passes, "guard_dropped": not checks["G"],
            "undefined_seeds": undefined_seeds, "returns_to_ruling_tier": to_ruling,
            "mean_s": {"planted": s_planted, "absent": s_absent},
            "seeds_averaged": {"planted": defined_count([x.s for x in planted]),
                               "absent": defined_count([x.s for x in absent])},
            "readings": readings, "counts": counts,
            "planted_l_beyond_sd": sum(1 for x in planted if beyond(x.d, x.d_sd)),
            "power": power, "null_closes_by_itself": {k: v >= POWER_AT_LEAST for k, v in power.items()},
            "item7_reads": ITEM7_READS, "item7_null_closes_by_itself": power[ITEM7_READS] >= POWER_AT_LEAST,
            "launches": {"planted": [x.launches for x in planted], "absent": [x.launches for x in absent]},
            "seeds": {"planted": [x._asdict() for x in planted], "absent": [x._asdict() for x in absent]}}


def scratch(path: Path, root: Path) -> Path:
    """A rehearsal's trials path: never under the repository's harness/ (the real trials files, R-052 (C) 8)."""
    resolved = path.resolve()
    if resolved.is_relative_to((root / "harness").resolve()):
        raise ValueError(f"T-08: {path} is under harness/; a rehearsal writes to a scratch trials path (R-052 (C) 8)")
    return resolved


def measured(seed: int, pi: float, warmup_days: int = ts.WARMUP_DAYS) -> tuple[Run, dict[str, str]]:
    """One seed's run on the synthetic market (R-053 (4)'s setup), and its manifest."""
    inputs = ts.synthetic(seed, warmup_days, pi)
    return t08.run(inputs, ts.SYNTHETIC_TARGET, ts.SYNTHETIC_SPANS), inputs.manifest


def measured_all(pairs: list[tuple[int, float, int]], workers: int) -> list[tuple[Run, dict[str, str]]]:
    """`measured` for each (seed, π, warm-up days), side by side in fresh processes (polars's pool does not survive a fork)."""
    if workers <= 1:
        return [measured(*pair) for pair in pairs]
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        return list(pool.map(measured, *zip(*pairs)))


def write_seed(path: Path, found: Run, manifest: dict[str, str], day: date) -> list[int]:
    """A seed's lines, (a)'s and (b)'s under their config hashes, to a scratch trials path (`t08_lines.write`)."""
    runs = t08_lines.hashes(ts.SYNTHETIC_TARGET, ts.SYNTHETIC_SPANS, split.GROUPS, t08.SHRINK, manifest)
    return t08_lines.write(path, found, day=day, horizon=ts.SYNTHETIC_TARGET.H, runs=runs)


def probe(trials: Path, out: Path, day: date, workers: int, second: bool = False) -> dict:
    """Seeds 3 to 12 in both arms (`second`: seeds 13 to 22 at the longer warm-up, R-057 (2) 3): each seed's lines to `trials`, then the rule evaluated and written to `out`."""
    seeds, warmup = (SECOND_SEEDS, ts.SECOND_WARMUP_DAYS) if second else (PROBE_SEEDS, ts.WARMUP_DAYS)
    pairs = [(seed, pi, warmup) for pi in ARMS.values() for seed in seeds]
    arms: dict[float, list[Seed]] = {pi: [] for pi in ARMS.values()}
    for (_, pi, _), (found, manifest) in zip(pairs, measured_all(pairs, workers)):
        write_seed(trials, found, manifest, day)
        arms[pi].append(numbers(found, split.GROUPS))
    result = evaluate(arms[ARMS["planted"]], arms[ARMS["absent"]], split.GROUPS)
    out.write_text(json.dumps({"seeds": list(seeds), "warmup_days": warmup, "arms": ARMS, **result}, indent=1) + "\n")
    return result
