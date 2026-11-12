"""TKH-01 to TKH-05: time and the key, the running maximum, the frames, holdings, the input stamps; each rule, broken
on purpose, is refused with its message."""
import polars as pl
import pytest

from neonrain.harness.market import LayoutRefused, StampRefused
from neonrain.tokenharness.market import (
    TokenMarket,
    check_token_market,
    check_token_stamps,
    holdings,
    running_time,
    strictly_earlier,
)
from tkh_frames import market, move, swap

LAUNCH = ("solana", "L1", 1000, None, "alive", 5000)
VENUES = [("solana", "L1", "C", "curve", 0, 1000, "SOL"), ("solana", "L1", "P", "pool", 1, 2000, "SOL")]


def honest() -> TokenMarket:
    """One live launch: a curve, a pool from 2000, two buys and a sell, their transfers, two labels, a USD series."""
    swaps = [swap(1100, 1, "A", "buy", 100.0, 1.0, "C"), swap(1100, 2, "B", "buy", 50.0, 0.5, "C"),
             swap(2100, 0, "A", "sell", 40.0, 0.5, "P")]
    transfers = [move(1000, 0, None, "curve", 1000.0), move(1100, 1, "curve", "A", 100.0),
                 move(1100, 2, "curve", "B", 50.0), move(2000, 0, "curve", "pool", 850.0),
                 move(2100, 0, "A", "pool", 40.0), move(2200, 0, "B", "cex", 10.0)]
    labels = [("solana", "curve", "pool"), ("solana", "pool", "pool"), ("solana", "cex", "exchange")]
    return market([LAUNCH], VENUES, swaps, transfers, labels, [("SOL", 900, 100.0), ("SOL", 3000, 120.0)])


def broken(name: str, change: pl.DataFrame) -> TokenMarket:
    """The honest market with one frame replaced."""
    return honest()._replace(**{name: change})


def refused(found: TokenMarket) -> str:
    """The message check_token_market refuses with."""
    with pytest.raises(LayoutRefused) as caught:
        check_token_market(found)
    return str(caught.value)


def test_place_orders_by_time_then_key_and_never_across_chains() -> None:
    cell = ("solana", 50, 3)
    assert strictly_earlier(9, ("solana", 99, 0), 10, cell)  # an earlier second, whatever its key
    assert not strictly_earlier(11, ("solana", 1, 0), 10, cell)
    assert strictly_earlier(10, ("solana", 50, 2), 10, cell) and not strictly_earlier(10, ("solana", 50, 3), 10, cell)
    assert not strictly_earlier(10, ("ethereum", 1, 0), 10, cell)  # two chains' same second has no order
    assert not strictly_earlier(10, None, 10, cell)
    assert strictly_earlier(10, ("ethereum", 1, 0), 10, None) and strictly_earlier(10, None, 10, None)  # ⊤: s ≤ t


def test_running_time_is_the_running_maximum_and_counts_the_blocks_moved() -> None:
    assert running_time([1, 2, 3, 4, 5], [10, None, 9, 12, 12]) == ([10, 10, 10, 12, 12], 2)
    assert running_time([7], [3]) == ([3], 0)
    assert running_time([], []) == ([], 0)


@pytest.mark.parametrize(("heights", "times", "message"), [
    ([1, 1], [5, 6], "heights are not strictly ascending: 1 follows 1"),
    ([2, 1], [5, 6], "heights are not strictly ascending: 1 follows 2"),
    ([1, 2], [None, 6], "block 1 has no raw time: start from an earlier height"),
])
def test_running_time_refuses_a_bad_chain(heights: list[int], times: list[int | None], message: str) -> None:
    with pytest.raises(LayoutRefused, match=message):
        running_time(heights, times)


def test_the_honest_market_holds() -> None:
    check_token_market(honest())


def test_a_frame_with_an_extra_column_or_a_wrong_type_is_refused() -> None:
    plus = honest().labels.with_columns(pl.lit(1, pl.Int64).alias("note"))
    assert refused(broken("labels", plus)).startswith("labels frame has columns ['chain', 'address', 'class', 'note']")
    cast = honest().swaps.with_columns(pl.col("time").cast(pl.Int32))
    assert refused(broken("swaps", cast)) == "swaps frame's time column is Int32, expected Int64"


def test_a_null_where_none_is_allowed_is_refused_and_the_nullable_columns_may_be_null() -> None:
    nulled = honest().swaps.with_columns(pl.when(pl.col("time") == 2100).then(None).otherwise("holder_id")
                                         .alias("holder_id"))
    assert refused(broken("swaps", nulled)) == "swaps frame refused at row ('solana', 2100, 2100, 0): holder_id is null"


@pytest.mark.parametrize(("frame", "change", "message"), [
    ("launches", pl.col("chain").str.to_uppercase(), "launches frame refused at row ('SOLANA', 'L1'): chain is not lowercase"),
    ("launches", pl.lit("dead").alias("end_kind"),
     "launches frame refused at row ('solana', 'L1'): end is null exactly when end_kind is alive"),
    ("launches", pl.lit("gone").alias("end_kind"),
     "launches frame refused at row ('solana', 'L1'): end_kind is not alive, dead or rugged"),
    ("launches", pl.lit(900, pl.Int64).alias("observed_until"),
     "launches frame refused at row ('solana', 'L1'): observed_until is before created"),
    ("venues", pl.when(pl.col("order") == 1).then(2).otherwise("order").alias("order"),
     "venues frame refused at row ('solana', 'L1', 2): order is not 0, 1, ... with no gap"),
    ("venues", pl.when(pl.col("order") == 1).then(1000).otherwise("start").alias("start"),
     "venues frame refused at row ('solana', 'L1', 1): start is not after the previous venue's start"),
    ("venues", pl.lit(1001, pl.Int64).alias("start"), "venues frame refused at row ('solana', 'L1', 0): venue 0 does not start at created"),
    ("venues", pl.lit("curve").alias("kind"), "venues frame refused at row ('solana', 'L1', 1): a curve that is not venue 0"),
    ("venues", pl.lit("V").alias("venue_id"), "venues frame refused at row ('solana', 'L1', 0): the venue appears twice"),
    ("swaps", pl.lit("hold").alias("side"), "swaps frame refused at row ('solana', 1100, 1100, 1): side is not buy or sell"),
    ("swaps", pl.lit(0.0).alias("token_amount"),
     "swaps frame refused at row ('solana', 1100, 1100, 1): token_amount is not above 0"),
    ("swaps", pl.lit("Q").alias("venue_id"),
     "swaps frame refused at row ('solana', 1100, 1100, 1): venue_id is not one of the launch's venues"),
    ("swaps", pl.lit(999, pl.Int64).alias("time"), "swaps frame refused at row ('solana', 999, 1100, 1): time is before the launch's created"),
    ("swaps", pl.lit("L2").alias("launch_id"), "swaps frame refused at row ('solana', 1100, 1100, 1): the launch is not in launches"),
    ("swaps", pl.lit(0, pl.Int64).alias("index"),
     "swaps frame refused at row ('solana', 1100, 1100, 0): the key (chain, height, index) appears twice"),
    ("swaps", pl.when(pl.col("time") == 2100).then(1050).otherwise("time").alias("time"),
     "swaps frame refused at row ('solana', 1050, 2100, 0): time decreases as the key increases (TKH-02)"),
    ("swaps", pl.lit(5001, pl.Int64).alias("time"),
     "swaps frame refused at row ('solana', 5001, 1100, 1): time is after the launch's observed_until"),
    ("transfers", pl.lit(-1.0).alias("amount"), "transfers frame refused at row ('solana', 1000, 1000, 0): amount is not above 0"),
    ("labels", pl.lit("vault").alias("class"),
     "labels frame refused at row ('solana', 'cex'): class is not one of ['pool', 'burn', 'contract', 'bridge', 'exchange']"),
    ("labels", pl.lit("x").alias("address"), "labels frame refused at row ('solana', 'x'): the address appears twice"),
    ("quote_usd", pl.lit(900, pl.Int64).alias("time"), "quote_usd frame refused at row ('SOL', 900): time is not strictly ascending for the asset"),
    ("quote_usd", pl.lit(0.0).alias("usd"), "quote_usd frame refused at row ('SOL', 900): usd is not above 0"),
    ("quote_usd", pl.when(pl.col("time") == 3000).then(6000).otherwise("time").alias("time"),
     "quote_usd frame refused at row ('SOL', 6000): time is after observed_until"),
])
def test_each_frame_rule_broken_is_refused_naming_its_first_row(frame: str, change: pl.Expr, message: str) -> None:
    assert refused(broken(frame, getattr(honest(), frame).with_columns(change))) == message


def test_the_cross_frame_rules_are_refused() -> None:
    ended = honest().launches.with_columns(pl.lit(1500, pl.Int64).alias("end"), pl.lit("dead").alias("end_kind"))
    assert refused(broken("launches", ended)) == (
        "swaps frame refused at row ('solana', 2100, 2100, 0): time is after the launch's end")
    late = honest().launches.with_columns(pl.lit(5001, pl.Int64).alias("end"), pl.lit("rugged").alias("end_kind"))
    assert refused(broken("launches", late)) == (
        "launches frame refused at row ('solana', 'L1'): end is after the launch's observed_until")
    no_first = honest().venues.filter(pl.col("order") == 1).with_columns(pl.lit(0, pl.Int64).alias("order"),
                                                                       pl.lit(1000, pl.Int64).alias("start"))
    second = market([LAUNCH, ("solana", "L2", 1000, None, "alive", 5000)], [])
    assert refused(second._replace(venues=no_first)) == "launches frame refused at row ('solana', 'L2'): no venue 0"
    assert refused(honest()._replace(observed_until=4999)) == "observed_until is 4999, the launches' latest is 5000"


def test_holdings_at_a_grid_cell_exclude_labels_from_the_held_supply_and_report_their_shares() -> None:
    found = holdings(honest(), "solana", "L1", 2100)
    assert found.balances == {"A": 60.0, "B": 50.0}
    assert found.held == 110.0
    assert found.shares == {"share_pool": 890.0 / 1000.0, "share_burn": 0.0, "share_contract": 0.0,
                            "share_bridge": 0.0, "share_exchange": 0.0}
    later = holdings(honest(), "solana", "L1", 2200)
    assert later.balances == {"A": 60.0, "B": 40.0} and later.shares["share_exchange"] == 10.0 / 1000.0


def test_a_cell_inside_a_second_takes_only_the_transfers_with_an_earlier_key() -> None:
    assert holdings(honest(), "solana", "L1", 1100, (1100, 2)).balances == {"A": 100.0}
    assert holdings(honest(), "solana", "L1", 1100, (1100, 3)).balances == {"A": 100.0, "B": 50.0}
    assert holdings(honest(), "solana", "L1", 1100).balances == {"A": 100.0, "B": 50.0}


def test_no_positive_balance_gives_zero_shares_and_no_held_supply() -> None:
    found = holdings(honest(), "solana", "L1", 999)
    assert found == (found.balances, 0.0, dict.fromkeys(found.shares, 0.0)) and found.balances == {}


def test_a_negative_balance_beyond_the_tolerance_of_mints_strictly_earlier_is_refused() -> None:
    within = honest()._replace(transfers=honest().transfers.vstack(
        pl.DataFrame([move(1100, 5, "C", None, 1e-7)], schema=honest().transfers.schema, orient="row")))
    assert "C" not in holdings(within, "solana", "L1", 1100).balances  # −1e−7 ≥ −1e−9 × 1000: read as 0
    beyond = within._replace(transfers=within.transfers.with_columns(
        pl.when(pl.col("index") == 5).then(2e-6).otherwise("amount").alias("amount")))
    with pytest.raises(LayoutRefused, match="C has balance -2e-06, below −1e−9 × minted 1000.0"):
        holdings(beyond, "solana", "L1", 1100)
    minted = beyond._replace(transfers=beyond.transfers.vstack(
        pl.DataFrame([move(1100, 6, None, "curve", 1e9)], schema=honest().transfers.schema, orient="row")))
    assert "C" not in holdings(minted, "solana", "L1", 1100).balances  # the mint at (1100, 6) is earlier than (1100, ⊤)
    with pytest.raises(LayoutRefused, match="below −1e−9 × minted 1000.0"):  # and not earlier than (1100, 6)
        holdings(minted, "solana", "L1", 1100, (1100, 6))


def inputs(rows: list[tuple], name: str = "f") -> pl.DataFrame:
    """An input frame: (chain, launch_id, t, value, stamp_time, stamp_height, stamp_index, stamp_from) rows."""
    stamps = {f"{name}{suffix}": pl.Int64 for suffix in ("_stamp_time", "_stamp_height", "_stamp_index", "_stamp_from")}
    schema = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, name: pl.Float64, **stamps}
    return pl.DataFrame(rows, schema=schema, orient="row")


def stamp_refusal(frame: pl.DataFrame, lookback: int = 15_811_200) -> str:
    """The message check_token_stamps refuses with."""
    with pytest.raises(StampRefused) as caught:
        check_token_stamps(frame, lookback)
    return str(caught.value)


def test_honest_stamps_hold_another_chains_same_second_included_and_a_null_value_is_not_checked() -> None:
    check_token_stamps(inputs([("solana", "L1", 3600, 1.0, 3600, 77, 4, 0), ("solana", "L1", 7200, 1.0, 7200, None, None, None),
                               ("solana", "L2", 3600, None, 9999, 1, None, None)]))


def test_a_stamp_after_its_cell_is_refused_naming_the_first_input_and_cell() -> None:
    late = inputs([("solana", "L2", 3600, 1.0, 3601, 9, 0, None), ("solana", "L1", 7200, 1.0, 7201, None, None, None),
                   ("solana", "L1", 3600, 1.0, 3600, 9, 0, None)])
    assert stamp_refusal(late) == ("input 'f' refused at cell (solana:L1, 7200): stamp (7201, None, None) is not strictly "
                                   "earlier (and 1 more cells)")
    both = late.join(inputs([("solana", "L2", 3600, 1.0, 3601, 9, 0, None)], "a"), on=["chain", "launch_id", "t"],
                     how="left")
    assert stamp_refusal(both).startswith("input 'a' refused at cell (solana:L2, 3600): stamp (3601, 9, 0)")


def test_the_lookback_refuses_a_position_resolved_before_t_minus_l() -> None:
    assert stamp_refusal(inputs([("solana", "L1", 1000, 1.0, 900, 1, 0, 499)]), 500) == (
        "input 'f' refused at cell (solana:L1, 1000): stamp_from 499 is before the lookback 500")
    check_token_stamps(inputs([("solana", "L1", 1000, 1.0, 900, 1, 0, 500)]), 500)
    assert stamp_refusal(inputs([("solana", "L1", 1000, 1.0, 1001, 1, 0, 0)]), 500).endswith(
        "stamp (1001, 1, 0) is not strictly earlier")  # both broken: the strict-earlier reason
    assert stamp_refusal(inputs([("solana", "L1", 1000, 1.0, 900, 1, 0, -15_810_201)])).endswith(
        "stamp_from -15810201 is before the lookback -15810200")


def test_a_half_stamp_or_a_value_without_a_stamp_is_refused() -> None:
    assert stamp_refusal(inputs([("solana", "L1", 1000, 1.0, 900, 1, None, None)])).endswith(
        "stamp height and index are not both null or both set")
    assert stamp_refusal(inputs([("solana", "L1", 1000, 1.0, None, None, None, None)])).endswith("value has no stamp")


def test_an_input_without_its_four_stamps_or_a_stamp_without_its_input_is_refused() -> None:
    with pytest.raises(LayoutRefused, match="input 'f' has no Int64 column f_stamp_from"):
        check_token_stamps(inputs([]).drop("f_stamp_from"))
    with pytest.raises(LayoutRefused, match="stamp column 'g_stamp_time' has no input"):
        check_token_stamps(inputs([]).with_columns(pl.lit(1, pl.Int64).alias("g_stamp_time")))
    with pytest.raises(LayoutRefused, match="input frame's t column is None, expected Int64"):
        check_token_stamps(inputs([]).drop("t"))
