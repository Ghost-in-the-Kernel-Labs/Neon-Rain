"""J-132: rugs refuses a launch whose qualifying prints' times step back in place order (height, index).

TKH-02 lets a chain's raw time step back and the chain frames do not apply `running_time`; `rugs` bisects a launch's
print times, so a step-back stops the run, naming the launch, instead of giving wrong lookups. Equal times pass, and
the rows of a launch in order are what they were. Hand-built fixtures of `test_chain_rugs` (one launch L1, 1 USD a SOL).
"""
import re

import polars as pl
import pytest

from neonrain.chain import rugs
from test_chain_rugs import FALL, OPEN, build, creator_sells, found

ROW = {"chain": "solana", "launch_id": "L1"}


def message(later: int, earlier: int) -> str:
    """The whole error text for a print at `later` after one at `earlier`, as a pattern."""
    return re.escape(f"rugs: launch solana/L1: a qualifying print at {later} follows one at {earlier} in (height, "
                     "index) order: the raw time steps back (TKH-02), so Track.times is unsorted (J-132)")


def test_times_in_place_order_pass_unchanged_and_equal_times_pass() -> None:
    for times in ([], [5], [5, 5], [1, 2, 2, 3], [7, 7, 7]):
        assert rugs.in_place_order(ROW, list(times)) == times


@pytest.mark.parametrize(("times", "later", "earlier"), [([2, 1], 1, 2), ([1, 3, 3, 2], 2, 3), ([1, 2, 3, 0], 0, 3)])
def test_a_step_back_anywhere_raises_naming_the_launch_and_both_times(times: list[int], later: int,
                                                                        earlier: int) -> None:
    with pytest.raises(ValueError, match=f"^{message(later, earlier)}$"):
        rugs.in_place_order(ROW, times)


def stepped(trades: list[tuple], position: int, time: int) -> pl.DataFrame:
    """The market of the trades with swap `position`'s time set to `time` and its height (place) left as it was."""
    made = build(trades, check=False)
    swaps = made.swaps.with_columns(pl.when(pl.col("index") == position).then(time).otherwise(pl.col("time"))
                                    .cast(pl.Int64).alias("time"))
    return rugs.rugs(made.launches, made.venues, swaps, made.transfers, made.labels, made.quote_usd, {"L1": {"CRE"}})


def test_a_launch_whose_print_steps_back_stops_the_rugs_run() -> None:
    # the first sell (height 3000) is stamped 1990, before the opening print at 2000 (height 2000)
    with pytest.raises(ValueError, match=f"^{message(1990, 2000)}$"):
        stepped(creator_sells(FALL), 1, 1990)


def test_a_print_at_the_time_of_the_one_before_it_passes_and_the_rows_are_unchanged() -> None:
    # the first sell stamped 2000, the opening print's second, at a later height: the dump is found as before
    assert stepped(creator_sells(FALL), 1, 2000).select("kind", "rug_time", "detected", "insider").rows() == [
        ("insider_dump", 2000, 3200, True)]
    assert found(creator_sells(FALL)) == [("insider_dump", 2000, 3200, True)]
    assert found([OPEN, (3000, "O1", "sell", 250.0, 20.0)]) == [("collapse", 2000, 3000, False)]
