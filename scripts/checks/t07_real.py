"""T-07's real inputs (TODO 10.5; docs/RESULTS.md's "T-07", R-054): `assemble` builds the market, the harness's labels
and every input of (b) from the universe's windows, the labelling pass's file and SOL's USD series, checks them and
counts them; `run_once` runs both models and writes their lines. `scripts/t07.py real` runs T-07 only with `--run`
and a trials path.

- The market is T-08's (`t08_real.market`: the priced launches, those with incomplete transfers left out whole, R-057
  as amended 2026-11-18). T-07 reads no holder's history, so it has no entries and no histories index.
- **The truncation check on the real market** (R-054 amended, 2 (i); it blocks the run): for TRUNCATION_CELLS label
  cells spread evenly over the cells in time order, every input of (b) is rebuilt from that launch alone, cut to what
  was known at the cell's second, and must equal the one built from the whole market.
- The dry report holds counts only: no model is fitted, and no score or base rate of a target is given.
Pure functions of frames and files given: no clock, no network.
"""
from datetime import date
from pathlib import Path
from typing import NamedTuple

import polars as pl

from neonrain.tokenharness import scoring, split
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import QUOTE_USD, TokenMarket
from scripts.checks import labelpass, launchfetch, t07, t07_lines, t08_real
from scripts.checks.t08_real import REAL_SPANS

# R-057 (4)'s five keys less T-08's histories: T-07 reads none (J-175)
MANIFEST_KEYS = ("universe_index", "quote_usd", "launches_labelled", "address_labels")
TRUNCATION_CELLS = 200
MIN_LAUNCHES = 80  # RESULTS "T-07": scored rows from fewer launches are undecided, not a null
LAUNCH = ["chain", "launch_id"]


class Inputs(NamedTuple):
    """What the run reads: the market, its labels, every input of (b) at each label cell, and the manifest."""

    market: TokenMarket
    labels: tg.Labels
    features: pl.DataFrame
    manifest: dict[str, str]


def manifest_problems(keys: list[str]) -> list[str]:
    """Why `keys` is not exactly MANIFEST_KEYS: each key missing, given twice or extra; empty when it is."""
    missing = [f"missing manifest key {k}" for k in MANIFEST_KEYS if k not in keys]
    twice = [f"manifest key {k} given twice" for k in MANIFEST_KEYS if keys.count(k) > 1]
    return missing + twice + [f"extra manifest key {k}" for k in keys if k not in MANIFEST_KEYS]


def only(market: TokenMarket, key: tuple[str, str]) -> TokenMarket:
    """The market with one launch's rows; the address labels and the USD series whole."""
    mine = (pl.col("chain") == key[0]) & (pl.col("launch_id") == key[1])
    return market._replace(launches=market.launches.filter(mine), venues=market.venues.filter(mine),
                           swaps=market.swaps.filter(mine), transfers=market.transfers.filter(mine))


def truncated(market: TokenMarket, t: int) -> TokenMarket:
    """The market as it stood at second t: the events with time ≤ t, the launches created by then, a launch's end
    unknown before it comes, the venues started by then (R-054 amended, 2 (i))."""
    kept = market.launches.filter(pl.col("created") <= t).with_columns(
        pl.when(pl.col("end") <= t).then(pl.col("end")).otherwise(None).alias("end"))
    keys = kept.select(LAUNCH)
    return market._replace(
        launches=kept, venues=market.venues.join(keys, on=LAUNCH, how="semi").filter(pl.col("start") <= t),
        swaps=market.swaps.join(keys, on=LAUNCH, how="semi").filter(pl.col("time") <= t),
        transfers=market.transfers.join(keys, on=LAUNCH, how="semi").filter(pl.col("time") <= t),
        quote_usd=market.quote_usd.filter(pl.col("time") <= t))


def spread(cells: pl.DataFrame, count: int) -> list[tuple[str, str, int]]:
    """`count` cells at even steps through the cells in time order, the first and the last among them (every cell
    when there are no more than `count`)."""
    keys = list(cells.sort("t", *LAUNCH).select(scoring.CELL_KEY).iter_rows())
    if len(keys) <= count:
        return keys
    return [keys[i * (len(keys) - 1) // (count - 1)] for i in range(count)]


# Decision: R-054 amended, 2 (i) (an input that changes when the market is cut at its cell is a leak: no run)
def leaks(market: TokenMarket, found: pl.DataFrame, cells: pl.DataFrame, count: int = TRUNCATION_CELLS) -> list[str]:
    """Each sampled cell whose inputs, rebuilt from its launch alone cut at its second, differ from `found`'s."""
    out = []
    for c, ln, t in spread(cells, count):
        at = (pl.col("chain") == c) & (pl.col("launch_id") == ln) & (pl.col("t") == t)
        if not t07.features(truncated(only(market, (c, ln)), t), cells.filter(at)).equals(found.filter(at)):
            out.append(f"T-07: an input of {c}:{ln} at {t} differs when the market is cut there (a leak)")
    return out


def counts(inputs: Inputs, spans: dict = REAL_SPANS, groups: int = split.GROUPS) -> dict:
    """What the run would read, with no fit: the cells and their nulls, each input's non-null design-slice cells,
    and over the (fold, group) test cells the launches scored, the cells of the grid under the statistic's floor and
    the least launches of one."""
    launches, horizon = inputs.market.launches, tg.TargetConfig().H
    first, keys = split.first_created(launches), split.launch_groups(launches, groups)
    rows, names = inputs.features, t07.INPUTS["aggregate"]
    design = split.design_slice(rows, first, spans["design"])
    folds = split.folds(first, split.last_observed(launches), horizon, **spans)
    tests = [split.cell(rows, fold, horizon, keys, group)[1] for fold in folds for group in range(groups)]
    sizes = [scoring.launches_in(test) for test in tests]
    scored = pl.concat([t.select(LAUNCH) for t, n in zip(tests, sizes) if n >= t07.MIN_CELL_LAUNCHES] or
                       [rows.select(LAUNCH).clear()])
    return {"cells": rows.height, "launches": rows.select(LAUNCH).unique().height,
            "nulls": {n: rows[n].null_count() for n in names}, "folds": len(folds),
            "design_cells": {n: design[n].len() - design[n].null_count() for n in names},
            "scored_launches": scored.unique().height, "grid_cells": len(sizes),
            "grid_cells_under_floor": sum(n < t07.MIN_CELL_LAUNCHES for n in sizes),
            "least_launches": min(sizes, default=0)}


def short(found: dict) -> list[str]:
    """The counts that stop a run before any line: an input under its design-slice floor (R-054 (2) 1)."""
    return [f"T-07: {name} has {n} design-slice cells, fewer than {t07.MIN_EDGE_CELLS} (R-054 (2) 1)"
            for name, n in found["design_cells"].items() if n < t07.MIN_EDGE_CELLS]


def assemble(windows_dir: Path, quote_path: Path, labels_path: Path | None, manifest: dict[str, str],
             index: Path | None = None) -> tuple[dict, Inputs | None]:
    """The dry assembly's report and the inputs when nothing is refused. With `index` (the universe's), the window
    files are first checked against it."""
    if index is not None:
        t08_real.verify(windows_dir, index, launchfetch.FILES)
    frames = labelpass.read_windows(windows_dir)
    quote = labelpass.read_quote(quote_path) if quote_path.exists() else pl.DataFrame(schema=QUOTE_USD)
    labelled = pl.read_parquet(labels_path) if labels_path is not None and labels_path.exists() else None
    report: dict = {"windows": len(frames.counts), "all_launches": frames.launches.height,
                    "refused": t08_real.readiness(frames, labelled, quote)}
    if report["refused"] or labelled is None:
        return report, None
    market = t08_real.market(frames, labelled, quote)
    labels = tg.labels(market, tg.TargetConfig())
    inputs = Inputs(market, labels, t07.features(market, labels.cells),
                    {**manifest, "address_labels": t08_real.labels_hash(market.labels)})
    found = counts(inputs)
    report |= {"incomplete_transfers": len(t08_real.left_out_launches(labelled, market.launches)), "market": found,
               "undecided_by_count": found["scored_launches"] < MIN_LAUNCHES,
               "contract_swaps": t08_real.contract_swaps(market.swaps, market.labels, market.launches),
               "truncation_cells": len(spread(labels.cells, TRUNCATION_CELLS)),
               "refused": short(found) + leaks(market, inputs.features, labels.cells)}
    return report, None if report["refused"] else inputs


def run_once(inputs: Inputs, trials: Path, day: date, incomplete: int) -> list[int]:
    """T-07's real run, once: both models at the token harness's defaults (REAL_SPANS, the per-cell floor of 10),
    then their lines written to `trials`, every note carrying `incomplete_transfers=N`; ValueError when the
    manifest's keys are not exactly MANIFEST_KEYS. Returns (b)'s `trials_so_far`."""
    problems = manifest_problems(list(inputs.manifest))
    if problems:
        raise ValueError("T-07: " + "; ".join(problems))
    config = tg.TargetConfig()
    found = t07.run(inputs.market, inputs.labels, inputs.features, config, REAL_SPANS)
    runs = t07_lines.hashes(config, REAL_SPANS, split.GROUPS, inputs.manifest)
    return t07_lines.write(trials, found, day=day, horizon=config.H, runs=runs,
                           extra=(f"incomplete_transfers={incomplete}",))
