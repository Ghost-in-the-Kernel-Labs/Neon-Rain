"""T-07's trials lines (R-054 (2) 7, Precision 13 of docs/TOKENHARNESS.md): (a)'s and (b)'s lines built from a run's
grid, their config hashes, and the write: on a copy first, then once to the file; and the scratch path a rehearsal
writes to (never the repository's harness/)."""
import shutil
import tempfile
from datetime import date
from pathlib import Path
from typing import NamedTuple

from neonrain.harness.dispersion import Dispersion, dispersion
from neonrain.harness.trials import HEADER, TrialConflict
from neonrain.tokenharness import scoring, trials
from neonrain.tokenharness import targets as tg
from scripts.checks.t07 import (INPUTS, ITERATIONS, LOOKBACK, MIN_CELL_LAUNCHES, MIN_EDGE_CELLS, PENALTY, QUANTILES,
                                TARGETS, TOLERANCE, WINDOW, Run)


class Lines(NamedTuple):
    """A run's trials lines: (a)'s note, dispersions and undefined reasons for `write_run`, its lines, and (b)'s
    TKH-23 lines followed by the two statistics in Precision 13's order."""

    text: str
    spread: dict[str, Dispersion]
    reasons: dict[str, str]
    momentum: list[tuple]
    aggregate: list[tuple]


def lines(found: Run, horizon: int, extra: tuple[str, ...] = ()) -> Lines:
    """Every line of both runs, built from the grid; the two statistics carry the run's note and the null counts.
    `extra` (the real run's `incomplete_transfers=N`) ends every note, before any `undefined:`."""
    sample = tg.sample(found.tested.cells, found.tested.holders, horizon)
    plain = trials.note({**found.counts, **sample}, found.folds)
    text = "; ".join([plain, *extra])
    built = []
    for grid in (found.momentum, found.aggregate):
        spread = scoring.dispersions(grid)
        reasons = {m: "no (fold, group) cell defined (TKH-21)" for m, s in spread.items() if s.folds is None}
        built.append((dict(spread), reasons, trials.lines_of(dict(spread), text, reasons)))
    own = built[1][2]
    for metric in TARGETS:
        equal = found.nulls.get(f"equal_labels_{metric}", 0)  # only when N > 0 (Precision 13, R-054 as amended)
        note = "; ".join([plain, *(f"{k}={found.nulls[k]}" for k in ("null_momentum", "null_aggregate")),
                          *([f"equal_labels={equal}"] if equal else []), *extra])
        spread = dispersion({cell: values[metric] for cell, values in found.statistic.items()})
        if spread.folds is None:
            own.append((metric, None, None, f"{note}; undefined: no (fold, group) cell defined (Precision 13)"))
        else:
            own.append((metric, spread.folds.mean, spread, note))
    return Lines(text, built[0][0], built[0][1], built[0][2], own)


def hashes(config: tg.TargetConfig, spans: dict, groups: int, manifest: dict[str, str],
           floor: int = MIN_CELL_LAUNCHES) -> tuple[str, str]:
    """(a)'s and (b)'s config hashes (TKH-22); every constant of the run is a hyperparameter, the per-cell floor
    the run's own."""
    common = {"lookback": LOOKBACK, "window": WINDOW, "penalty": PENALTY, "iterations": ITERATIONS,
              "tolerance": TOLERANCE, "quantiles": list(QUANTILES), "min_edge_cells": MIN_EDGE_CELLS,
              "min_cell_launches": floor}
    target, layout = config._asdict(), {"groups": groups, **spans}
    return tuple(trials.config_hash(inputs=names, target=target, split=layout, model_name=name,  # type: ignore
                                    hyperparameters=common, data_manifest=manifest) for name, names in INPUTS.items())


# Decision: R-054 (2) 7, as R-052 (B) 2 (both runs checked on a copy first: any clash writes nothing; then once)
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
        clashes = trials.append_all(copy, runs[0], day, horizon, built.momentum)[1] + \
            trials.append_all(copy, runs[1], day, horizon, built.aggregate)[1]
    if clashes:
        raise TrialConflict(f"T-07: numbers differ from an earlier line for {clashes}; nothing was written")
    trials.write_run(path, run=runs[0], day=day, horizon=horizon, found=dict(built.spread), text=built.text,
                     reasons=built.reasons)
    counted, clashes = trials.append_all(path, runs[1], day, horizon, built.aggregate)
    assert not clashes, f"T-07: {clashes} clashed on the file after the copy took them"
    return counted


def scratch(path: Path, root: Path) -> Path:
    """A rehearsal's trials path: never under the repository's harness/ (the real trials files, R-052 (C) 8)."""
    resolved = path.resolve()
    if resolved.is_relative_to((root / "harness").resolve()):
        raise ValueError(f"T-07: {path} is under harness/; a rehearsal writes to a scratch trials path (R-052 (C) 8)")
    return resolved
