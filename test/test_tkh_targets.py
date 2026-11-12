"""TKH-07 to TKH-12: the grid, top and bottom now, the level bins, the selling target, the holder event, episodes and
the dropped counts; and TKH-26 item 13, twenty swaps across a migration and a rug, labelled by hand."""
import math

import polars as pl
import pytest

from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket, check_token_market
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
