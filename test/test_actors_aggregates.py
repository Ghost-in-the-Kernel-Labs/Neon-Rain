"""The aggregate features (TODO 10.5, T-07): supply in profit, cost distance, holder concentration, new money and the
unknown-basis share, each stamped (TKH-05) so that a later event cannot move a value at t.

Hand-built frames: one launch "L" on "solana", "POOL" a labelled pool and "EXCH" a labelled exchange; SOL at 100 USD.
Every number is worked by hand in the comment above its test. Then the synthetic token market (TKH-25): the stamps
pass `check_token_stamps`, concentration agrees with TKH-04's holdings, and cutting every event after t0 leaves every
value at or before t0 unchanged.
"""
from bisect import bisect_right

import polars as pl
import pytest

from neonrain.actors.aggregates import CELLS, FEATURES, STAMPS, aggregates, columns, latest
from neonrain.actors.costbasis import positions
from neonrain.harness.market import StampRefused
from neonrain.tokenharness import price as px
from neonrain.tokenharness.market import LABELS, SWAPS, TRANSFERS, TokenMarket, check_token_stamps, holdings
from neonrain.tokenharness.synthetic import TokenMarketConfig, build

LABELLED = [("solana", "POOL", "pool"), ("solana", "EXCH", "exchange")]
USD = 100.0
Synthetic = tuple[TokenMarket, pl.DataFrame, pl.DataFrame]  # the market, its cells, the features


def buy(t: int, h: int, who: str, tokens: float, quote: float) -> tuple[tuple, tuple]:
    """A buy and its token leg (from the pool), at one key."""
    return ("solana", "L", t, h, 0, who, "buy", tokens, quote, "v0"), ("solana", "L", t, h, 0, "POOL", who, tokens)


def sell(t: int, h: int, who: str, tokens: float, quote: float) -> tuple[tuple, tuple]:
    return ("solana", "L", t, h, 0, who, "sell", tokens, quote, "v0"), ("solana", "L", t, h, 0, who, "POOL", tokens)


def move(t: int, h: int, src: str | None, dst: str | None, amount: float) -> tuple:
    return ("solana", "L", t, h, 0, src, dst, amount)


# A buys 100 for 1 SOL at 10 (avg 0.01); B buys 100 for 3 SOL at 20 (avg 0.03); C is sent 50 by A's friend "F" at 30
# (F was minted 50 at 5: unknown basis for both). F then holds 0.
BASE = [buy(10, 2, "A", 100, 1.0), buy(20, 3, "B", 100, 3.0)]
BASE_MOVES = [move(5, 1, None, "F", 50), move(30, 4, "F", "C", 50)]


def frames(trades: list[tuple[tuple, tuple]], moves: list[tuple]) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    swaps = pl.DataFrame([s for s, _ in trades], schema=SWAPS, orient="row")
    transfers = pl.DataFrame([leg for _, leg in trades] + moves, schema=TRANSFERS, orient="row")
    return swaps, transfers, pl.DataFrame(LABELLED, schema=LABELS, orient="row")


def cell(t: int, price: float | None, usd: float | None = USD, price_place: tuple = (20, 3, 0),
         usd_time: int | None = 0, created: int = 0) -> tuple:
    has_price, has_usd = price is not None, usd is not None
    return ("solana", "L", t, created, price, *(price_place if has_price else (None, None, None)), usd,
            usd_time if has_usd else None)


def run(trades: list | None = None, moves: list | None = None, cells: list[tuple] | None = None,
        window: int = 3600) -> pl.DataFrame:
    swaps, transfers, labels = frames(BASE + (trades or []), BASE_MOVES + (moves or []))
    grid = pl.DataFrame(cells or [cell(40, 2.0)], schema=CELLS, orient="row")
    return aggregates(positions(swaps, transfers, labels), swaps, labels, grid, window)


def at(frame: pl.DataFrame, t: int) -> dict:
    return frame.filter(pl.col("t") == t).row(0, named=True)


def test_the_columns_are_the_keys_then_each_feature_with_its_four_stamps() -> None:
    frame = run()
    assert frame.schema == pl.Schema(columns())
    assert frame.columns[:8] == ["chain", "launch_id", "t", "supply_in_profit", "supply_in_profit_stamp_time",
                                 "supply_in_profit_stamp_height", "supply_in_profit_stamp_index",
                                 "supply_in_profit_stamp_from"]
    assert len(frame.columns) == 3 + 5 * len(FEATURES)
    assert STAMPS == ("_stamp_time", "_stamp_height", "_stamp_index", "_stamp_from")


# At 40, P_t = 2 USD and SOL 100 USD: A's multiple 2 / (100 x 0.01) = 2, B's 2 / (100 x 0.03) = 0.667. Known tokens
# 200, of which A's 100 in profit: 0.5. C's 50 have unknown basis and are in neither part.
def test_supply_in_profit_is_the_known_tokens_whose_holder_is_above_cost() -> None:
    assert at(run(), 40)["supply_in_profit"] == pytest.approx(0.5)


# The multiple is P_t / (usd(t) x avg_cost) (R-052 (B) 6): at SOL 50 USD both multiples double, B's to 1.333.
def test_the_usd_of_the_quote_asset_enters_the_multiple() -> None:
    assert at(run(cells=[cell(40, 2.0, usd=50.0)]), 40)["supply_in_profit"] == pytest.approx(1.0)


# A multiple of exactly 1 is not in profit: P_t = 3 makes B's 3 / (100 x 0.03) = 1, A's 3.
def test_a_holder_exactly_at_cost_is_not_in_profit() -> None:
    assert at(run(cells=[cell(40, 3.0)]), 40)["supply_in_profit"] == pytest.approx(0.5)


# The holders' known cost 4 SOL over 200 known tokens is 0.02 SOL = 2 USD a token: P_t = 2 is at cost (0); P_t = 3 is
# 0.5 above it; a rug's death price 0 is -1.
def test_cost_distance_is_the_price_over_the_holders_average_cost_minus_one() -> None:
    frame = run(cells=[cell(40, 2.0), cell(41, 3.0), cell(42, 0.0)])
    assert [at(frame, t)["cost_distance"] for t in (40, 41, 42)] == pytest.approx([0.0, 0.5, -1.0])
    assert at(frame, 42)["supply_in_profit"] == 0.0


# A sells half at 35 for 1 SOL: known 50 at cost 0.5 (avg kept 0.01). Known 150, cost 3.5: 0.02333 SOL, 2.333 USD;
# P_t = 2 gives 2 / 2.333 - 1 = -0.142857. A's 50 still in profit: 50 / 150.
def test_a_partial_sell_moves_the_aggregate_cost_by_the_average_cost_method() -> None:
    row = at(run(trades=[sell(35, 5, "A", 50, 1.0)]), 40)
    assert row["cost_distance"] == pytest.approx(2.0 / (USD * 3.5 / 150) - 1)
    assert row["supply_in_profit"] == pytest.approx(50 / 150)


# Balances 100, 100, 50 (F at 0 is no holder): Q = 250, (0.4)² + (0.4)² + (0.2)² = 0.36.
def test_holder_concentration_is_the_herfindahl_index_of_the_holders() -> None:
    assert at(run(), 40)["holder_concentration"] == pytest.approx(0.36)


# Tokens sent to the labelled exchange leave the holders (TKH-04): A sends 100 to EXCH, so 100 and 50: 4/9 + 1/9.
def test_a_labelled_address_is_no_holder() -> None:
    row = at(run(moves=[move(36, 6, "A", "EXCH", 100)]), 40)
    assert row["holder_concentration"] == pytest.approx(5 / 9)


# Unknown-basis tokens are stated, never dropped: C's 50 of 250 is 0.2.
def test_the_unknown_basis_share_is_stated_beside_the_features() -> None:
    assert at(run(), 40)["unknown_basis_share"] == pytest.approx(0.2)


# A launch held only by unknown-basis tokens has no supply in profit and no cost distance, and says so: share 1.
def test_a_launch_of_unknown_basis_alone_has_no_cost_features_and_a_share_of_one() -> None:
    swaps, transfers, labels = frames([], [move(5, 1, None, "F", 50)])
    grid = pl.DataFrame([cell(40, 2.0)], schema=CELLS, orient="row")
    row = at(aggregates(positions(swaps, transfers, labels), swaps, labels, grid, 3600), 40)
    assert (row["supply_in_profit"], row["cost_distance"], row["unknown_basis_share"]) == (None, None, 1.0)
    assert row["supply_in_profit_stamp_time"] is None


# New money in (40 - 3600, 40]: A's 1 SOL and B's 3, both first buys: 4 x 100 USD. The launch (created at 0) is 40 s
# old, younger than the window: 400 USD in 40 s, 36,000 USD a hour (R-054 (3) 3). Created 4000 s before, the hour's
# window is whole: 400 USD a hour. A window of 25 s, (15, 40]: B's 3 SOL alone, 300 USD in 25 s: 43,200 USD a hour.
# A window of 15 s, (25, 40]: none.
def test_new_money_is_first_buyers_usd_a_hour_inside_the_window() -> None:
    assert at(run(), 40)["new_money"] == pytest.approx(36_000.0)
    assert at(run(cells=[cell(40, 2.0, created=-3960)]), 40)["new_money"] == pytest.approx(400.0)
    assert at(run(window=25), 40)["new_money"] == pytest.approx(43_200.0)
    assert at(run(window=15), 40)["new_money"] == 0.0


# A rebuys at 35 for 1 SOL; window 20 s, (20, 40]: A's first buy (10) is before it, so A is no new money; B's buy is at
# 20, outside. A new holder D buying 2 SOL at 38 is: 200 USD in 20 s, 36,000 USD a hour.
def test_an_old_holders_rebuy_is_not_new_money() -> None:
    assert at(run(trades=[buy(35, 5, "A", 10, 1.0)], window=20), 40)["new_money"] == 0.0
    assert at(run(trades=[buy(35, 5, "A", 10, 1.0), buy(38, 6, "D", 10, 2.0)], window=20), 40)["new_money"] == (
        pytest.approx(36_000.0))


# A labelled exchange buying is not a holder's new money.
def test_a_labelled_buyer_is_not_new_money() -> None:
    assert at(run(trades=[buy(38, 6, "EXCH", 10, 2.0)], window=20), 40)["new_money"] == 0.0


# A 60 s cell (TKH-07's first early offset) with W = 3600: A's and B's 400 USD over the launch's 60 s, not the
# hour: 24,000 USD a hour; dividing by W would give 400. A cell at its launch's creation is refused.
def test_a_60_s_cell_divides_by_its_age_not_the_window() -> None:
    assert at(run(cells=[cell(60, 2.0)]), 60)["new_money"] == pytest.approx(24_000.0)
    with pytest.raises(ValueError, match="creation"):
        run(cells=[cell(40, 2.0, created=40)])


def test_a_window_of_zero_is_refused() -> None:
    with pytest.raises(ValueError, match="window"):
        run(window=0)


# No price: the cost features are null; no usd: new money too; concentration needs neither. Before any event, nothing
# is held: concentration and the share are null, new money 0 stamped by the usd row alone.
def test_missing_inputs_null_only_the_features_that_read_them() -> None:
    frame = run(cells=[cell(3, None, usd_time=2), cell(40, None), cell(41, 2.0, usd=None)])
    early, no_price, no_usd = at(frame, 3), at(frame, 40), at(frame, 41)
    assert (no_price["supply_in_profit"], no_price["cost_distance"]) == (None, None)
    assert no_price["holder_concentration"] == pytest.approx(0.36) and no_price["new_money"] == pytest.approx(36_000.0)
    assert (no_usd["supply_in_profit"], no_usd["cost_distance"], no_usd["new_money"]) == (None, None, None)
    assert (early["holder_concentration"], early["unknown_basis_share"], early["new_money"]) == (None, None, 0.0)
    assert (early["new_money_stamp_time"], early["new_money_stamp_height"]) == (2, None)


# The stamps at 40: the cost features read the positions (last event C's at (30, 4, 0)), the price (20, 3, 0) and the
# usd row (0): (30, 4, 0). Concentration and the share read the positions: (30, 4, 0). New money reads the swaps, last
# B's (20, 3, 0), and the usd row. stamp_from is null: no resolved position is read (TKH-15).
def test_each_feature_is_stamped_with_the_latest_input_it_read() -> None:
    row = at(run(), 40)
    for name in ("supply_in_profit", "cost_distance", "holder_concentration", "unknown_basis_share"):
        assert (row[f"{name}_stamp_time"], row[f"{name}_stamp_height"], row[f"{name}_stamp_index"]) == (30, 4, 0)
    assert (row["new_money_stamp_time"], row["new_money_stamp_height"], row["new_money_stamp_index"]) == (20, 3, 0)
    assert all(row[f"{name}_stamp_from"] is None for name in FEATURES)


# A price printed at 39 or a usd row at 39 is later than the positions: the cost features take it; the usd row has no
# key (another chain's data, TKH-05). At one second a keyed place is taken over an unkeyed one.
def test_a_later_price_or_usd_row_stamps_the_cost_features() -> None:
    printed = at(run(cells=[cell(40, 2.0, price_place=(39, 9, 1))]), 40)
    quoted = at(run(cells=[cell(40, 2.0, usd_time=39)]), 40)
    assert (printed["cost_distance_stamp_time"], printed["cost_distance_stamp_height"]) == (39, 9)
    assert (quoted["cost_distance_stamp_time"], quoted["cost_distance_stamp_height"]) == (39, None)
    assert quoted["holder_concentration_stamp_time"] == 30
    assert latest([(5, None, None), (5, 1, 0)]) == (5, 1, 0) and latest([None, None]) is None


# Events at 40 itself are in the cell (a grid cell sees second t whole, TKH-01); events at 41 and later are not: D's
# big buy, A's sale and a transfer at 41 move no value at 40, and the 40 stamps pass check_token_stamps.
def test_a_later_event_cannot_move_a_value_at_t() -> None:
    later = [buy(41, 7, "D", 1000, 50.0), sell(42, 8, "A", 100, 9.0)]
    plain, moved = run(), run(trades=later, moves=[move(43, 9, "B", "E", 100)])
    assert at(moved, 40) == at(plain, 40)
    same_second = at(run(trades=[buy(40, 7, "D", 1000, 50.0)]), 40)
    assert same_second["holder_concentration"] != at(plain, 40)["holder_concentration"]
    check_token_stamps(moved)


# The stamp check sees a broken stamp: a feature stamped after its cell is refused.
def test_a_stamp_after_the_cell_is_refused_by_the_harness() -> None:
    broken = run().with_columns(pl.lit(41, dtype=pl.Int64).alias("new_money_stamp_time"))
    with pytest.raises(StampRefused, match="new_money"):
        check_token_stamps(broken)


def synthetic_cells(market: TokenMarket, step: int) -> pl.DataFrame:
    """Every launch's cells each `step` seconds from creation: P_t with the place of its print (the end's time for a
    death price) and the active quote asset's USD with its row's time."""
    series, rows = px.usd_series(market.quote_usd), []
    for launch in px.launches(market):
        kept = [trade for trade in launch.trades if trade.qualifies]
        for t in range(launch.created + 60, launch.observed_until + 1, step):
            if launch.end is not None and t >= launch.end:
                value = px.price_at(launch, t)
                place = (launch.end, None, None) if value is not None else (None, None, None)
            else:
                found = bisect_right([trade.time for trade in kept], t)
                last = kept[found - 1] if found else None
                value, place = (last.price, (last.time, last.height, last.index)) if last else (None, (None,) * 3)
            venue = px.active(launch.venues, t)
            times = series.times.get(venue.quote_asset, []) if venue else []
            found = bisect_right(times, t)
            usd, usd_time = (series.usd[venue.quote_asset][found - 1], times[found - 1]) if found else (None, None)
            rows.append((launch.chain, launch.launch_id, t, launch.created, value, *place, usd, usd_time))
    return pl.DataFrame(rows, schema=CELLS, orient="row")


@pytest.fixture(scope="module")
def synthetic() -> Synthetic:
    market, _ = build(TokenMarketConfig(launches=4), seed=7)
    cells = synthetic_cells(market, 3 * 3600)
    found = aggregates(positions(market.swaps, market.transfers, market.labels), market.swaps, market.labels, cells,
                       3600)
    return market, cells, found


def test_on_the_synthetic_market_every_stamp_passes_and_every_feature_has_values(synthetic: Synthetic) -> None:
    _, cells, found = synthetic
    check_token_stamps(found)
    assert found.height == cells.height
    for name in FEATURES:
        assert found[name].drop_nulls().len() > found.height / 4, name


def test_on_the_synthetic_market_concentration_agrees_with_the_harness_holdings(synthetic: Synthetic) -> None:
    market, _, found = synthetic
    for c, ln, t, value in found.select("chain", "launch_id", "t", "holder_concentration").iter_rows():
        held = holdings(market, c, ln, t)
        expected = sum((b / held.held) ** 2 for b in held.balances.values()) if held.held > 0 else None
        assert value == (None if expected is None else pytest.approx(expected, rel=1e-9)), (ln, t)


def test_on_the_synthetic_market_cutting_every_later_event_changes_nothing_at_or_before_the_cut(synthetic: Synthetic) -> None:
    market, cells, found = synthetic
    for launch in found["launch_id"].unique().sort().to_list()[:2]:
        times = found.filter(pl.col("launch_id") == launch)["t"].to_list()
        cut = times[len(times) // 2]
        swaps, transfers = (frame.filter(pl.col("time") <= cut) for frame in (market.swaps, market.transfers))
        mine = cells.filter((pl.col("launch_id") == launch) & (pl.col("t") <= cut))
        again = aggregates(positions(swaps, transfers, market.labels), swaps, market.labels, mine, 3600)
        assert again.to_dicts() == found.filter((pl.col("launch_id") == launch) & (pl.col("t") <= cut)).to_dicts()


# The sweep's edges (R-057 (5)): each test below holds one line of the module at its boundary.
def test_the_latest_place_is_by_height_then_index_at_one_second() -> None:
    assert latest([(20, 5, 0), (20, 3, 7)]) == (20, 5, 0)  # the height decides before the index
    assert latest([(20, 0, 5), (20, 1, 0)]) == (20, 1, 0)  # a height of 0 is a height
    assert latest([(20, 3, 1), (20, 3, 2)]) == (20, 3, 2)  # then the index
    assert latest([(20, 3, 0), (20, 3, 1)]) == (20, 3, 1)  # an index of 0 is an index


def state(known: list[float], unknown: list[float], cost: list[float]) -> pl.DataFrame:
    avg = [c / k if k > 0 else None for k, c in zip(known, cost)]
    return pl.DataFrame({"known_qty": known, "unknown_qty": unknown, "known_cost": cost, "avg_cost": avg},
                        schema={"known_qty": pl.Float64, "unknown_qty": pl.Float64, "known_cost": pl.Float64,
                                "avg_cost": pl.Float64})


def test_the_cost_features_are_defined_under_one_known_token_and_one_unit_of_cost() -> None:
    from neonrain.actors.aggregates import cost_distance, supply_in_profit
    # 0.5 tokens that cost 0.5 SOL (avg 1); P 200 USD, SOL 100 USD: multiple 2, distance 1
    assert supply_in_profit(state([0.5], [0.0], [0.5]), 200.0, 100.0) == 1.0
    assert cost_distance(state([0.5], [0.0], [0.5]), 200.0, 100.0) == 1.0
    # 1 token that cost 0.5 (avg 0.5): distance 200 / 50 - 1 = 3
    assert cost_distance(state([1.0], [0.0], [0.5]), 200.0, 100.0) == 3.0


def test_cost_distance_needs_both_known_tokens_and_their_cost() -> None:
    from neonrain.actors.aggregates import cost_distance
    assert cost_distance(state([1.0], [0.0], [0.0]), 200.0, 100.0) is None  # no cost: undefined, not a division
    assert cost_distance(pl.DataFrame({"known_qty": [0.0], "unknown_qty": [5.0], "known_cost": [1.0],
                                       "avg_cost": [None]}), 200.0, 100.0) is None  # no known tokens


def test_holder_concentration_is_null_when_nothing_is_held_and_defined_under_one_token() -> None:
    from neonrain.actors.aggregates import holder_concentration
    assert holder_concentration(state([], [], [])) is None
    assert holder_concentration(state([0.0], [0.0], [0.0])) is None
    assert holder_concentration(state([0.25, 0.0], [0.0, 0.25], [0.1, 0.0])) == 0.5


def test_a_holder_whose_first_buy_is_on_the_windows_open_edge_is_not_new() -> None:
    from neonrain.actors.aggregates import new_money
    # the window is (0, 3600]: A first bought at 0, outside it, so its buy at 3000 is no new money
    assert new_money([(0, "A", 1.0), (3000, "A", 2.0)], {"A": 0}, 3600, 3600, -10, 1.0) == 0


def test_a_launch_holding_nothing_has_a_null_unknown_share() -> None:
    swaps, transfers, labels = frames([buy(10, 2, "A", 100, 1.0), sell(20, 3, "A", 100, 2.0)], [])
    found = aggregates(positions(swaps, transfers, labels), swaps, labels,
                       pl.DataFrame([cell(30, 2.0)], schema=CELLS, orient="row"), 3600)
    row = at(found, 30)
    assert row["unknown_basis_share"] is None and row["unknown_basis_share_stamp_time"] is None
    assert row["holder_concentration"] is None


def test_a_window_of_one_second_is_allowed() -> None:
    assert run(window=1).height == 1


def test_a_cell_of_a_launch_with_no_events_has_its_row() -> None:
    other = ("solana", "L2", 40, 0, None, None, None, None, USD, 0)
    found = run(cells=[cell(40, 2.0), other])
    assert found.select("launch_id", "t").rows() == [("L", 40), ("L2", 40)]
    assert at(found.filter(pl.col("launch_id") == "L2"), 40)["holder_concentration"] is None


def test_twenty_eight_cells_are_rows_not_columns() -> None:
    # as many cells as output columns: the frame is still built row by row
    found = run(cells=[cell(40 + k, 2.0) for k in range(len(columns()))])
    assert found.height == len(columns()) == 28 and found["t"].to_list() == list(range(40, 68))


def test_the_rows_are_sorted_by_chain_then_launch_then_cell() -> None:
    def other(chain: str, launch: str, t: int) -> tuple:
        return (chain, launch, t, 0, None, None, None, None, USD, 0)
    found = run(cells=[other("solana", "M", 41), cell(40, 2.0), other("ethereum", "Z", 40), other("solana", "M", 40),
                       other("ethereum", "A", 42)])
    assert found.select("chain", "launch_id", "t").rows() == [
        ("ethereum", "A", 42), ("ethereum", "Z", 40), ("solana", "L", 40), ("solana", "M", 40), ("solana", "M", 41)]
