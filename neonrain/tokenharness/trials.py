"""The token harness's trials (TKH-22, TKH-23): a run's config hash, and its lines in harness/token_trials.tsv,
written through the equity `append_trial` unchanged."""
import hashlib
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

from neonrain.harness.dispersion import Dispersion
from neonrain.harness.trials import TrialConflict, append_trial
from neonrain.tokenharness.scoring import METRICS
from neonrain.tokenharness.split import FEW_FOLDS

HARNESS = "token"
HARNESS_VERSION = "1"  # "0" while phase 9 built the harness; step 9.7 (the freeze) set it to "1" (TKH-22)
HASH_DIGITS = 16
TOKEN_TRIALS = Path("harness/token_trials.tsv")
COUNTS = ("launches", "episodes", "cells", "holders", "dropped_no_price", "dropped_no_quote", "dropped_no_holders",
          "dropped_dust_holders", "died_in_window", "rugged_in_window")


# Decision: TKH-22 (HAR-01's canonical JSON of the token keys, "harness": "token" so no equity hash is equalled)
# Copied from neonrain.harness.trials.config_hash and changed: "harness" and "inputs" for "feature_columns", no
# "cost", and this harness's version.
def config_hash(*, inputs: list[str], target: dict, split: dict, model_name: str, hyperparameters: dict,
                data_manifest: dict[str, str]) -> str:
    """The first 16 hex digits of the SHA-256 of a token run's canonical JSON. Inputs are sorted, so their order
    does not change the hash; an input named twice is refused."""
    if len(set(inputs)) != len(inputs):
        raise ValueError("an input is named twice (TKH-22)")
    config = {"harness": HARNESS, "harness_version": HARNESS_VERSION, "inputs": sorted(inputs), "target": target,
              "split": split, "model": {"name": model_name, "hyperparameters": hyperparameters},
              "data_manifest": data_manifest}
    text = json.dumps(config, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()[:HASH_DIGITS]


# Decision: TKH-23 (the note: the sample and dropped counts as name=N joined by "; ", thin_folds, then any failure)
def note(counts: dict[str, int], folds: int, failure: str = "") -> str:
    """`launches=N; episodes=N; cells=N; holders=N` (holders = holder cells), the six counts of TKH-23,
    `thin_folds=N` when there are fewer than four folds, and `failure` if any. A missing count is refused."""
    absent = [name for name in COUNTS if name not in counts]
    if absent:
        raise ValueError(f"the note needs the counts {absent} (TKH-23)")
    parts = [f"{name}={counts[name]}" for name in COUNTS] + ([f"thin_folds={folds}"] if folds < FEW_FOLDS else [])
    return "; ".join(parts + ([failure] if failure else []))


def lines_of(found: dict[str, Dispersion | None], text: str,
             reasons: dict[str, str]) -> list[tuple[str, float | None, Dispersion | None, str]]:
    """Each metric's (metric, mean, dispersion, note) in TKH-23's order: the mean is the fold-axis mean (HAR-09);
    an undefined metric has no mean nor dispersion and its note says `undefined: <reason>`."""
    missing = [metric for metric in METRICS if metric not in found]
    if missing:
        raise ValueError(f"a run writes every metric of TKH-23; missing {missing}")
    lines = []
    for metric in METRICS:
        spread = found[metric]
        mean = None if spread is None or spread.folds is None else spread.folds.mean
        if mean is None and metric not in reasons:
            raise ValueError(f"{metric} is undefined and its reason is not given (TKH-23)")
        said = text if mean is not None else "; ".join(filter(None, [text, f"undefined: {reasons[metric]}"]))
        lines.append((metric, mean, None if mean is None else spread, said))
    return lines


def append_all(path: Path, run: str, day: date, horizon: int,
               lines: list[tuple[str, float | None, Dispersion | None, str]]) -> tuple[list[int], list[str]]:
    """Append every line through the equity `append_trial`; each line's `trials_so_far`, and the conflicting metrics."""
    counted: list[int] = []
    clashes: list[str] = []
    for metric, mean, spread, said in lines:
        try:
            counted.append(append_trial(path, run=run, day=day, horizon=horizon, metric=metric, mean=mean,
                                        dispersion=spread, note=said))
        except TrialConflict:
            clashes.append(metric)
    return counted, clashes


# Decision: TKH-23 (a run's lines checked for conflicts all together, so it is written whole or not at all)
def write_run(path: Path, *, run: str, day: date, horizon: int, found: dict[str, Dispersion | None], text: str,
              reasons: dict[str, str] | None = None) -> list[int]:
    """Append one line per metric of TKH-23, in its order. The lines are first appended to a copy of the file; a
    conflict on any refuses the run (TrialConflict naming them) and leaves the file as it was. `reasons` gives
    each undefined metric's reason. Returns each line's `trials_so_far`."""
    lines = lines_of(found, text, reasons or {})
    with tempfile.TemporaryDirectory() as scratch:
        trial = Path(scratch) / "trials.tsv"
        if path.exists():
            shutil.copyfile(path, trial)
        _, clashes = append_all(trial, run, day, horizon, lines)
    if clashes:
        raise TrialConflict(f"{run} {horizon}: numbers differ from an earlier line with this config hash for "
                            f"{clashes}; nothing was written (TKH-23)")
    return append_all(path, run, day, horizon, lines)[0]
