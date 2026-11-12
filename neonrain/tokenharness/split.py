"""The token harness's grid (TKH-13 to TKH-15): walk-forward folds in seconds after the design slice, purged and
embargoed; held-out launch groups; and the fit stamp with its lookback.

Every time is an Int64 count of seconds (TKH-01). A frame of cells has `chain`, `launch_id` and `t`; rows are only
ever selected by their time and their launch's group, never shuffled (HAR-03, carried).
"""
from typing import NamedTuple

import polars as pl

from neonrain.harness.market import StampRefused
from neonrain.harness.split import ticker_groups

DESIGN = 2_592_000  # D: 30 days of seconds
MIN_TRAIN = DESIGN
STEP = 1_209_600  # 14 days
GROUPS = 5
LOOKBACK = 15_811_200  # L: 183 days (R-043)
FEW_FOLDS = 4  # a run with fewer folds says so beside its numbers


class Fold(NamedTuple):
    """One fold's spans in seconds, each end exclusive: train [a, b), embargo [b, b+E), test [b+E, c)."""

    number: int
    train_start: int
    train_end: int
    test_start: int
    test_end: int


def first_created(launches: pl.DataFrame) -> int:
    """T0, the earliest `created` of the universe (TKH-13); an empty universe is refused."""
    if launches.height == 0:
        raise ValueError("the universe has no launch, so it has no T0 (TKH-13)")
    return int(launches["created"].min())


def last_observed(launches: pl.DataFrame) -> int:
    """The market's `observed_until`, the maximum of the launches' own (TKH-03), which bounds the last fold
    (TKH-13); an empty universe is refused."""
    if launches.height == 0:
        raise ValueError("the universe has no launch, so it has no observed_until (TKH-03)")
    return int(launches["observed_until"].max())


# Decision: TKH-13 (an embargo of at least H; folds after the design slice; a fold only when its test span is labelled)
# Copied from neonrain.harness.split.folds and changed: seconds from T0, the design slice, E ≥ H, the short sample.
def folds(first: int, observed_until: int, horizon: int, embargo: int | None = None, design: int = DESIGN,
          min_train: int = MIN_TRAIN, step: int = STEP, window: int | None = None) -> list[Fold]:
    """The folds of a sample from T0 = `first` to the market's `observed_until` (`last_observed`). With the defaults and H = 86,400 the first is
    train [T0, T0 + D), embargo one day, test 14 days; a sample of 183 days has 10 (TKH-13)."""
    embargo = horizon if embargo is None else embargo
    if embargo < horizon:
        raise ValueError(f"embargo is {embargo}: at least H = {horizon} (TKH-13)")
    if step < 1:
        raise ValueError(f"step is {step}: at least 1")
    if window is not None and window - horizon < min_train:
        raise ValueError(f"window is {window}: at least {min_train + horizon} to keep {min_train} after purging")
    first_end = first + max(design, min_train)
    count = max(0, (observed_until - horizon + 1 - first_end - embargo - step) // step + 1)  # c ≤ observed_until − H + 1
    found: list[Fold] = []
    for number in range(count):
        end = first_end + number * step
        start = first if window is None else end - window
        found.append(Fold(number, start, end, end + embargo, end + embargo + step))
    if not found:
        raise ValueError(f"the sample S = {observed_until - first} s holds no fold (TKH-13)")
    return found


def thin(found: list[Fold]) -> bool:
    """Whether a run has fewer than four folds, which it reports beside its numbers (TKH-13: the fold axis is thin)."""
    return len(found) < FEW_FOLDS


def design_slice(cells: pl.DataFrame, first: int, design: int = DESIGN) -> pl.DataFrame:
    """The cells of the design slice [T0, T0 + D), where ε and every definition chosen on data are chosen (TKH-13)."""
    return cells.filter((pl.col("t") >= first) & (pl.col("t") < first + design))


# Copied from neonrain.harness.split.training and changed: times in seconds, not calendar positions.
def training(cells: pl.DataFrame, fold: Fold, horizon: int) -> pl.DataFrame:
    """The fold's training cells after the purge (TKH-13): t ≥ a and t + H < b."""
    return cells.filter((pl.col("t") >= fold.train_start) & (pl.col("t") + horizon < fold.train_end))


# Copied from neonrain.harness.split.testing and changed: times in seconds, not calendar positions.
def testing(cells: pl.DataFrame, fold: Fold) -> pl.DataFrame:
    """The fold's test cells, never purged: t in [b + E, c) (TKH-13)."""
    return cells.filter((pl.col("t") >= fold.test_start) & (pl.col("t") < fold.test_end))


def launch_key() -> pl.Expr:
    """The launch key `chain:launch_id` (TKH-03) of each row."""
    return pl.concat_str([pl.col("chain"), pl.lit(":"), pl.col("launch_id")])


# Decision: TKH-14 (every launch in one of k groups by the equity group_of, an empty group refused)
def launch_groups(launches: pl.DataFrame, k: int = GROUPS, seed: int = 0) -> dict[str, int]:
    """Every launch key's group, through the equity `ticker_groups` unchanged."""
    return ticker_groups(launches.select(launch_key().alias("key"))["key"].to_list(), k, seed)


# Copied from neonrain.harness.split.cell and changed: launch keys for tickers, seconds for calendar positions.
def cell(rows: pl.DataFrame, fold: Fold, horizon: int, groups: dict[str, int],
         held_out: int) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Grid cell (f, g) of TKH-14: train on fold f's purged training rows of launches not in g, test on its test
    rows of launches in g. Holder cells follow their launch. A launch with no group, or training on fewer than two
    launches, is refused."""
    keyed = rows.with_columns(launch_key().alias("_key"))
    unmapped = sorted(set(keyed["_key"].unique().to_list()) - set(groups))
    if unmapped:
        raise ValueError(f"launches with no group: {unmapped[:5]}")
    held = [key for key, group in groups.items() if group == held_out]
    train = training(keyed, fold, horizon).filter(~pl.col("_key").is_in(held))
    test = testing(keyed, fold).filter(pl.col("_key").is_in(held))
    if train["_key"].n_unique() < 2:
        raise ValueError(f"fold {fold.number}, group {held_out}: training has fewer than two launches (TKH-14)")
    return train.drop("_key"), test.drop("_key")


# Decision: TKH-15 (the fit stamp before b; the fit's lookback no further than a − L)
def check_fit(fit_stamp: int, fit_from: int | None, fold: Fold, held_out: int, lookback: int = LOOKBACK) -> None:
    """Refuse a fit whose stamp is at or after the training end b, or which read a position resolved before
    a − L. `fit_from` is None for a fit that read no resolved position."""
    where = f"fold {fold.number}, group {held_out}"
    if fit_stamp >= fold.train_end:
        raise StampRefused(f"{where}: fit stamp {fit_stamp} is not before the training end {fold.train_end} (TKH-15)")
    if fit_from is not None and fit_from < fold.train_start - lookback:
        raise StampRefused(f"{where}: fit_from {fit_from} is before the lookback a − L = "
                           f"{fold.train_start - lookback} (TKH-15)")
