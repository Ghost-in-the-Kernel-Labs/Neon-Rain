"""TKH-28: the token harness's goldens, its own numbers on one fixed synthetic token market, and what holds them.

`compute` runs the harness (the labels, the launch groups, the folds, every score of TKH-23 and their dispersion, the
config hash) on the market of `CONFIG` at `synthetic.GOLDENS_SEED`, with a model that is not trained: the climatology of
TKH-17 and a fixed hand rule for the chance the price is the top now. It returns each golden's text. `write` records
them in `harness/token_goldens/` beside an index of their SHA-256 and `changed_by`; `check` says every way the
directory and the harness disagree. As HAR-14 says for the equity goldens, a harness change that moves a number either
leaves every golden identical or is written under a decision in force (`write(..., decision=)`). Pure apart from the
files `write` is given (TKH-24).
"""
import json
from pathlib import Path

import polars as pl

from neonrain.harness.dispersion import Dispersion
from neonrain.harness.goldens import dumped, first_difference, in_force, sha256
from neonrain.tokenharness import scoring, split, synthetic, targets, trials
from neonrain.tokenharness.market import TokenMarket
from neonrain.tokenharness.scoring import Frames

CONFIG = synthetic.TokenMarketConfig()  # every parameter at its default
SEED = synthetic.GOLDENS_SEED
TARGET = targets.DEFAULTS
GROUPS = split.GROUPS
GROUP_SEED = 5  # not the default 0, so that leaving it out is seen (as HAR-14's group seed)
MIN_LAUNCHES = 3  # the market has 40 launches, eight to a held-out group: the default 10 would leave every metric undefined
INDEX = "index.json"
FIRST = "9.7"  # who wrote a golden first: the freeze itself
NAME = "hand-rule"
DAY = synthetic.DAY
CELL = scoring.CELL_KEY
HOLDER = scoring.HOLDER_KEY
RULE = {"young_within": DAY, "young_factor": 2.0, "old_factor": 0.5}  # the fixed hand rule of p_top_now


class GoldenChange(Exception):
    """A golden that would change without a decision in force to say why."""


def hand_rule(cells: pl.DataFrame, rate: float) -> list[float]:
    """The fixed rule: a cell within a day of its launch's creation is twice as likely the top now as the training
    rate, any other half as likely, never above 1."""
    young = (cells["t"] - cells["created"]) < RULE["young_within"]
    return [min(rate * (RULE["young_factor"] if y else RULE["old_factor"]), 1.0) for y in young.to_list()]


def model(test: Frames, train: Frames, last_bin: int) -> Frames:
    """What the golden model hands the harness for one grid cell: the climatology of the training cells for every
    part (TKH-17), except p_top_now, which is the hand rule on the rate."""
    clim = scoring.climatology(train, last_bin)
    n, m, vector = test.cells.height, test.holders.height, pl.List(pl.Float64)
    ordered = test.cells.sort(CELL)
    cells = ordered.select(CELL).with_columns(
        pl.Series("p_top_now", hand_rule(ordered, clim.p_top), pl.Float64),
        pl.lit(clim.p_bot).alias("p_bot_now"),
        pl.Series("top_dist", [clim.top] * n, vector), pl.Series("bot_dist", [clim.bot] * n, vector),
        pl.Series("sell_top", [clim.sell_top] * n, vector), pl.Series("sell_bot", [clim.sell_bot] * n, vector))
    holders = test.holders.sort(HOLDER).select(HOLDER).with_columns(
        pl.Series("p_sell", [clim.p_sell] * m, pl.Float64))
    return Frames(cells, holders)


def label_summary(market: TokenMarket, found: targets.Labels) -> dict[str, object]:
    """The labels' counts (TKH-23's sample and dropped counts), the means of their columns, and the universe."""
    cells, holders = found.cells, found.holders
    ends = market.launches.group_by("end_kind").len().sort("end_kind")
    return {"launches_by_end_kind": dict(zip(ends["end_kind"].to_list(), ends["len"].to_list(), strict=True)),
            "sample": targets.sample(cells, holders, TARGET.H), "counts": found.counts,
            "mean_y_top": cells["y_top"].mean(), "mean_y_bot": cells["y_bot"].mean(),
            "mean_j_star": cells["j_star"].mean(), "mean_k_star": cells["k_star"].mean(),
            "rugged_cells": int(cells["rugged_in_window"].sum()), "mean_y_h": holders["y_h"].mean(),
            "rugged_holder_cells": int(holders["rugged_in_window"].sum())}


def spread(found: Dispersion) -> dict[str, object]:
    """A dispersion as plain data: its two axes as dicts (None where undefined), the undefined count and the flag."""
    return {"folds": found.folds._asdict() if found.folds else None,
            "groups": found.groups._asdict() if found.groups else None,
            "undefined_cells": found.undefined_cells, "fits_names": found.fits_names}


def compute() -> dict[str, str]:
    """Each golden's name and text, for the market of CONFIG at SEED (TKH-28)."""
    market, _ = synthetic.build(CONFIG, SEED)
    found = targets.labels(market, TARGET)
    last = targets.last_bin(TARGET)
    keys = split.launch_groups(market.launches, GROUPS, GROUP_SEED)
    folds = split.folds(split.first_created(market.launches), split.last_observed(market.launches), TARGET.H)
    cells: list[dict[str, object]] = []
    grid: dict[tuple[int, int], dict[str, float | None]] = {}
    for fold in folds:
        for group in range(GROUPS):
            train, test = (Frames(*part) for part in zip(
                *(split.cell(frame, fold, TARGET.H, keys, group) for frame in (found.cells, found.holders)),
                strict=True))
            numbers = scoring.scores(test, model(test, train, last), train, last, MIN_LAUNCHES)
            grid[(fold.number, group)] = numbers
            cells.append({"fold": fold.number, "group": group, "train_cells": train.cells.height,
                          "train_holders": train.holders.height, "test_cells": test.cells.height,
                          "test_holders": test.holders.height, "metrics": numbers})
    target = TARGET._asdict()
    layout = {"E": TARGET.H, "D": split.DESIGN, "min_train": split.MIN_TRAIN, "step": split.STEP, "window": None,
              "k": GROUPS, "seed": GROUP_SEED, "min_launches": MIN_LAUNCHES, "L": split.LOOKBACK}
    manifest = {"synthetic": f"seed-{SEED}"}
    config = {"inputs": [], "target": target, "split": layout, "model": {"name": NAME, "hyperparameters": RULE},
              "data_manifest": manifest}
    digest = trials.config_hash(inputs=[], target=target, split=layout, model_name=NAME, hyperparameters=RULE,
                                data_manifest=manifest)
    return {
        "token_labels.json": dumped(label_summary(market, found)),
        "token_splits.json": dumped({"folds": [fold._asdict() for fold in folds],
                                     "groups": dict(sorted(keys.items()))}),
        "token_cells.json": dumped(cells),
        "token_dispersion.json": dumped({name: spread(one) for name, one in scoring.dispersions(grid).items()}),
        "token_config_hash.json": dumped({"config": config, "harness_version": trials.HARNESS_VERSION,
                                          "hash": digest}),
    }


# Copied from neonrain.harness.goldens.entries and index_text, without the baseline goldens held by hash.
def entries(files: dict[str, str], changed_by: dict[str, str]) -> dict[str, dict[str, str]]:
    """The index entry of each golden: its SHA-256 and what last changed it (FIRST or a decision)."""
    return {name: {"sha256": sha256(text), "changed_by": changed_by[name]} for name, text in sorted(files.items())}


def index_text(found: dict[str, dict[str, str]]) -> str:
    """The index: the token harness's version and every golden's entry."""
    return dumped({"harness_version": trials.HARNESS_VERSION, "files": found})


def recorded(directory: Path) -> dict[str, dict[str, str]]:
    """The index's files entry, {} where there is no index."""
    path = directory / INDEX
    return json.loads(path.read_text())["files"] if path.is_file() else {}


# Copied from neonrain.harness.goldens.write and changed: this harness's version and no held goldens.
def write(directory: Path, files: dict[str, str], ghost: str, decision: str | None = None) -> list[str]:
    """Record `files` as the goldens in `directory`; returns the names written or removed. The first write is the
    freeze (FIRST); afterwards a golden added, removed or whose text differs needs `decision`, an R-nnn in force in
    `ghost` (theGhost.md's text), kept in the index. Nothing is written when refused."""
    old = recorded(directory)
    changed = sorted(name for name, text in files.items() if name not in old or (directory / name).read_text() != text)
    removed = sorted(set(old) - set(files))
    if old and (changed or removed) and decision is None:
        raise GoldenChange(f"{', '.join(changed + removed)} would change: pass a decision in force (TKH-28, R-002)")
    if decision is not None and not in_force(ghost, decision):
        raise GoldenChange(f"{decision} is not an entry in force in theGhost.md (TKH-28)")
    by = {name: entry["changed_by"] for name, entry in old.items() if name in files}
    by |= {name: decision if old and decision else FIRST for name in changed}
    directory.mkdir(parents=True, exist_ok=True)
    for name in changed:
        (directory / name).write_text(files[name])
    for name in removed:
        (directory / name).unlink()
    (directory / INDEX).write_text(index_text(entries(files, by)))
    return changed + removed


# Copied from neonrain.harness.goldens.file_problems, with this harness's rule names.
def file_problems(directory: Path, name: str, text: str, entry: dict[str, str] | None) -> list[str]:
    """What is wrong with one golden: missing, unindexed, edited by hand, or not what the harness gives now."""
    path = directory / name
    if not path.is_file():
        return [f"{name} is missing from {directory.name}/ (TKH-28)"]
    held = path.read_text()
    found = [] if entry is not None else [f"{name} is not in {INDEX}"]
    if entry is not None and entry["sha256"] != sha256(held):
        found.append(f"{name} was edited by hand: its hash is not the index's")
    if held != text:
        found.append(f"{name} differs from the harness's output, {first_difference(held, text)} (TKH-28, R-002)")
    return found


# Copied from neonrain.harness.goldens.check, without the baseline goldens held by hash.
def check(directory: Path, files: dict[str, str], ghost: str) -> list[str]:
    """Every disagreement between the goldens on disk and the harness's `files`, [] when there is none."""
    old = recorded(directory)
    found = [] if (directory / INDEX).is_file() else [f"{INDEX} is missing from {directory.name}/ (TKH-28)"]
    for name, text in sorted(files.items()):
        found += file_problems(directory, name, text, old.get(name))
    found += [f"{name} is in {INDEX} and is no golden of the harness" for name in sorted(set(old) - set(files))]
    for name, entry in sorted(old.items()):
        if entry["changed_by"] != FIRST and not in_force(ghost, entry["changed_by"]):
            found.append(f"{name} was changed by {entry['changed_by']}, which is not in force in theGhost.md")
    changed = sorted(name for name, entry in old.items() if entry["changed_by"] != FIRST)
    if changed and int(trials.HARNESS_VERSION) < 2:
        found.append(f"{', '.join(changed)} changed under a decision, and harness_version is still "
                     f"{trials.HARNESS_VERSION} (TKH-22, TKH-28)")
    if (directory / INDEX).is_file():
        version = json.loads((directory / INDEX).read_text())["harness_version"]
        found += [] if version == trials.HARNESS_VERSION else [f"{INDEX} is for harness version {version}"]
    return found
