"""T-08's trials lines (R-052 (B) 2, Precisions 11, 12 and 14 of docs/TOKENHARNESS.md): the notes, (a)'s and (b)'s lines
built from a run's grid, their config hashes, and the write: on a copy first, then once to the file."""
import shutil
import tempfile
from datetime import date
from pathlib import Path
from typing import NamedTuple

import polars as pl

from neonrain.harness.dispersion import Dispersion, dispersion
from neonrain.harness.trials import HEADER, TrialConflict
from neonrain.tokenharness import scoring, split, trials
from neonrain.tokenharness import targets as tg
from scripts.checks.t08 import (DELTA, INPUTS, LSD, MIN_CELL_LAUNCHES, MIN_EDGE_CELLS, MIN_PAST, MOVED, OWN_EDGES,
                                OWN_METRICS, QUANTILES, SHUFFLE_SEEDS, STRATUM, Run)
from scripts.checks.t08_incomplete import phantom_bound

ORDER = (*OWN_METRICS, LSD, MOVED)  # after (b)'s TKH-23 lines: Precision 11's three, Precision 12's, Precision 14's
SAID = {LSD: "Precision 12", MOVED: "Precision 14"}


def own_note(rows: pl.DataFrame, horizon: int, folds: int) -> str:
    """`launches=N; episodes=N; holders=N; wallets=N` over the scored rows, then `thin_folds=N` (Precision 11)."""
    episodes = rows.select("chain", "launch_id", (pl.col("age") // horizon).alias("e")).unique().height
    parts = [f"launches={rows.select('chain', 'launch_id').unique().height}", f"episodes={episodes}",
             f"holders={rows.height}", f"wallets={rows['holder_id'].n_unique()}"]
    return "; ".join(parts + ([f"thin_folds={folds}"] if folds < split.FEW_FOLDS else []))


def moved_note(found: Run) -> str:
    """Precision 14's addition to MOVED's note, over the uncapped scored rows (`LSS_holder_own`'s, every test
    cell): the never-movers' rows and their launches (`phantom_bound`), and the largest launch's rows (R-052 (C) 9)."""
    rows = found.scored["LSS_holder_own"]
    bound = phantom_bound(rows, set(found.never))
    largest = rows.group_by("chain", "launch_id").len()["len"].max() if rows.height else 0
    return (f"never_mover_rows={bound['rows']}/{bound['of_rows']}; "
            f"never_mover_launches={bound['launches']}/{bound['of_launches']}; "
            f"largest_launch_rows={largest}/{rows.height}")


class Lines(NamedTuple):
    """A run's trials lines: (a)'s note, dispersions and undefined reasons for `write_run`, its lines, and (b)'s
    TKH-23 lines followed by the statistics in ORDER."""

    text: str
    spread: dict[str, Dispersion]
    reasons: dict[str, str]
    pooled: list[tuple]
    own: list[tuple]


def lines(found: Run, horizon: int, extra: tuple[str, ...] = ()) -> Lines:
    """Every line of both runs, built from the grid; LSD_holder_own carries the uncapped stratum's note, MOVED its
    own rows' note and `moved_note`. `extra` (the real run's `incomplete_transfers=N`, `incomplete_entries=N`) ends
    every note, before any `undefined:`."""
    sample = tg.sample(found.tested.cells, found.tested.holders, horizon)
    text = "; ".join([trials.note({**found.counts, **sample}, found.folds), *extra])
    built = []
    for grid in (found.pooled, found.own):
        spread = scoring.dispersions(grid)
        reasons = {m: "no (fold, group) cell defined (TKH-21)" for m, s in spread.items() if s.folds is None}
        built.append((dict(spread), reasons, trials.lines_of(dict(spread), text, reasons)))
    own = built[1][2]
    for metric in ORDER:
        spread = dispersion({cell: values[metric] for cell, values in found.statistic.items()})
        rows = found.scored[metric if metric in found.scored else "LSS_holder_own"]
        note = "; ".join([own_note(rows, horizon, found.folds), *([moved_note(found)] if metric == MOVED else []),
                          *extra])
        if spread.folds is None:
            said = SAID.get(metric, "Precision 11")
            own.append((metric, None, None, f"{note}; undefined: no (fold, group) cell defined ({said})"))
        else:
            own.append((metric, spread.folds.mean, spread, note))
    return Lines(text, built[0][0], built[0][1], built[0][2], own)


def hashes(config: tg.TargetConfig, spans: dict, groups: int, weights: dict[str, float],
           manifest: dict[str, str]) -> tuple[str, str]:
    """(a)'s and (b)'s config hashes (TKH-22); the weights and every constant of the run are hyperparameters."""
    common = {"delta": DELTA, "min_past": MIN_PAST, "stratum": list(STRATUM), "quantiles": list(QUANTILES),
              "min_edge_cells": MIN_EDGE_CELLS, "min_cell_launches": MIN_CELL_LAUNCHES}
    target, layout = config._asdict(), {"groups": groups, **spans}
    a = trials.config_hash(inputs=INPUTS, target=target, split=layout, model_name="pooled_hazard",
                           hyperparameters={**common, "shrink_pooled": weights["pooled"]}, data_manifest=manifest)
    b = trials.config_hash(inputs=[*INPUTS, "own_chance"], target=target, split=layout, model_name="own_history",
                           hyperparameters={**common, "shrink_pooled": weights["pooled"], "shrink_own":
                                            weights["own"], "own_edges": list(OWN_EDGES),
                                            "shuffle_seeds": list(SHUFFLE_SEEDS)}, data_manifest=manifest)
    return a, b


# Decision: R-052 (B) 2 (both runs checked on a copy first: any clash writes nothing; then each written once)
def write(path: Path, found: Run, *, day: date, horizon: int, runs: tuple[str, str],
          extra: tuple[str, ...] = ()) -> list[int]:
    """(a)'s lines through `write_run`, then (b)'s with `append_all`; every line is first appended to a copy, and
    a conflict on any refuses both (TrialConflict) and leaves the file byte-identical. Returns (b)'s
    `trials_so_far`; a clash on the file itself, after the copy took every line, is a broken invariant."""
    built = lines(found, horizon, extra)
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / "trials.tsv"
        if path.exists():
            shutil.copyfile(path, copy)
        else:
            copy.write_bytes((HEADER + "\n").encode())
        clashes = trials.append_all(copy, runs[0], day, horizon, built.pooled)[1] + \
            trials.append_all(copy, runs[1], day, horizon, built.own)[1]
    if clashes:
        raise TrialConflict(f"T-08: numbers differ from an earlier line for {clashes}; nothing was written")
    trials.write_run(path, run=runs[0], day=day, horizon=horizon, found=dict(built.spread), text=built.text,
                     reasons=built.reasons)
    counted, clashes = trials.append_all(path, runs[1], day, horizon, built.own)
    assert not clashes, f"T-08: {clashes} clashed on the file after the copy took them"
    return counted
