"""TKH-13 to TKH-15 by hand: folds in seconds after the design slice, the purge checked by brute force over integer
times (independently of the split code), the 10 folds of a 183-day sample, launch groups, and the fit stamp."""
import hashlib
import re

import polars as pl
import pytest

from neonrain.harness.market import StampRefused
from neonrain.tokenharness import split
from neonrain.tokenharness.split import Fold

DAY = 86_400
T0 = 1_700_000_000
D = 30 * DAY
STEP = 14 * DAY


def cells(launches: list[str], times: range, chain: str = "solana") -> pl.DataFrame:
    """One cell per launch per time, as a labels frame would have."""
    pairs = [(chain, launch, t) for launch in launches for t in times]
    return pl.DataFrame(pairs, schema={"chain": pl.String, "launch_id": pl.String, "t": pl.Int64}, orient="row")


def test_a_183_day_sample_has_ten_folds() -> None:
    # S − D − E − H + 1 = 183 d − 30 d − 2 d + 1 s, over 14 days: 10.78…, so 10 folds.
    found = split.folds(T0, T0 + 183 * DAY, DAY)
    assert len(found) == 10
    assert found[0] == Fold(0, T0, T0 + D, T0 + D + DAY, T0 + D + DAY + STEP)
    assert found[9] == Fold(9, T0, T0 + D + 9 * STEP, T0 + D + 9 * STEP + DAY, T0 + D + 10 * STEP + DAY)
    assert found[9].test_end <= T0 + 183 * DAY - DAY + 1 < found[9].test_end + STEP
    assert all(a.test_end == b.test_start for a, b in zip(found, found[1:]))


@pytest.mark.parametrize("days", [33, 46, 47, 60, 100, 183, 365])
def test_the_fold_count_is_the_documents_formula(days: int) -> None:
    sample = days * DAY
    count = (sample - D - DAY - DAY + 1) // STEP
    if count < 1:
        with pytest.raises(ValueError, match=f"S = {sample} s"):
            split.folds(T0, T0 + sample, DAY)
    else:
        assert len(split.folds(T0, T0 + sample, DAY)) == count


def test_a_fold_needs_its_whole_test_span_labelled() -> None:
    # c = T0 + D + H + step must be at most observed_until − H + 1.
    edge = T0 + D + DAY + STEP + DAY - 1
    assert len(split.folds(T0, edge, DAY)) == 1
    with pytest.raises(ValueError, match="holds no fold"):
        split.folds(T0, edge - 1, DAY)


def test_the_design_slice_is_in_no_test_span() -> None:
    found = split.folds(T0, T0 + 183 * DAY, DAY)
    assert min(f.test_start for f in found) >= T0 + D
    rows = cells(["a"], range(T0 - 2, T0 + D + 2))
    assert split.design_slice(rows, T0)["t"].to_list() == list(range(T0, T0 + D))


def test_an_embargo_under_the_horizon_is_refused_and_the_default_is_the_horizon() -> None:
    with pytest.raises(ValueError, match="embargo is 86399"):
        split.folds(T0, T0 + 183 * DAY, DAY, embargo=DAY - 1)
    assert split.folds(T0, T0 + 183 * DAY, DAY)[0].test_start == T0 + D + DAY
    assert split.folds(T0, T0 + 183 * DAY, DAY, embargo=2 * DAY)[0].test_start == T0 + D + 2 * DAY


def test_min_train_longer_than_the_design_slice_moves_the_first_end() -> None:
    assert split.folds(T0, T0 + 183 * DAY, DAY, min_train=40 * DAY)[0].train_end == T0 + 40 * DAY


def test_a_rolling_window_starts_w_before_the_end_and_must_keep_min_train() -> None:
    found = split.folds(T0, T0 + 183 * DAY, DAY, window=D + DAY)
    assert [f.train_start for f in found[:2]] == [T0 + D - (D + DAY), T0 + D + STEP - (D + DAY)]
    with pytest.raises(ValueError, match="window"):
        split.folds(T0, T0 + 183 * DAY, DAY, window=D + DAY - 1)


def test_fewer_than_four_folds_is_thin() -> None:
    assert split.thin(split.folds(T0, T0 + 60 * DAY, DAY))  # 2 folds
    assert not split.thin(split.folds(T0, T0 + D + 2 * DAY + 4 * STEP - 1, DAY))  # exactly 4


def test_the_purge_by_hand() -> None:
    fold = Fold(0, 100, 200, 210, 250)
    kept = split.training(cells(["a"], range(90, 260)), fold, 10)["t"].to_list()
    assert kept == list(range(100, 190))  # t + 10 < 200: 189 stays, 190 goes
    assert split.testing(cells(["a"], range(90, 260)), fold)["t"].to_list() == list(range(210, 250))


def crossing(rows: pl.DataFrame, fold: Fold, horizon: int) -> int:
    """Training labels whose window (t, t + H], walked second by second, reaches b, or whose t is before a."""
    count = 0
    for t in rows["t"].to_list():
        late = any(s >= fold.train_end for s in range(t + 1, t + horizon + 1))
        count += late or t < fold.train_start
    return count


@pytest.mark.parametrize("window", [None, 16])
def test_no_purged_training_label_crosses_the_embargo_by_brute_force(window: int | None) -> None:
    horizon = 3
    rows = cells(["a", "b", "c"], range(100, 160))
    found = split.folds(100, 159, horizon, design=10, min_train=10, step=5, window=window)
    assert len(found) == 8
    for fold in found:
        unpurged = rows.filter(pl.col("t") < fold.train_end)
        assert crossing(unpurged, fold, horizon) > 0
        train = split.training(rows, fold, horizon)
        assert crossing(train, fold, horizon) == 0
        test = split.testing(rows, fold)
        assert test.height == 3 * (fold.test_end - fold.test_start)
        assert train["t"].max() + horizon < test["t"].min()


def test_launch_groups_are_the_equity_hash_of_the_launch_key() -> None:
    launches = pl.DataFrame({"chain": ["solana"] * 12, "launch_id": [f"L{n}" for n in range(12)]})
    found = split.launch_groups(launches, 3, 7)
    expected = {f"solana:L{n}": int(hashlib.sha256(f"7:solana:L{n}".encode()).hexdigest(), 16) % 3 for n in range(12)}
    assert found == expected
    with pytest.raises(ValueError, match="empty"):
        split.launch_groups(launches.head(1), 3, 7)


def test_a_grid_cell_trains_on_other_launches_and_tests_on_its_own() -> None:
    names = [f"L{n}" for n in range(12)]
    groups = split.launch_groups(pl.DataFrame({"chain": ["solana"] * 12, "launch_id": names}), 2, 0)
    rows = cells(names, range(100, 160)).with_columns(pl.lit("h1").alias("holder_id"))
    fold = Fold(0, 100, 120, 125, 140)
    train, test = split.cell(rows, fold, 3, groups, 1)
    assert {groups[f"solana:{n}"] for n in train["launch_id"].to_list()} == {0}
    assert {groups[f"solana:{n}"] for n in test["launch_id"].to_list()} == {1}
    assert train.columns == rows.columns and train["t"].max() == 116 and test["t"].min() == 125


def test_a_grid_cell_refuses_an_unmapped_launch_and_thin_training() -> None:
    fold = Fold(0, 100, 120, 125, 140)
    with pytest.raises(ValueError, match="no group"):
        split.cell(cells(["a", "b"], range(100, 140)), fold, 3, {"solana:a": 0}, 0)
    with pytest.raises(ValueError, match="fewer than two launches"):
        split.cell(cells(["a", "b"], range(100, 140)), fold, 3, {"solana:a": 0, "solana:b": 1}, 1)


def test_the_fit_stamp_must_be_before_b_and_fit_from_within_the_lookback() -> None:
    fold = Fold(3, 1_000_000, 2_000_000, 2_086_400, 3_000_000)
    split.check_fit(1_999_999, 1_000_000 - split.LOOKBACK, fold, 2)
    split.check_fit(1_999_999, None, fold, 2)
    with pytest.raises(StampRefused, match="fold 3, group 2: fit stamp 2000000"):
        split.check_fit(2_000_000, None, fold, 2)
    with pytest.raises(StampRefused, match="fold 3, group 2: fit_from"):
        split.check_fit(1_999_999, 1_000_000 - split.LOOKBACK - 1, fold, 2)


def test_the_lookback_is_183_days() -> None:
    assert split.LOOKBACK == 183 * DAY


def test_the_last_fold_uses_the_markets_observed_until_the_launches_maximum() -> None:
    # Each launch is observed to its own age; the market's observed_until is the latest of them (TKH-03).
    launches = pl.DataFrame({"created": [T0, T0 + DAY], "observed_until": [T0 + 7 * DAY, T0 + 183 * DAY]})
    assert split.last_observed(launches) == T0 + 183 * DAY
    assert len(split.folds(split.first_created(launches), split.last_observed(launches), DAY)) == 10
    with pytest.raises(ValueError, match="no launch"):
        split.last_observed(launches.head(0))


def test_t0_is_the_earliest_created() -> None:
    assert split.first_created(pl.DataFrame({"created": [5, 3, 9]})) == 3
    with pytest.raises(ValueError, match="no launch"):
        split.first_created(pl.DataFrame({"created": []}, schema={"created": pl.Int64}))


def refusal(text: str) -> str:
    """A pattern that matches this exact message and nothing around it."""
    return "^" + re.escape(text) + "$"


def test_the_empty_universe_refusals_say_exactly_what_they_refuse() -> None:
    empty = pl.DataFrame({"created": [], "observed_until": []}, schema={"created": pl.Int64, "observed_until": pl.Int64})
    with pytest.raises(ValueError, match=refusal("the universe has no launch, so it has no T0 (TKH-13)")):
        split.first_created(empty)
    with pytest.raises(ValueError, match=refusal("the universe has no launch, so it has no observed_until (TKH-03)")):
        split.last_observed(empty)


def test_a_step_of_one_second_is_allowed_and_a_step_of_none_is_refused_with_its_value() -> None:
    assert [f.test_end - f.test_start for f in split.folds(100, 160, 3, design=10, min_train=10, step=1)][:2] == [1, 1]
    with pytest.raises(ValueError, match=refusal("step is 0: at least 1")):
        split.folds(100, 160, 3, design=10, min_train=10, step=0)


def test_a_window_too_short_names_the_least_it_may_be() -> None:
    with pytest.raises(ValueError, match=refusal(f"window is {D + DAY - 1}: at least {D + DAY} to keep {D} after purging")):
        split.folds(T0, T0 + 183 * DAY, DAY, window=D + DAY - 1)


def test_the_default_launch_groups_are_five_with_seed_zero() -> None:
    names = [f"L{n}" for n in range(40)]
    found = split.launch_groups(pl.DataFrame({"chain": ["solana"] * 40, "launch_id": names}))
    expected = {f"solana:{n}": int(hashlib.sha256(f"0:solana:{n}".encode()).hexdigest(), 16) % 5 for n in names}
    assert found == expected and set(found.values()) == set(range(5))


def test_unmapped_launches_are_named_five_at_most_sorted() -> None:
    rows = cells(list("gfedcba"), range(100, 110))
    with pytest.raises(ValueError, match=refusal("launches with no group: ['solana:a', 'solana:b', 'solana:c', "
                                                 "'solana:d', 'solana:e']")):
        split.cell(rows, Fold(0, 100, 120, 125, 140), 3, {}, 0)


def test_training_on_exactly_two_launches_is_enough() -> None:
    fold = Fold(0, 100, 120, 125, 140)
    train, test = split.cell(cells(["a", "b", "c"], range(100, 140)), fold, 3, {"solana:a": 0, "solana:b": 0, "solana:c": 1}, 1)
    assert sorted(set(train["launch_id"].to_list())) == ["a", "b"] and set(test["launch_id"].to_list()) == {"c"}


def test_a_lookback_refusal_names_a_minus_l() -> None:
    fold = Fold(3, 1_000_000, 2_000_000, 2_086_400, 3_000_000)
    where = f"fold 3, group 2: fit_from {1_000_000 - split.LOOKBACK - 1} is before the lookback a − L = "
    with pytest.raises(StampRefused, match=refusal(where + f"{1_000_000 - split.LOOKBACK} (TKH-15)")):
        split.check_fit(1_999_999, 1_000_000 - split.LOOKBACK - 1, fold, 2)
