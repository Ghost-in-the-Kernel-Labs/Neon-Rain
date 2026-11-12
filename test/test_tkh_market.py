"""TKH-01 to TKH-05: time and the key, the running maximum, the frames, holdings, the input stamps; each rule, broken
on purpose, is refused with its message."""
import polars as pl
import pytest

from neonrain.harness.market import LayoutRefused, StampRefused
from neonrain.tokenharness.market import (
    LAUNCHES,
    NEGATIVE_TOLERANCE,
    Ledger,
    TokenMarket,
    check_launches,
    check_token_market,
    check_token_stamps,
    holdings,
    running_time,
    settle,
    strictly_earlier,
    transfer_rows,
)
from tkh_frames import frame, market, move, swap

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
    with pytest.raises(LayoutRefused, match="^solana:L1 at 1100: C has balance -2e-06, below −1e−9 × minted 1000.0"):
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


def test_running_time_names_both_lengths_when_they_differ() -> None:
    with pytest.raises(LayoutRefused) as caught:
        running_time([1, 2, 3], [5, 6])
    assert str(caught.value) == "3 heights and 2 times"


def test_launch_boundaries_hold_and_an_inverted_one_is_refused_with_its_message() -> None:
    check_launches(frame([("solana", "L1", 1000, 1000, "dead", 5000), ("solana", "L2", 1000, 5000, "rugged", 5000),
                          ("solana", "L3", 1000, None, "alive", 1000)], LAUNCHES))  # end = created, end = observed, ...
    with pytest.raises(LayoutRefused) as caught:
        check_launches(frame([("solana", "L1", 1000, 999, "dead", 5000)], LAUNCHES))
    assert str(caught.value) == "launches frame refused at row ('solana', 'L1'): end is before created"
    with pytest.raises(LayoutRefused) as caught:
        check_launches(frame([("solana", "L1", 1000, None, "alive", 5000)] * 2, LAUNCHES))
    assert str(caught.value) == "launches frame refused at row ('solana', 'L1'): the launch appears twice"


def test_a_launch_observed_to_the_second_of_its_creation_or_a_venue_starting_at_its_end_holds() -> None:
    check_token_market(market([("solana", "L1", 1000, None, "alive", 2000)], VENUES))  # start 2000 = observed_until


def test_events_at_the_launchs_first_and_last_second_with_small_amounts_hold() -> None:
    found = market([LAUNCH], VENUES, [swap(1000, 0, "A", "buy", 0.5, 0.5, "C"), swap(5000, 0, "A", "sell", 0.5, 0.5, "P")],
                   [move(1000, 0, None, "A", 0.5), move(5000, 0, "A", None, 0.5)], quote_usd=[("SOL", 5000, 1.0)])
    check_token_market(found)


def test_a_frame_out_of_row_order_is_read_in_its_key_order() -> None:
    found = honest()
    check_token_market(found._replace(venues=found.venues.reverse(), swaps=found.swaps.reverse(),
                                      transfers=found.transfers.reverse()))
    dipping = market([LAUNCH], VENUES, [("solana", "L1", 1100, 1, 0, "A", "buy", 1.0, 1.0, "C"),
                                         ("solana", "L1", 1200, 2, 0, "A", "buy", 1.0, 1.0, "C"),
                                         ("solana", "L1", 1150, 3, 0, "A", "buy", 1.0, 1.0, "C")])
    assert refused(dipping) == ("swaps frame refused at row ('solana', 1150, 3, 0): time decreases as the key "
                                "increases (TKH-02)")  # against the row just before, not two before


@pytest.mark.parametrize(("frame_name", "change", "message"), [
    ("venues", pl.lit("L2").alias("launch_id"), "venues frame refused at row ('solana', 'L2', 0): the launch is not in launches"),
    ("venues", pl.lit("amm").alias("kind"), "venues frame refused at row ('solana', 'L1', 0): kind is not curve or pool"),
    ("venues", pl.when(pl.col("order") == 1).then(5001).otherwise("start").alias("start"),
     "venues frame refused at row ('solana', 'L1', 1): start is after the launch's observed_until"),
    ("swaps", pl.lit(0.0).alias("quote_amount"),
     "swaps frame refused at row ('solana', 1100, 1100, 1): quote_amount is not above 0"),
    ("transfers", pl.lit(0.0).alias("amount"), "transfers frame refused at row ('solana', 1000, 1000, 0): amount is not above 0"),
    ("transfers", pl.lit(5001, pl.Int64).alias("time"),
     "transfers frame refused at row ('solana', 5001, 1000, 0): time is after the launch's observed_until"),
])
def test_more_frame_rules_broken_are_refused_with_their_messages(frame_name: str, change: pl.Expr, message: str) -> None:
    assert refused(broken(frame_name, getattr(honest(), frame_name).with_columns(change))) == message


def test_every_frame_names_itself_in_a_layout_refusal() -> None:
    for name in ("venues", "quote_usd"):
        plus = getattr(honest(), name).with_columns(pl.lit(1, pl.Int64).alias("note"))
        assert refused(broken(name, plus)).startswith(f"{name} frame has columns [")


def test_the_transfers_are_read_by_time_then_height_then_index() -> None:
    rows = [("solana", "L1", 5, 1, 1, "a", "b", 1.0), ("solana", "L1", 4, 9, 9, "a", "b", 2.0),
            ("solana", "L1", 5, 0, 7, "a", "b", 3.0), ("solana", "L1", 5, 1, 0, "a", "b", 4.0)]
    made = frame(rows, honest().transfers.schema)
    for given in (made, made.reverse()):
        assert [(row[0], row[1], row[2]) for row in transfer_rows(given)] == [(4, 9, 9), (5, 0, 7), (5, 1, 0), (5, 1, 1)]


def test_holdings_read_only_the_launch_on_its_chain_and_a_transfer_by_its_time_not_its_height() -> None:
    schema = honest().transfers.schema
    rows = [("solana", "L1", 100, 900, 0, None, "A", 10.0), ("solana", "L2", 100, 900, 1, None, "B", 20.0),
            ("ethereum", "L1", 100, 900, 2, None, "C", 30.0), ("solana", "L1", 300, 50, 3, "A", "D", 4.0)]
    found = market([LAUNCH, ("solana", "L2", 1000, None, "alive", 5000)], VENUES)._replace(transfers=frame(rows, schema))
    assert holdings(found, "solana", "L1", 200).balances == {"A": 10.0}  # the height-50 row is at second 300
    assert holdings(found, "solana", "L1", 300).balances == {"A": 6.0, "D": 4.0}


def test_the_ledger_takes_every_transfer_up_to_the_second_once_and_sums_its_mints() -> None:
    rows = [(1, 1, 0, None, "a", 10.0), (2, 2, 0, None, "b", 5.0), (2, 3, 0, "a", "c", 4.0), (5, 5, 0, "b", None, 1.0)]
    ledger = Ledger(rows)
    assert ledger.at(1, {}, "w").balances == {"a": 10.0}
    assert ledger.at(2, {}, "w").balances == {"a": 6.0, "b": 5.0, "c": 4.0} and ledger.minted == 15.0
    assert ledger.at(4, {}, "w").balances == {"a": 6.0, "b": 5.0, "c": 4.0}  # nothing taken twice
    assert ledger.at(5, {"c": "burn"}, "w") == ({"a": 6.0, "b": 4.0}, 10.0, {
        "share_pool": 0.0, "share_burn": 4.0 / 14.0, "share_contract": 0.0, "share_bridge": 0.0, "share_exchange": 0.0})


def test_the_ledger_names_its_launch_and_second_when_the_transfers_are_incomplete() -> None:
    with pytest.raises(LayoutRefused) as caught:
        Ledger([(1, 1, 0, "a", "b", 5.0)]).at(1, {}, "solana:L1")
    assert str(caught.value) == ("solana:L1 at 1: a has balance -5.0, below −1e−9 × minted 0.0: the transfers are "
                                 "incomplete")


def test_settle_reads_a_balance_at_the_tolerance_as_zero_and_tiny_positive_ones_as_held() -> None:
    assert settle({"C": -NEGATIVE_TOLERANCE * 1000.0}, 1000.0, {}, "w").balances == {}
    found = settle({"a": 0.5, "b": 0.25, "c": 0.25}, 1.0, {"b": "bridge", "c": "bridge"}, "w")
    assert found.balances == {"a": 0.5} and found.held == 0.5 and found.shares["share_bridge"] == 0.5
    assert settle({"b": 0.5}, 0.5, {"b": "burn"}, "w").shares["share_burn"] == 1.0  # all of a tiny supply


def test_an_input_frame_with_a_wrong_key_type_or_a_text_input_is_refused_with_the_found_type() -> None:
    with pytest.raises(LayoutRefused, match="input frame's t column is Int32, expected Int64"):
        check_token_stamps(inputs([]).with_columns(pl.col("t").cast(pl.Int32)))
    with pytest.raises(LayoutRefused, match="input 'f' is String, expected a number"):
        check_token_stamps(inputs([]).with_columns(pl.col("f").cast(pl.String)))


def test_the_first_refused_cell_of_a_launch_is_its_earliest_second() -> None:
    late = inputs([("solana", "L1", 7200, 1.0, 7201, None, None, None), ("solana", "L1", 3600, 1.0, 3601, None, None, None)])
    assert stamp_refusal(late).startswith("input 'f' refused at cell (solana:L1, 3600): ")
