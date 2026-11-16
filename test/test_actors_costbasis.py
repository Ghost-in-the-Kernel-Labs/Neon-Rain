"""Cost basis by raw address (TODO 10.3): known and unknown pools, average cost, pro rata removals, oversold, labels.

Every wallet is made up and every number is computed by hand in the comment above its test. Prices are quote units
(SOL) per token. One launch "L" on chain "solana"; "POOL" is a labelled pool.
"""
import math
import random

import polars as pl
import pytest

from neonrain.actors.costbasis import COLUMNS, position_at, positions, unknown_basis_share
from neonrain.tokenharness.market import LABELS, SWAPS, TRANSFERS

LABELLED = [("solana", "POOL", "pool"), ("solana", "BURNADDR", "burn")]


def swap(t: int, h: int, i: int, who: str, side: str, tokens: float, quote: float) -> tuple:
    return ("solana", "L", t, h, i, who, side, tokens, quote, "v0")


def move(t: int, h: int, i: int, src: str | None, dst: str | None, amount: float) -> tuple:
    return ("solana", "L", t, h, i, src, dst, amount)


def run(swaps: list[tuple], transfers: list[tuple] | None = None) -> pl.DataFrame:
    frames = (pl.DataFrame(swaps, schema=SWAPS, orient="row"), pl.DataFrame(transfers or [], schema=TRANSFERS, orient="row"),
              pl.DataFrame(LABELLED, schema=LABELS, orient="row"))
    return positions(*frames)


def of(frame: pl.DataFrame, holder: str) -> pl.DataFrame:
    return frame.filter(pl.col("holder_id") == holder)


def last(frame: pl.DataFrame, holder: str) -> dict:
    return of(frame, holder).row(-1, named=True)


def test_the_columns_are_the_documented_ones() -> None:
    frame = run([swap(1, 1, 0, "A", "buy", 100, 10)])
    assert frame.schema == pl.Schema(COLUMNS)
    assert frame.columns == ["chain", "launch_id", "holder_id", "time", "height", "index", "known_qty", "unknown_qty",
                             "known_cost", "avg_cost", "realized_pnl", "proceeds_unknown_basis", "oversold"]


# A buys 100 for 10 (known 100, cost 10, avg 0.1); buys 100 for 30 (known 200, cost 40, avg 0.2).
def test_two_buys_at_two_prices_average() -> None:
    a = of(run([swap(1, 1, 0, "A", "buy", 100, 10), swap(2, 1, 0, "A", "buy", 100, 30)]), "A")
    assert a["known_qty"].to_list() == [100, 200]
    assert a["known_cost"].to_list() == [10, 40]
    assert a["avg_cost"].to_list() == pytest.approx([0.1, 0.2])
    assert a["unknown_qty"].to_list() == [0, 0]


# After the two buys A sells 50 for 20: average cost 0.2, the 50 cost 10, realized 20 - 10 = 10; known 150, cost 30.
def test_a_partial_sell_keeps_the_average_and_books_the_gain() -> None:
    a = last(run([swap(1, 1, 0, "A", "buy", 100, 10), swap(2, 1, 0, "A", "buy", 100, 30),
                  swap(3, 1, 0, "A", "sell", 50, 20)]), "A")
    assert (a["known_qty"], a["known_cost"], a["realized_pnl"]) == (150, pytest.approx(30), pytest.approx(10))
    assert a["avg_cost"] == pytest.approx(0.2)
    assert a["proceeds_unknown_basis"] == 0 and a["oversold"] == 0


# A sold all 150 left for 15 at the end: cost 30, realized 10 + (15 - 30) = -5; nothing known, so avg_cost is null.
def test_selling_everything_empties_the_position_and_avg_cost_is_null() -> None:
    a = last(run([swap(1, 1, 0, "A", "buy", 100, 10), swap(2, 1, 0, "A", "buy", 100, 30),
                  swap(3, 1, 0, "A", "sell", 50, 20), swap(4, 1, 0, "A", "sell", 150, 15)]), "A")
    assert (a["known_qty"], a["known_cost"], a["avg_cost"]) == (0, 0, None)
    assert a["realized_pnl"] == pytest.approx(-5)


# D buys 400 for 40 and sends 100 to B (D: known 300, cost 30, no PnL). B bought 100 for 10 first (avg 0.1), so B
# then holds known 100 and unknown 100. B sells 100 for 30: held 200, known part 50, unknown part 50.
# Proceeds split 15 and 15; realized = 15 - 0.1 x 50 = 10; unknown proceeds 15; B keeps known 50, unknown 50,
# cost 10 - 5 = 5, avg 0.1.
def test_a_received_transfer_then_a_sell_is_mixed_pro_rata() -> None:
    frame = run([swap(1, 1, 0, "B", "buy", 100, 10), swap(1, 2, 0, "D", "buy", 400, 40),
                 swap(3, 1, 0, "B", "sell", 100, 30)], [move(2, 1, 0, "D", "B", 100)])
    b = last(frame, "B")
    after_send = frame.filter((pl.col("holder_id") == "D") & (pl.col("time") == 2)).row(0, named=True)
    assert (after_send["known_qty"], after_send["known_cost"], after_send["realized_pnl"]) == (300, pytest.approx(30), 0)
    assert after_send["unknown_qty"] == 0
    received = frame.filter((pl.col("holder_id") == "B") & (pl.col("time") == 2)).row(0, named=True)
    assert (received["known_qty"], received["unknown_qty"]) == (100, 100)
    assert (b["known_qty"], b["unknown_qty"]) == (pytest.approx(50), pytest.approx(50))
    assert b["known_cost"] == pytest.approx(5) and b["avg_cost"] == pytest.approx(0.1)
    assert b["realized_pnl"] == pytest.approx(10) and b["proceeds_unknown_basis"] == pytest.approx(15)


# A mint to E adds 100 unknown; E bought 100 for 20 (avg 0.2). A burn of 50 (to_id null): known part 25, unknown 25,
# cost falls 0.2 x 25 = 5 -> known 75, unknown 75, cost 15, avg 0.2; a burn books no PnL.
def test_a_mint_adds_unknown_and_a_burn_removes_pro_rata() -> None:
    frame = run([swap(1, 1, 0, "E", "buy", 100, 20)], [move(2, 1, 0, None, "E", 100), move(3, 1, 0, "E", None, 50)])
    minted = of(frame, "E").row(1, named=True)
    assert (minted["known_qty"], minted["unknown_qty"]) == (100, 100)
    e = last(frame, "E")
    assert (e["known_qty"], e["unknown_qty"]) == (75, 75)
    assert e["known_cost"] == pytest.approx(15) and e["avg_cost"] == pytest.approx(0.2)
    assert e["realized_pnl"] == 0 and e["proceeds_unknown_basis"] == 0


# G is minted 1000 in total (tolerance 1e-6) and buys 10 for 1 (avg 0.1), then sells 15 for 3: 5 more than held, so
# oversold 5; the 10 held go, all known: proceeds known 3 x 10/15 = 2, realized 2 - 0.1 x 10 = 1; position floored at 0.
def test_an_oversell_is_counted_not_refused_and_the_position_is_floored() -> None:
    frame = run([swap(1, 1, 0, "G", "buy", 10, 1), swap(2, 1, 0, "G", "sell", 15, 3)],
                [move(1, 0, 0, None, "M", 1000)])
    g = last(frame, "G")
    assert g["oversold"] == pytest.approx(5) and g["realized_pnl"] == pytest.approx(1)
    assert (g["known_qty"], g["unknown_qty"], g["known_cost"], g["avg_cost"]) == (0, 0, 0, None)


# A sell short by less than the tolerance (1e-9 x 1000 = 1e-6) is rounding: nothing oversold, position 0.
def test_a_shortfall_within_the_tolerance_is_not_oversold() -> None:
    frame = run([swap(1, 1, 0, "G", "buy", 10, 1), swap(2, 1, 0, "G", "sell", 10 + 1e-8, 3)],
                [move(1, 0, 0, None, "M", 1000)])
    assert last(frame, "G")["oversold"] == 0 and last(frame, "G")["known_qty"] == 0


# A labelled pool is not a position: a swap by POOL gives no row, a transfer to POOL (not a swap leg) is only the
# sender's outgoing (H: bought 100 for 10, sends 40 to POOL: known 60, cost 6; sends 10 to the labelled burn address:
# known 50, cost 5), and POOL sending 7 to H is an incoming plain transfer: unknown 7.
def test_a_labelled_address_is_never_a_holder() -> None:
    frame = run([swap(1, 1, 0, "H", "buy", 100, 10), swap(2, 1, 0, "POOL", "buy", 5, 1)],
                [move(3, 1, 0, "H", "POOL", 40), move(4, 1, 0, "H", "BURNADDR", 10), move(5, 1, 0, "POOL", "H", 7)])
    assert set(frame["holder_id"]) == {"H"}
    rows = of(frame, "H")
    assert rows["known_qty"].to_list() == [100, 60, 50, 50]
    assert rows["known_cost"].to_list() == [10, pytest.approx(6), pytest.approx(5), pytest.approx(5)]
    assert rows["unknown_qty"].to_list() == [0, 0, 0, 7]  # POOL sending to H is an incoming plain transfer


# J buys 100 for 10 at key (5, 1, 0); the pool's token leg has the same key. It is not processed again: J holds 100
# known, 0 unknown, in one row. The same transfer under another key is a plain incoming one: 100 unknown.
def test_the_token_leg_of_a_swap_is_not_counted_twice() -> None:
    once = run([swap(5, 1, 0, "J", "buy", 100, 10)], [move(5, 1, 0, "POOL", "J", 100)])
    assert once.height == 1
    assert (last(once, "J")["known_qty"], last(once, "J")["unknown_qty"]) == (100, 0)
    twice = run([swap(5, 1, 0, "J", "buy", 100, 10)], [move(5, 1, 1, "POOL", "J", 100)])
    assert (last(twice, "J")["known_qty"], last(twice, "J")["unknown_qty"]) == (100, 100)
    sold = run([swap(5, 1, 0, "J", "buy", 100, 10), swap(6, 1, 0, "J", "sell", 100, 12)],
               [move(5, 1, 0, "POOL", "J", 100), move(6, 1, 0, "J", "POOL", 100)])
    assert sold.height == 2 and last(sold, "J")["realized_pnl"] == pytest.approx(2)


# Two events in second 7, listed in reverse of their key: buy 100 for 10 at (7, 1, 0), sell 50 for 10 at (7, 1, 1).
# In key order: realized 10 - 0.1 x 50 = 5, known 50, nothing oversold. Run backwards the sell would be oversold.
def test_two_events_in_one_second_are_ordered_by_key() -> None:
    k = run([swap(7, 1, 1, "K", "sell", 50, 10), swap(7, 1, 0, "K", "buy", 100, 10)])
    assert k["index"].to_list() == [0, 1]
    row = last(k, "K")
    assert (row["known_qty"], row["realized_pnl"], row["oversold"]) == (50, pytest.approx(5), 0)
    by_height = run([swap(7, 2, 0, "K", "sell", 50, 10), swap(7, 1, 9, "K", "buy", 100, 10)])
    assert by_height["height"].to_list() == [1, 2] and last(by_height, "K")["oversold"] == 0


# A has events at 10 (buy 100 for 10), 20 (sell 40 for 8), 30 (buy 60 for 12); B one at 25 (buy 10 for 1).
# At 5 nobody; at 10 (a second with an event) A is known 100; at 15 (between events) still 100; at 20 A is known 60,
# realized 8 - 0.1 x 40 = 4; at 30 A is known 120, cost 6 + 12 = 18, and B is present with 10.
def test_position_at_takes_the_last_event_at_or_before_t() -> None:
    frame = run([swap(10, 1, 0, "A", "buy", 100, 10), swap(20, 1, 0, "A", "sell", 40, 8),
                 swap(25, 1, 0, "B", "buy", 10, 1), swap(30, 1, 0, "A", "buy", 60, 12)])
    assert position_at(frame, 5).height == 0
    assert position_at(frame, 10)["known_qty"].to_list() == [100]
    assert position_at(frame, 15)["known_qty"].to_list() == [100]
    at20 = position_at(frame, 20).row(0, named=True)
    assert (at20["known_qty"], at20["realized_pnl"]) == (60, pytest.approx(4))
    at30 = position_at(frame, 30)
    assert at30["holder_id"].to_list() == ["A", "B"] and at30.columns == frame.columns
    assert at30["known_qty"].to_list() == [120, 10] and at30["known_cost"].to_list() == [pytest.approx(18), 1]


# After the mixed case above at second 3: D known 300, B known 50 and unknown 50, so unknown 50 over held
# 300 + 50 + 50 = 400, 0.125; at second 1 everything is known, 0; at second 0 nothing is held, NaN.
def test_unknown_basis_share() -> None:
    frame = run([swap(1, 1, 0, "B", "buy", 100, 10), swap(1, 2, 0, "D", "buy", 400, 40),
                 swap(3, 1, 0, "B", "sell", 100, 30)], [move(2, 1, 0, "D", "B", 100)])
    assert unknown_basis_share(position_at(frame, 3)) == pytest.approx(0.125)
    assert unknown_basis_share(position_at(frame, 1)) == 0
    assert math.isnan(unknown_basis_share(position_at(frame, 0)))


# Defect 1 (R-052 A): with nothing unknown a sell's known part is the whole sell. A buys 3.0 for 0.3 and sells 0.1 for
# 0.02: taken x known / held would give 0.10000000000000002, leave 1.4e-17 unknown and book negative unknown proceeds.
# Here known is 3.0 - 0.1 exactly, unknown 0 and unknown proceeds 0, and the same over 200 seeded random buy-sells.
def test_with_nothing_unknown_a_sell_takes_only_known_exactly() -> None:
    a = last(run([swap(1, 1, 0, "A", "buy", 3.0, 0.3), swap(2, 1, 0, "A", "sell", 0.1, 0.02)]), "A")
    assert (a["known_qty"], a["unknown_qty"], a["proceeds_unknown_basis"]) == (3.0 - 0.1, 0, 0)
    rng = random.Random(10_3)
    for _ in range(200):
        bought, sold = rng.uniform(0.1, 1000), rng.uniform(0.0001, 0.999)
        a = last(run([swap(1, 1, 0, "A", "buy", bought, 1), swap(2, 1, 0, "A", "sell", bought * sold, 1)]), "A")
        assert a["unknown_qty"] == 0 and a["proceeds_unknown_basis"] == 0
        assert a["known_qty"] == bought - bought * sold


# Defect 1's mirror: with nothing known (U was only sent 3.0) a send of 0.1 leaves known 0 and unknown 3.0 - 0.1.
def test_with_nothing_known_a_removal_takes_only_unknown_exactly() -> None:
    u = last(run([], [move(1, 1, 0, "X", "U", 3.0), move(2, 1, 0, "U", "V", 0.1)]), "U")
    assert (u["known_qty"], u["unknown_qty"], u["known_cost"]) == (0, 3.0 - 0.1, 0)


# Defect 2 (R-052 A, TKH-04 Precision 3): the tolerance is 1e-9 x the mints strictly earlier than the event. G sells
# 1e-8 more than held at second 2 and the only mint (1000) comes at second 3: tolerance 0, so 1e-8 is oversold.
def test_the_tolerance_counts_only_mints_before_the_event() -> None:
    frame = run([swap(1, 1, 0, "G", "buy", 10, 1), swap(2, 1, 0, "G", "sell", 10 + 1e-8, 3)],
                [move(3, 0, 0, None, "M", 1000)])
    assert last(frame, "G")["oversold"] == pytest.approx(1e-8)
    unminted = run([swap(1, 1, 0, "G", "buy", 10, 1), swap(2, 1, 0, "G", "sell", 10 + 1e-8, 3)])
    assert last(unminted, "G")["oversold"] == pytest.approx(1e-8)


# Defect 3 (R-052 A, TKH-03): a swap's token leg is any transfer at the swap's key with the swap's holder on one side,
# whatever the other side is. "VAULT" is not labelled: J's buy of 100 is one row, 100 known and 0 unknown, and VAULT
# gets no row.
def test_the_token_leg_is_dropped_whatever_the_other_side() -> None:
    frame = run([swap(5, 1, 0, "J", "buy", 100, 10)], [move(5, 1, 0, "VAULT", "J", 100)])
    assert frame["holder_id"].to_list() == ["J"]
    assert (last(frame, "J")["known_qty"], last(frame, "J")["unknown_qty"]) == (100, 0)


# Defect 4 (R-052 A): a transfer from an address to itself changes nothing and gives no row. S buys 100 for 10, then
# sends 40 to itself: still known 100, unknown 0, cost 10, one row.
def test_a_self_transfer_is_skipped() -> None:
    frame = run([swap(1, 1, 0, "S", "buy", 100, 10)], [move(2, 1, 0, "S", "S", 40)])
    assert frame.height == 1
    s = last(frame, "S")
    assert (s["known_qty"], s["unknown_qty"], s["known_cost"]) == (100, 0, 10)


# Choice 3, overruled (R-052 A): an oversold sell's excess books its share of the proceeds to proceeds_unknown_basis,
# so known proceeds + unknown proceeds = the sell's proceeds. G holds 10 (avg 0.1) and sells 15 for 3: known 2
# (realized 2 - 1 = 1), unknown 3 x 5/15 = 1. N, holding nothing, sells 4 for 2: all 2 unknown, realized 0, oversold 4.
# Within the tolerance the excess's share is still booked: 3 x 1e-8 / (10 + 1e-8).
def test_an_oversold_sell_books_every_proceed() -> None:
    mint = [move(1, 0, 0, None, "M", 1000)]
    g = last(run([swap(1, 1, 0, "G", "buy", 10, 1), swap(2, 1, 0, "G", "sell", 15, 3)], mint), "G")
    assert (g["realized_pnl"], g["proceeds_unknown_basis"]) == (pytest.approx(1), pytest.approx(1))
    n = last(run([swap(2, 1, 0, "N", "sell", 4, 2)], mint), "N")
    assert (n["realized_pnl"], n["proceeds_unknown_basis"], n["oversold"]) == (0, 2, 4)
    r = last(run([swap(1, 1, 0, "G", "buy", 10, 1), swap(2, 1, 0, "G", "sell", 10 + 1e-8, 3)], mint), "G")
    assert r["oversold"] == 0
    assert r["proceeds_unknown_basis"] == pytest.approx(3 * 1e-8 / (10 + 1e-8), rel=1e-6)


# The sweep's edges (R-057 (5)): each test below holds one line of the rules above at its boundary.
def test_two_incoming_transfers_add_up_in_the_unknown_pool() -> None:
    # 10 then 20 from the labelled pool: unknown 30
    assert last(run([], [move(1, 1, 0, "POOL", "A", 10), move(2, 1, 0, "POOL", "A", 20)]), "A")["unknown_qty"] == 30


def test_oversold_amounts_add_up() -> None:
    # nothing minted, so the tolerance is 0: removing 5 then 3 from nothing oversells 8
    a = last(run([], [move(1, 1, 0, "A", "POOL", 5), move(2, 1, 0, "A", "POOL", 3)]), "A")
    assert a["oversold"] == 8


# One mint of 1e9 before: the tolerance is 1e-9 x 1e9 = 1.0 exactly. A holds 10 and sends 11: the excess 1.0 is not
# above the tolerance, so it is rounding, not oversold.
def test_an_excess_exactly_at_the_tolerance_is_not_oversold() -> None:
    a = last(run([swap(2, 1, 0, "A", "buy", 10, 1)], [move(1, 1, 0, None, "M", 1e9), move(3, 1, 0, "A", "POOL", 11)]),
             "A")
    assert a["oversold"] == 0


def test_with_nothing_minted_any_excess_is_oversold() -> None:
    a = last(run([swap(1, 1, 0, "A", "buy", 10, 1)], [move(2, 1, 0, "A", "POOL", 10.0000000005)]), "A")
    assert a["oversold"] == pytest.approx(5e-10, rel=1e-3)


def test_the_tolerance_counts_every_earlier_mint() -> None:
    # two mints of 1e9: tolerance 2.0, so an excess of 1.5 is rounding
    moves = [move(1, 1, 0, None, "M", 1e9), move(2, 1, 0, None, "M", 1e9), move(4, 1, 0, "A", "POOL", 11.5)]
    assert last(run([swap(3, 1, 0, "A", "buy", 10, 1)], moves), "A")["oversold"] == 0


def test_the_tolerance_is_the_mints_alone() -> None:
    # one mint of 1e9: tolerance exactly 1.0, so an excess of 1.0000000005 is oversold
    a = last(run([swap(2, 1, 0, "A", "buy", 10, 1)], [move(1, 1, 0, None, "M", 1e9),
                                                       move(3, 1, 0, "A", "POOL", 11.0000000005)]), "A")
    assert a["oversold"] > 1


# A buys 1 for 2 (known 1, cost 2) and is sent 1 (unknown 1); sends 1 of 2: half from each pool, known 0.5, cost 1.
def test_a_removal_with_exactly_one_known_token_is_still_pro_rata() -> None:
    a = last(run([swap(1, 1, 0, "A", "buy", 1, 2)], [move(2, 1, 0, "POOL", "A", 1), move(3, 1, 0, "A", "POOL", 1)]),
             "A")
    assert (a["known_qty"], a["unknown_qty"], a["known_cost"]) == (0.5, 0.5, 1.0)


# A buys 0.5 for 1 (avg 2) and sells 0.25 for 1: the 0.25 cost 0.5, realized 0.5; known 0.25, cost 0.5.
def test_a_position_under_one_token_has_an_average_and_books_its_sells() -> None:
    frame = run([swap(1, 1, 0, "A", "buy", 0.5, 1), swap(2, 1, 0, "A", "sell", 0.25, 1)])
    assert of(frame, "A")["avg_cost"].to_list() == [2.0, 2.0]
    a = last(frame, "A")
    assert (a["realized_pnl"], a["known_cost"]) == (0.5, 0.5)


def test_proceeds_of_unknown_basis_add_up() -> None:
    # sent 10, sells 5 for 1 then 5 for 2: no known part, so all 3 is unknown-basis proceeds
    a = last(run([swap(2, 1, 0, "A", "sell", 5, 1), swap(3, 1, 0, "A", "sell", 5, 2)],
                 [move(1, 1, 0, "POOL", "A", 10)]), "A")
    assert (a["proceeds_unknown_basis"], a["realized_pnl"]) == (3, 0)


# A buys 10 for 1 and is sent 1; sends 5.5 of 11: 5 known, 0.5 unknown leave; unknown 0.5 stays (not floored).
def test_an_unknown_pool_under_one_token_is_kept() -> None:
    a = last(run([swap(1, 1, 0, "A", "buy", 10, 1)], [move(2, 1, 0, "POOL", "A", 1), move(3, 1, 0, "A", "POOL", 5.5)]),
             "A")
    assert a["unknown_qty"] == pytest.approx(0.5) and a["known_qty"] == pytest.approx(5)


# A buys 0.1 for 0.3 and is sent 0.1; sells all 0.2 for 1: the known part is exactly the known pool (R-052 A,
# defect 1), so the proceeds split and the PnL are the exact products below, not 0.2 x 0.1 / 0.2's rounding.
def test_selling_everything_takes_exactly_the_known_pool() -> None:
    a = last(run([swap(1, 1, 0, "A", "buy", 0.1, 0.3), swap(3, 1, 0, "A", "sell", 0.2, 1.0)],
                 [move(2, 1, 0, "POOL", "A", 0.1)]), "A")
    known = 1.0 * (0.1 / 0.2)
    assert a["realized_pnl"] == known - (0.3 / 0.1) * 0.1
    assert a["proceeds_unknown_basis"] == 1.0 - known


def test_selling_everything_leaves_exactly_nothing() -> None:
    # 0.3 known and 0.6 unknown: subtracting the parts would leave 1.1e-16 unknown; all of it is gone
    a = last(run([swap(1, 1, 0, "A", "buy", 0.3, 1), swap(3, 1, 0, "A", "sell", 0.3 + 0.6, 2)],
                 [move(2, 1, 0, "POOL", "A", 0.6)]), "A")
    assert (a["known_qty"], a["unknown_qty"], a["known_cost"]) == (0, 0, 0)


def test_a_known_pool_that_reaches_zero_takes_its_cost_with_it() -> None:
    # a removal one float below the whole balance: the known part rounds to the whole known pool, whose cost is
    # reset, not left as a 1.8e-15 residue (found by a search of the doubles)
    k, u, c = 24.07629192987422, 4.882096233116014e-08, 15.275779787492437
    a = last(run([swap(1, 1, 0, "A", "buy", k, c)], [move(2, 1, 0, "POOL", "A", u),
                                                      move(3, 1, 0, "A", "POOL", math.nextafter(k + u, 0))]), "A")
    assert (a["known_qty"], a["known_cost"], a["avg_cost"]) == (0, 0, None)


def test_transfers_at_one_place_are_taken_in_their_given_order() -> None:
    # a mint to A and A's transfer to B in one place: A is minted 10 then sends 4
    frame = run([], [move(1, 1, 0, None, "A", 10), move(1, 1, 0, "A", "B", 4)])
    assert (last(frame, "A")["unknown_qty"], last(frame, "B")["unknown_qty"]) == (6, 4)


def test_a_self_transfer_does_not_stop_the_later_events() -> None:
    frame = run([], [move(1, 1, 0, "A", "A", 5), move(2, 1, 0, "POOL", "A", 3)])
    assert of(frame, "A")["unknown_qty"].to_list() == [3]


def test_thirteen_rows_are_rows_not_columns() -> None:
    # as many output rows as columns: the frame is still built row by row
    frame = run([swap(i, 1, 0, f"H{i:02d}", "buy", 1, 1) for i in range(13)])
    assert frame.height == 13 == len(COLUMNS) and frame["holder_id"].to_list() == [f"H{i:02d}" for i in range(13)]


def test_the_unknown_share_is_defined_under_one_token() -> None:
    frame = run([swap(1, 1, 0, "A", "buy", 0.25, 1)], [move(2, 1, 0, "POOL", "A", 0.25)])
    assert unknown_basis_share(position_at(frame, 2)) == 0.5
