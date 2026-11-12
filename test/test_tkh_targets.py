"""TKH-07 to TKH-12: the grid, top and bottom now, the level bins, the selling target, the holder event, episodes and
the dropped counts; and TKH-26 item 13, twenty swaps across a migration and a rug, labelled by hand."""
import math
import warnings

import polars as pl
import pytest

from neonrain.tokenharness import price as px
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import Holdings, LayoutRefused, TokenMarket, check_token_market
from tkh_frames import market, move, swap

SMALL = tg.TargetConfig(H=600, epsilon=0.05, w=0.1, M=100.0, q_min=20.0, grid_early=(30, 60, 300), grid_step=900,
                        m_h=0.05, delta=0.5)

# The twenty swaps: (time, index, holder, side, tokens, quote, venue). Venue C is the curve (from 1000), P the pool
# (from the migration at 1500); the quote asset is SOL, 100 USD from 900 and 125 USD from 2000.
TWENTY = [
    (1010, 0, "A", "buy", 1000.0, 0.1, "C"),  # 1   0.01 USD a token, 10 USD: dust
    (1040, 0, "A", "buy", 10000.0, 1.0, "C"),  # 2   0.01, qualifies
    (1050, 0, "B", "buy", 20000.0, 2.2, "C"),  # 3   0.011, qualifies
    (1050, 1, "C", "buy", 5000.0, 0.5, "C"),  # 4   0.01, qualifies: the last print of second 1050
    (1100, 0, "D", "buy", 4000.0, 0.48, "C"),  # 5   0.012, qualifies
    (1200, 0, "A", "sell", 5000.0, 0.6, "C"),  # 6   0.012, qualifies
    (1250, 0, "B", "buy", 1000.0, 0.13, "C"),  # 7   0.013, 13 USD: dust
    (1400, 0, "C", "sell", 2000.0, 0.18, "C"),  # 8   0.009, 18 USD: dust
    (1500, 1, "B", "sell", 1000.0, 0.14, "P"),  # 9   0.014, 14 USD: dust (the migration is (1500, 0))
    (1510, 0, "A", "buy", 2000.0, 0.3, "P"),  # 10  0.015, qualifies
    (1520, 0, "D", "sell", 1000.0, 0.2, "C"),  # 11  0.02, 20 USD on the curve, no longer active: no price
    (1600, 0, "B", "sell", 10000.0, 1.6, "P"),  # 12  0.016, qualifies
    (1700, 0, "C", "buy", 3000.0, 0.66, "P"),  # 13  0.022, qualifies: the first print of second 1700
    (1700, 1, "D", "buy", 2000.0, 0.4, "P"),  # 14  0.02, qualifies: the last print of second 1700
    (1800, 0, "A", "sell", 6000.0, 1.08, "P"),  # 15  0.018, qualifies
    (1950, 0, "D", "sell", 2000.0, 0.34, "P"),  # 16  0.017, qualifies
    (2100, 0, "B", "sell", 4000.0, 0.56, "P"),  # 17  0.0175 (125 USD a SOL), qualifies
    (2200, 0, "C", "sell", 5000.0, 0.64, "P"),  # 18  0.016, qualifies
    (2300, 0, "A", "sell", 1000.0, 0.1, "P"),  # 19  0.0125, 12.5 USD: dust
    (2500, 0, "C", "sell", 1000.0, 0.04, "P"),  # 20  0.005, 5 USD: dust, at the rug's second
]


def twenty() -> TokenMarket:
    """The launch of TKH-26 item 13: created 1000, rugged at 2500, fetched to 4000. Every swap moves its tokens
    between the holder and the venue's account (curve, then pool); 100,000 minted to the curve at 1000; the curve's
    balance moves to the pool at the migration; A sends 1,000 to an exchange at 1150."""
    swaps = [swap(*row) for row in TWENTY]
    moves = [move(1000, 0, None, "curve", 100000.0), move(1150, 0, "A", "cex", 1000.0),
             move(1500, 0, "curve", "pool", 66000.0)]
    for time, index, holder, side, tokens, _, venue in TWENTY:
        account = "curve" if venue == "C" else "pool"
        moves.append(move(time, index, account, holder, tokens) if side == "buy" else
                     move(time, index, holder, account, tokens))
    labels = [("solana", "curve", "pool"), ("solana", "pool", "pool"), ("solana", "cex", "exchange")]
    venues = [("solana", "L1", "C", "curve", 0, 1000, "SOL"), ("solana", "L1", "P", "pool", 1, 1500, "SOL")]
    made = market([("solana", "L1", 1000, 2500, "rugged", 4000)], venues, swaps, moves, labels,
                  [("SOL", 900, 100.0), ("SOL", 2000, 125.0)])
    check_token_market(made)
    return made


def reached(values: dict[int, float], last: int, held: float, size: int = 50) -> list[float | None]:
    """A selling vector: the counted amounts by bin over Q(t) for bins 0..last, None beyond."""
    return [values.get(j, 0.0) / held if j <= last else None for j in range(size)]


def test_twenty_swaps_across_a_migration_and_a_rug_give_the_labels_computed_by_hand() -> None:
    """TKH-26 item 13 (R-015d). The configuration is SMALL: H = 600, ε = 0.05, w = 0.1 (u = ln 1.1 = 0.09531, J =
    ⌈ln 100 / u⌉ = ⌈48.32⌉ = 49), q_min = 20, early offsets (30, 60, 300), g = 900, m_h = 0.05, δ = 0.5. The cells are
    created + {30, 60, 300, 900}: t ≤ min(4000 − 600, 2500 − 1) = 2499, so 1800 and later make no cell.

    | t | P_t (swap) | qualifying prints in (t, t+600] | U | D | y_top | y_bot | j* | k* |
    | --- | --- | --- | --- | --- | --- | --- | --- | --- |
    | 1030 | none: first print is #2 at 1040 | dropped_no_price | | | | | | |
    | 1060 | 0.01 (#4, last of 1050) | #5 .012, #6 .012, #10 .015, #12 .016 | .016 | .01 | 0 | 1 | ⌊ln 1.6/u⌋ = ⌊4.93⌋ = 4 | 0 |
    | 1300 | 0.012 (#6) | #10 .015, #12 .016, #13 .022, #14 .02, #15 .018 | .022 | .012 | 0 | 1 | ⌊ln 1.8333/u⌋ = ⌊6.36⌋ = 6 | 0 |
    | 1900 | 0.018 (#15) | #16 .017, #17 .0175, #18 .016; death price 0 at 2500 | .018 | 0 | 1 | 0 | 0 | J = 49 |

    At 1300, U is #13's 0.022, the first print of second 1700, though P(1700) is #14's 0.02 (TKH-08: every print).
    #11 (0.02 on the curve after the migration) is in no U. The cell at 1900 holds the rug: died and rugged in window.

    Holdings (transfers with time ≤ t; curve, pool and cex are labelled), and the counted sales of the window, each
    c = min(tokens, remaining), binned by its own price p against P_t: above when p ≥ P_t at min(⌊ln(p/P_t)/u⌋, j*),
    below at min(⌊ln(P_t/p)/u⌋, k*):

    | t | balances (Q) | sale: holder c @ p → bin | holder events (≥ m_h·Q; y_h = sold ≥ δ·balance) |
    | --- | --- | --- | --- |
    | 1060 | A 11000, B 20000, C 5000 (36000); pool share 64000/100000 | A 5000 @.012 → top 1 (⌊1.91⌋); C 2000 @.009 → bottom ⌊1.11⌋ = 1, clamped to k* = 0; B 1000 @.014 → top 3 (⌊3.53⌋); B 10000 @.016 → top 4; D's sale #11 is not counted (D bought after t) | A 5000 < 5500: 0; B 11000 ≥ 10000: 1; C 2000 < 2500: 0 |
    | 1300 | A 5000, B 21000, C 5000, D 4000 (35000) | C 2000 @.009 → bottom ⌊3.02⌋ clamped to 0; B 1000 @.014 → top 1 (⌊1.62⌋); D 1000 @.02 (inactive venue, still a sale) → top 5 (⌊5.36⌋); B 10000 @.016 → top 3 (⌊3.02⌋); A sells 6000 @.018 but held 5000 at t: c = 5000 → top 4 (⌊4.25⌋) | A 5000 ≥ 2500: 1; B 11000 ≥ 10500: 1; C 2000 < 2500: 0; D 1000 < 2000: 0 |
    | 1900 | A 1000, B 10000, C 6000, D 5000 (22000) | D 2000 @.017 → bottom 0 (⌊0.60⌋); B 4000 @.0175 → bottom 0 (⌊0.30⌋); C 5000 @.016 → bottom 1 (⌊1.24⌋); A 1000 @.0125 → bottom 3 (⌊3.83⌋); C 1000 @.005 → bottom 13 (⌊13.44⌋) | A 1000 < 1100: dust; B 4000 < 5000: 0; C 6000 ≥ 3000: 1; D 2000 < 2500: 0; all rugged in window |

    Counts: dropped_no_price 1, dropped_dust_holders 1, died_in_window 1, rugged_in_window 1, the rest 0.
    """
    found = tg.labels(twenty(), SMALL)
    cells = found.cells.select("t", "y_top", "y_bot", "j_star", "k_star", "rugged_in_window").rows()
    assert cells == [(1060, 0, 1, 4, 0, False), (1300, 0, 1, 6, 0, False), (1900, 1, 0, 0, 49, True)]
    selling = found.cells.select("S_top", "S_bot").rows()
    assert selling[0] == (reached({1: 5000, 3: 1000, 4: 10000}, 4, 36000.0), reached({0: 2000}, 0, 36000.0))
    assert selling[1] == (reached({1: 1000, 3: 10000, 4: 5000, 5: 1000}, 6, 35000.0), reached({0: 2000}, 0, 35000.0))
    assert selling[2] == (reached({}, 0, 22000.0), reached({0: 6000, 1: 5000, 3: 1000, 13: 1000}, 49, 22000.0))
    assert found.holders.select("t", "holder_id", "y_h", "rugged_in_window").rows() == [
        (1060, "A", 0, False), (1060, "B", 1, False), (1060, "C", 0, False),
        (1300, "A", 1, False), (1300, "B", 1, False), (1300, "C", 0, False), (1300, "D", 0, False),
        (1900, "B", 0, True), (1900, "C", 1, True), (1900, "D", 0, True),
    ]


def test_twenty_swaps_give_the_counts_and_the_sample_of_the_hand_table() -> None:
    """The counts of the table above; episodes ⌊(t − 1000) / 600⌋ are 0, 0, 1: two, over three cells (TKH-12)."""
    found = tg.labels(twenty(), SMALL)
    assert found.counts == {"dropped_no_price": 1, "dropped_no_quote": 0, "dropped_no_holders": 0,
                            "dropped_dust_holders": 1, "died_in_window": 1, "rugged_in_window": 1, "sales_unpriced": 0}
    assert tg.sample(found.cells, found.holders, SMALL.H) == {"launches": 1, "episodes": 2, "cells": 3, "holders": 10}


def test_the_label_frames_have_the_documented_columns_and_types() -> None:
    found = tg.labels(twenty(), SMALL)
    assert found.cells.schema == pl.Schema(tg.CELL_SCHEMA) and found.holders.schema == pl.Schema(tg.HOLDER_SCHEMA)
    assert found.cells["created"].to_list() == [1000, 1000, 1000]


def test_the_row_order_of_the_frames_changes_no_label() -> None:
    made = twenty()
    shuffled = made._replace(swaps=made.swaps.reverse(), transfers=made.transfers.sample(fraction=1.0, shuffle=True, seed=3),
                             venues=made.venues.reverse(), quote_usd=made.quote_usd.reverse())
    first, second = tg.labels(made, SMALL), tg.labels(shuffled, SMALL)
    assert first.cells.equals(second.cells) and first.holders.equals(second.holders) and first.counts == second.counts


def test_the_default_grid_is_the_early_offsets_then_hourly_while_alive_and_observed() -> None:
    config = tg.TargetConfig()
    assert tg.grid(0, None, 86_400 + 7_200, config) == [60, 300, 900, 1800, 3600, 7200]
    assert tg.grid(0, 3600, 10**9, config) == [60, 300, 900, 1800]  # t < end
    assert tg.grid(0, 3601, 10**9, config)[-1] == 3600
    assert tg.grid(0, None, 86_400 + 59, config) == []
    assert tg.grid(100, None, 100 + 86_400 + 300, config) == [160, 400]


def test_the_grid_is_a_set_so_an_early_offset_on_a_multiple_of_g_is_one_cell() -> None:
    assert tg.grid(0, None, 86_400 + 1800, tg.TargetConfig(grid_step=300)) == [60, 300, 600, 900, 1200, 1500, 1800]


def test_the_bins_are_computed_as_written() -> None:
    config = tg.TargetConfig()
    assert tg.last_bin(config) == 463
    u = math.log1p(0.01)
    for ratio in (1.0, 1.0099, 1.01, 1.0201, 7.3, 99.9):
        assert tg.top_bin(ratio, config, 463) == min(math.floor(math.log(ratio) / u), 463)
    assert tg.top_bin(1e6, config, 463) == 463 and tg.bottom_bin(1.0, 0.0, config, 463) == 463
    assert tg.bottom_bin(1.0, 1 / 1.5, config, 463) == math.floor(math.log(1.5) / u)


def one_launch(swaps: list[tuple], moves: list[tuple], end: int | None = None, kind: str = "alive",
               usd: list[tuple] | None = None) -> TokenMarket:
    """A launch created at 0 with a curve quoted in SOL and a pool from 50,000 quoted in USDC, fetched to 200,000."""
    venues = [("solana", "L1", "C", "curve", 0, 0, "SOL"), ("solana", "L1", "P", "pool", 1, 50_000, "USDC")]
    made = market([("solana", "L1", 0, end, kind, 200_000)], venues, swaps, moves, [("solana", "curve", "pool")],
                  usd if usd is not None else [("SOL", 0, 100.0), ("USDC", 0, 1.0)])
    check_token_market(made)
    return made


def test_a_cell_without_its_active_venues_usd_is_dropped_no_quote_and_without_a_price_dropped_no_price() -> None:
    swaps = [swap(10, 0, "A", "buy", 100.0, 1.0, "C")]
    moves = [move(0, 0, None, "curve", 1000.0), move(10, 0, "curve", "A", 100.0)]
    found = tg.labels(one_launch(swaps, moves, usd=[("SOL", 0, 100.0), ("USDC", 54_000, 1.0)]))
    assert found.cells["t"].to_list() == [60, 300, 900, 1800, 3600, 7200, 10800, 14400, 18000, 21600, 25200, 28800,
                                          32400, 36000, 39600, 43200, 46800, 54000] + list(range(57600, 113_401, 3600))
    assert found.counts["dropped_no_quote"] == 1  # 50,400: the pool is active from 50,000, USDC priced from 54,000
    assert found.counts["dropped_no_price"] == 0


def test_a_cell_with_no_holders_has_no_selling_label_and_is_counted() -> None:
    swaps = [swap(10, 0, "A", "buy", 100.0, 1.0, "C"), swap(20, 0, "A", "sell", 100.0, 1.0, "C")]
    moves = [move(0, 0, None, "curve", 1000.0), move(10, 0, "curve", "A", 100.0), move(20, 0, "A", "curve", 100.0)]
    found = tg.labels(one_launch(swaps, moves, end=100, kind="dead", usd=[("SOL", 0, 100.0), ("USDC", 0, 1.0)]))
    assert found.cells.select("t", "S_top", "S_bot").rows() == [(60, None, None)]
    assert found.holders.height == 0 and found.counts["dropped_no_holders"] == 1


def test_a_sale_that_counts_nothing_is_in_no_count_and_an_unpriced_counted_sale_still_makes_the_holder_event() -> None:
    swaps = [swap(10, 0, "A", "buy", 100.0, 1.0, "C"), swap(50_100, 0, "A", "sell", 60.0, 30.0, "P"),
             swap(50_200, 0, "B", "buy", 10.0, 30.0, "P"), swap(50_300, 0, "A", "sell", 60.0, 30.0, "P")]
    moves = [move(0, 0, None, "curve", 1000.0), move(10, 0, "curve", "A", 100.0), move(50_000, 0, "curve", "B", 5.0)]
    usd = [("SOL", 0, 100.0), ("USDC", 50_250, 1.0)]
    found = tg.labels(one_launch(swaps, moves, usd=usd))
    row = found.holders.filter(pl.col("t") == 46_800).select("holder_id", "y_h").rows()
    assert row == [("A", 1)]  # sold 60 of 100 unpriced (no USDC before 50,250): counted; the next 40 priced
    cell = found.cells.filter(pl.col("t") == 46_800).row(0, named=True)
    assert sum(value or 0.0 for value in cell["S_top"] + cell["S_bot"]) == 40.0 / 100.0
    assert found.counts["sales_unpriced"] > 0


@pytest.mark.parametrize(("epsilon", "y_top"), [(0.0999, 0), (0.1, 1)])
def test_top_now_holds_when_the_top_stays_within_p_t_times_one_plus_epsilon(epsilon: float, y_top: int) -> None:
    swaps = [swap(10, 0, "A", "buy", 1000.0, 1.0, "C"), swap(100, 0, "A", "buy", 1000.0, 1.1, "C")]
    moves = [move(0, 0, None, "curve", 10_000.0), move(10, 0, "curve", "A", 1000.0), move(100, 0, "curve", "A", 1000.0)]
    found = tg.labels(one_launch(swaps, moves), tg.TargetConfig(epsilon=epsilon))
    assert found.cells.filter(pl.col("t") == 60).select("y_top", "y_bot").row(0) == (y_top, 1)


def test_an_unpriced_sale_of_nothing_still_held_is_not_counted_unpriced() -> None:
    moves = [move(0, 0, None, "curve", 1000.0), move(10, 0, "curve", "A", 100.0)]
    usd = [("SOL", 0, 100.0), ("USDC", 60_000, 1.0)]
    sold = [swap(10, 0, "A", "buy", 100.0, 1.0, "C"), swap(50_100, 0, "A", "sell", 100.0, 30.0, "P")]
    again = [*sold, swap(50_150, 0, "A", "sell", 50.0, 30.0, "P")]  # c = 0 in every cell holding A's 100
    first = tg.labels(one_launch(sold, moves, usd=usd)).counts["sales_unpriced"]
    assert first > 0 and tg.labels(one_launch(again, moves, usd=usd)).counts["sales_unpriced"] == first


def bare(end: int | None = None, kind: str = "alive", chain: str = "solana", launch_id: str = "L1") -> px.Launch:
    """A launch with one venue and no swaps, for the functions that read only its row."""
    return px.Launch(chain, launch_id, 0, end, kind, 10**6, [px.Venue(0, "C", "SOL")], [])


def sale(holder: str, amount: float, price: float | None) -> px.Trade:
    """A sell swap by place order of its own; its quote amount is not read by the target."""
    return px.Trade(1, 1, 0, holder, "sell", amount, 0.0, "C", price, True)


def test_the_grid_stops_at_observed_until_minus_h_when_the_launch_has_an_end_too_and_offset_zero_is_a_cell() -> None:
    assert tg.grid(0, 10**9, 86_400 + 1800, tg.TargetConfig()) == [60, 300, 900, 1800]
    assert tg.grid(5, None, 105, tg.TargetConfig(H=100, grid_early=(0, 60), grid_step=1000)) == [5]  # reach 0


def test_the_death_price_is_in_the_extremes_only_when_t_is_before_the_end() -> None:
    launch = bare(end=100, kind="rugged")
    assert tg.extremes(launch, [], [], 100, 2.0, 50) == (2.0, 2.0)  # t = end: the launch is not alive at t
    assert tg.extremes(launch, [], [], 99, 2.0, 50) == (2.0, 0.0)


@pytest.mark.parametrize(("epsilon", "later", "y_top", "y_bot"), [
    (0.5, 1.5, 1, 1), (0.5, 1.5000001, 0, 1), (1.0, 0.5, 1, 1), (1.0, 0.4, 1, 0)])
def test_top_now_and_bottom_now_hold_at_their_exact_bounds(epsilon: float, later: float, y_top: int,
                                                           y_bot: int) -> None:
    """P_t = 1: the top's bound is 1 + ε and the bottom's 1 / (1 + ε), each exact in binary for these ε."""
    cell = tg.price_labels(bare(), [0, 10], [1.0, later], 5, tg.TargetConfig(H=100, epsilon=epsilon))
    assert (cell.y_top, cell.y_bot) == (y_top, y_bot)


CONFIG_10 = tg.TargetConfig(w=0.1, M=100.0)  # u = ln 1.1, J = 49
AT_ONE = tg.Cell(0, 1.0, 0, 0, 49, 49)


def test_a_counted_sale_of_less_than_one_token_counts_and_the_totals_are_exact() -> None:
    holding = Holdings({"A": 0.5, "B": 1.0}, 1.5, {})
    found = tg.selling([sale("A", 0.5, None)], holding, AT_ONE, CONFIG_10)
    assert found.sold == {"A": 0.5} and found.unpriced == 1
    found = tg.selling([sale("A", 0.25, None), sale("B", 0.25, None)], holding, AT_ONE, CONFIG_10)
    assert found.sold == {"A": 0.25, "B": 0.25} and found.unpriced == 2


def test_a_sale_at_exactly_p_t_is_above_side_bin_zero_and_sales_in_one_bin_add() -> None:
    holding = Holdings({"A": 1.0}, 1.0, {})
    found = tg.selling([sale("A", 0.25, 1.0), sale("A", 0.5, 1.0)], holding, AT_ONE, CONFIG_10)
    assert found.above[0] == 0.75 and found.below[0] == 0.0 and sum(found.above) + sum(found.below) == 0.75


def test_a_holder_of_exactly_m_h_times_q_is_kept_and_a_sale_of_exactly_delta_of_the_balance_is_the_event() -> None:
    config = tg.TargetConfig(m_h=0.25, delta=0.25)
    holding = Holdings({"a": 1.0, "b": 3.0, "d": 0.1, "e": 0.1}, 4.0, {})
    # a is exactly 0.25 Q and sold exactly 0.25 of its balance; b sold nothing; d and e are dust
    assert tg.holder_events(holding, {"a": 0.25}, config) == ([("a", 1), ("b", 0)], 2)


def kept(launch: px.Launch, cell: tg.Cell, holding: Holdings, config: tg.TargetConfig,
         out: tg.LaunchLabels) -> tg.LaunchLabels:
    """kept_cell on no sells, returning `out`."""
    tg.kept_cell(launch, cell, holding, [], config, out)
    return out


def test_kept_cells_add_to_the_counts_and_a_cell_without_holders_has_no_selling_lists() -> None:
    config = tg.TargetConfig(H=100, m_h=0.1)
    out = tg.LaunchLabels([], [], dict.fromkeys(tg.COUNTS, 0))
    for _ in range(2):
        kept(bare(end=100, kind="rugged"), tg.Cell(50, 1.0, 0, 0, 0, 0), Holdings({}, 0.0, {}), config, out)
    assert out.counts["died_in_window"] == 2 and out.counts["rugged_in_window"] == 2
    assert out.counts["dropped_no_holders"] == 2 and len(out.cells) == 2
    assert all(row[8] is None and row[9] is None for row in out.cells)
    out = tg.LaunchLabels([], [], dict.fromkeys(tg.COUNTS, 0))
    for _ in range(2):
        kept(bare(), tg.Cell(50, 1.0, 0, 0, 0, 0), Holdings({"a": 1.0, "d": 0.1, "e": 0.1}, 1.2, {}), config, out)
    assert out.counts["dropped_dust_holders"] == 4 and len(out.holders) == 2


def test_a_cell_at_the_launchs_end_is_not_a_death_in_its_window() -> None:
    out = kept(bare(end=100, kind="rugged"), tg.Cell(100, 1.0, 0, 0, 0, 0), Holdings({}, 0.0, {}),
               tg.TargetConfig(H=100), tg.LaunchLabels([], [], dict.fromkeys(tg.COUNTS, 0)))
    assert out.counts["died_in_window"] == 0 and out.counts["rugged_in_window"] == 0 and out.cells[0][10] is False


def test_every_cell_without_a_price_or_a_quote_is_counted_not_only_the_first() -> None:
    swaps = [swap(5000, 0, "A", "buy", 100.0, 1.0, "C")]
    moves = [move(0, 0, None, "curve", 1000.0), move(5000, 0, "curve", "A", 100.0)]
    assert tg.labels(one_launch(swaps, moves)).counts["dropped_no_price"] == 5  # 60, 300, 900, 1800, 3600
    swaps = [swap(10, 0, "A", "buy", 100.0, 1.0, "C")]
    moves = [move(0, 0, None, "curve", 1000.0), move(10, 0, "curve", "A", 100.0)]
    usd = [("SOL", 0, 100.0), ("USDC", 57_000, 1.0)]
    assert tg.labels(one_launch(swaps, moves, usd=usd)).counts["dropped_no_quote"] == 2  # 50,400 and 54,000


def test_a_ledger_refusal_names_the_launch_and_the_cell() -> None:
    venues = [("solana", "L1", "C", "curve", 0, 0, "SOL")]
    made = market([("solana", "L1", 0, None, "alive", 200_000)], venues, [swap(10, 0, "A", "buy", 100.0, 1.0, "C")],
                  [move(0, 0, "A", "B", 100.0)], [], [("SOL", 0, 100.0)])
    with pytest.raises(LayoutRefused, match="solana:L1 at 60"):
        tg.labels(made)


def test_a_launch_without_transfers_is_labelled_with_no_holders() -> None:
    venues = [("solana", "L1", "C", "curve", 0, 0, "SOL")]
    made = market([("solana", "L1", 0, None, "alive", 90_000)], venues, [swap(10, 0, "A", "buy", 100.0, 1.0, "C")],
                  None, None, [("SOL", 0, 100.0)])
    found = tg.labels(made)
    assert found.cells.height > 0 and found.counts["dropped_no_holders"] == found.cells.height
    assert found.holders.height == 0


def test_the_price_floor_is_the_configs() -> None:
    swaps = [swap(10, 0, "A", "buy", 100.0, 1.0, "C")]  # 100 USD
    moves = [move(0, 0, None, "curve", 1000.0), move(10, 0, "curve", "A", 100.0)]
    found = tg.labels(one_launch(swaps, moves), tg.TargetConfig(q_min=200.0))
    assert found.cells.height == 0 and found.counts["dropped_no_price"] > 0


def test_two_launches_on_two_chains_give_every_row_and_the_sample_counts_them_apart() -> None:
    config = tg.TargetConfig(H=100, grid_early=(60,), grid_step=1000, m_h=0.1)
    venues, swaps, moves = [], [], []
    for chain in ("solana", "ethereum"):
        venues.append((chain, "L1", "C", "curve", 0, 0, "SOL"))
        swaps.append(swap(10, 0, "A", "buy", 100.0, 1.0, "C", chain=chain))
        moves += [move(0, 0, None, "curve", 1000.0, chain=chain), move(10, 0, "curve", "A", 100.0, chain=chain)]
    launches = [("solana", "L1", 0, None, "alive", 1100), ("ethereum", "L1", 0, None, "alive", 1100)]
    made = market(launches, venues, swaps, moves, [("solana", "curve", "pool")], [("SOL", 0, 100.0)])
    check_token_market(made)
    found = tg.labels(made, config)
    assert found.cells.select("chain", "t").rows() == [("ethereum", 60), ("ethereum", 1000), ("solana", 60),
                                                       ("solana", 1000)]
    assert found.holders.select("chain", "holder_id").rows() == [("ethereum", "A"), ("ethereum", "curve")] * 2 + [
        ("solana", "A")] * 2
    assert tg.sample(found.cells, found.holders, 100) == {"launches": 2, "episodes": 4, "cells": 4, "holders": 6}


def test_the_frames_are_built_with_the_row_orientation_named() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # polars warns when it has to infer the orientation
        tg.labels(twenty(), SMALL)


def test_the_sample_counts_launches_and_episodes_by_chain_launch_and_block_of_h() -> None:
    cells = pl.DataFrame({"chain": ["solana", "solana", "solana", "ethereum"], "launch_id": ["L1", "L1", "L2", "L1"],
                          "t": [1060, 1160, 1060, 1060], "created": [1000] * 4})
    holders = pl.DataFrame({"x": [1, 2]})
    assert tg.sample(cells, holders, 100) == {"launches": 3, "episodes": 4, "cells": 4, "holders": 2}


def test_an_episode_is_the_block_of_t_minus_created_not_of_their_sum() -> None:
    cells = pl.DataFrame({"chain": ["s", "s"], "launch_id": ["L", "L"], "t": [60, 80], "created": [30, 30]})
    assert tg.sample(cells, cells.clear(), 100)["episodes"] == 1
