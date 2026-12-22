"""T-15 on the real data (TODO 10.9; docs/RESULTS.md's "T-15", R-066): `base` reads the market, its labels and the live
cells with (a)'s inputs, which is all the power probe sees; `assemble` adds the holder features, checks every input
for a leak and counts; `run_once` runs both models and writes the two lines of Precision 15. The market is T-07's and
T-08's (the launches with incomplete transfers left out whole). The dry report holds counts only: no fit, no score, no
rate of a target. No clock, no network.
"""
import shutil
import tempfile
from datetime import date
from pathlib import Path
from typing import NamedTuple

import polars as pl

from neonrain.harness.trials import HEADER, TrialConflict
from neonrain.tokenharness import scoring, split, trials
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import QUOTE_USD, TokenMarket
from scripts.checks import labelpass, launchfetch, t07, t07_real, t08_real, t15
from scripts.checks.t08_real import REAL_SPANS


class Base(NamedTuple):
    """The market, its label cells, the live cells with their turns and (a)'s inputs, and the launches left out."""

    market: TokenMarket
    cells: pl.DataFrame
    rows: pl.DataFrame
    incomplete: int


def base(windows_dir: Path, quote_path: Path, labels_path: Path, index: Path | None = None) -> Base:
    """What the probe and the run both read; NotReady when a file is missing, changed or not ready."""
    if index is not None:
        t08_real.verify(windows_dir, index, launchfetch.FILES)
    frames = labelpass.read_windows(windows_dir)
    quote = labelpass.read_quote(quote_path) if quote_path.exists() else pl.DataFrame(schema=QUOTE_USD)
    labelled = pl.read_parquet(labels_path) if labels_path.exists() else None
    refused = t08_real.readiness(frames, labelled, quote)
    if refused or labelled is None:
        raise t08_real.NotReady("; ".join(refused))
    market = t08_real.market(frames, labelled, quote)
    cells = tg.labels(market, tg.TargetConfig()).cells
    return Base(market, cells, t15.live_rows(cells, t15.activity(market, cells)),
                len(t08_real.left_out_launches(labelled, market.launches)))


def inputs_of(market: TokenMarket, cells: pl.DataFrame) -> pl.DataFrame:
    """Every input of (b) at each live cell among `cells`; T-07's `features` refuses one stamped after its cell."""
    found = t15.activity(market, cells)
    held = t07.features(market, found.select(scoring.CELL_KEY)).drop(t07.MOMENTUM)
    return found.join(held, on=scoring.CELL_KEY, how="left").sort(scoring.CELL_KEY)


# Decision: R-066 (4), as R-054 amended, 2 (i) (an input that changes when the market is cut at its cell: no run)
def leaks(market: TokenMarket, found: pl.DataFrame, count: int = t07_real.TRUNCATION_CELLS) -> list[str]:
    """Each sampled live cell whose inputs, rebuilt from its launch alone cut at its second, differ from `found`'s."""
    out = []
    for c, ln, t in t07_real.spread(found.select(scoring.CELL_KEY), count):
        here = found.filter((pl.col("chain") == c) & (pl.col("launch_id") == ln) & (pl.col("t") == t))
        cut = t07_real.truncated(t07_real.only(market, (c, ln)), t)
        if not inputs_of(cut, here.select(scoring.CELL_KEY)).equals(here):
            out.append(f"T-15: an input of {c}:{ln} at {t} differs when the market is cut there (a leak)")
    return out


def counts(rows: pl.DataFrame, launches: pl.DataFrame, spans: dict = REAL_SPANS, groups: int = split.GROUPS) -> dict:
    """What the run would read, with no fit: the live cells, their nulls, each input's design-slice cells, and the
    launches of the (fold, group) test cells."""
    horizon, names = tg.TargetConfig().H, t15.INPUTS["holders"]
    first, keys = split.first_created(launches), split.launch_groups(launches, groups)
    design = split.design_slice(rows, first, spans["design"])
    folds = split.folds(first, split.last_observed(launches), horizon, **spans)
    sizes = [scoring.launches_in(split.cell(rows, fold, horizon, keys, g)[1]) for fold in folds for g in range(groups)]
    return {"live_cells": rows.height, "launches": scoring.launches_in(rows), "folds": len(folds),
            "nulls": {n: rows[n].null_count() for n in names},
            "design_cells": {n: design.height - design[n].null_count() for n in names}, "grid_cells": len(sizes),
            "grid_cells_under_floor": sum(n < t07.MIN_CELL_LAUNCHES for n in sizes),
            "least_launches": min(sizes, default=0)}


def assemble(given: Base) -> tuple[dict, pl.DataFrame | None]:
    """The dry report, and the live cells with every input of (b) when nothing is refused."""
    held = inputs_of(given.market, given.rows.select(scoring.CELL_KEY))
    rows = given.rows.join(held.drop(t15.ACTIVITY), on=scoring.CELL_KEY, how="left").sort(scoring.CELL_KEY)
    found = counts(rows, given.market.launches)
    refused = t07_real.short(found) + leaks(given.market, held)
    report = {**found, "incomplete_transfers": given.incomplete, "refused": refused,
              "truncation_cells": min(held.height, t07_real.TRUNCATION_CELLS)}
    return report, None if refused else rows


def largest_share(rows: pl.DataFrame) -> float:
    """The largest launch's share of the scored cells; 0 when there is none."""
    sizes = rows.group_by("chain", "launch_id").len()["len"].to_list()
    return max(sizes) / sum(sizes) if sizes else 0.0


# Decision: R-066, Precision 15 (each line's note, in its order)
def lines(found: t15.Run, incomplete: int) -> list[tuple]:
    """The two statistics' trials lines: (metric, fold-axis mean, dispersion, note)."""
    out: list[tuple] = []
    for metric in t15.TARGETS:
        cells, own = list(found.grid[metric].values()), t15.spread(found, metric, "skill_a").folds
        note = (f"folds={found.folds}; live_cells={found.scored.height}; "
                f"launches={scoring.launches_in(found.scored)}; positive_launches={t15.positives(found, metric)}; "
                f"largest_launch_share={largest_share(found.scored):.4f}; "
                f"skill_a={'undefined' if own is None else format(own.mean, '.4f')}; "
                f"null_holders={sum(c.null_holders for c in cells)}; equal_labels={sum(c.equal_labels for c in cells)}; "
                f"incomplete_transfers={incomplete}")
        s = t15.spread(found, metric)
        out.append((metric, s.folds.mean, s, note) if s.folds else
                   (metric, None, None, f"{note}; undefined: no (fold, group) cell defined (Precision 15)"))
    return out


def config_hash(manifest: dict[str, str]) -> str:
    """(b)'s config hash (TKH-22): every constant of the run is in it."""
    common = {"live": t15.LIVE, "lookback": t07.LOOKBACK, "window": t07.WINDOW, "penalty": t07.PENALTY,
              "iterations": t07.ITERATIONS, "tolerance": t07.TOLERANCE, "quantiles": list(t07.QUANTILES),
              "min_edge_cells": t07.MIN_EDGE_CELLS, "min_cell_launches": t07.MIN_CELL_LAUNCHES,
              "targets": list(t15.TARGETS.values()), "against": list(t15.ACTIVITY)}
    return trials.config_hash(inputs=t15.INPUTS["holders"], target=tg.TargetConfig()._asdict(),
                              split={"groups": split.GROUPS, **REAL_SPANS}, model_name="holders",
                              hyperparameters=common, data_manifest=manifest)


def write(path: Path, built: list[tuple], run: str, day: date, horizon: int) -> list[int]:
    """The lines appended to a copy first, then once to the file; a clash refuses them all and the file is untouched."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "trials.tsv"
        if path.exists():
            shutil.copyfile(path, copy)
        else:
            copy.write_bytes((HEADER + "\n").encode())
        clashes = trials.append_all(copy, run, day, horizon, built)[1]
    if clashes:
        raise TrialConflict(f"T-15: numbers differ from an earlier line for {clashes}; nothing was written")
    return trials.append_all(path, run, day, horizon, built)[0]


def result(found: t15.Run, metric: str) -> dict:
    """One target's reading, with what "T-15" puts beside it: the numbers read, each group's mean, both models' REL and
    the target's rate."""
    rel = {name: t15.spread(found, metric, name).folds for name in ("skill_a", "rel_a", "rel_b")}
    n = t15.numbers(found, metric)
    return {"reading": t15.reading(n), **n._asdict(), "group_means": t15.group_means(found, metric),
            "rate": found.scored[t15.TARGETS[metric]].mean(), "largest_launch_share": largest_share(found.scored),
            "distrust_first": n.s is not None and n.s > 0.15, **{k: v and v.mean for k, v in rel.items()}}


def run_once(rows: pl.DataFrame, given: Base, manifest: dict[str, str], path: Path, day: date) -> dict:
    """T-15's real run, once: both models, the two lines written to `path`, and each target's result."""
    whole = {**manifest, "address_labels": t08_real.labels_hash(given.market.labels)}
    problems = t07_real.manifest_problems(list(whole))
    if problems:
        raise ValueError("T-15: " + "; ".join(problems))
    horizon = tg.TargetConfig().H
    found = t15.run(rows, given.market.launches, horizon, REAL_SPANS)
    counted = write(path, lines(found, given.incomplete), config_hash(whole), day, horizon)
    return {"trials_so_far": counted, **{metric: result(found, metric) for metric in t15.TARGETS}}
