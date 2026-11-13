"""R-049 (c) and (e): the rugs extract (collapse, insider dump, the insider set) on launches made by hand.

One launch L1 on one curve at 1 USD a SOL, so a swap's price is its quote over its tokens and it qualifies from a
quote of 20.0. The held supply Q is 1,000 tokens by the first dump: the creator CRE holds 250, the holder O1 730 and
buys 20 more at the opening print (second 2000, price 1.0, the peak every case falls from). The pool POOL is labelled.
A trade is (time, holder, side, tokens, quote)."""
import polars as pl

from neonrain.chain import rugs
from neonrain.chain.ends import Q_MIN
from neonrain.tokenharness.market import TokenMarket, check_token_market
from tkh_frames import market, move, swap

OBS = 605_800
OPEN = (2000, "O1", "buy", 20.0, 20.0)  # price 1.0: Q becomes 250 + 730 + 20 = 1000 here
SEEDS = [move(1000, 0, None, "POOL", 10_000.0), move(1500, 100, "POOL", "CRE", 250.0),
         move(1500, 101, "POOL", "O1", 730.0)]


def build(trades: list[tuple], extra: list[tuple] | None = None, obs: int = OBS, check: bool = True) -> TokenMarket:
    """The one-launch market of these trades (each swap and its token transfer share a key) and any extra transfers."""
    swaps = [swap(t, i, who, side, tokens, quote, "C") for i, (t, who, side, tokens, quote) in enumerate(trades)]
    legs = [move(t, i, "POOL", who, tokens) if side == "buy" else move(t, i, who, "POOL", tokens)
            for i, (t, who, side, tokens, quote) in enumerate(trades)]
    made = market([("solana", "L1", 1000, None, "alive", obs)], [("solana", "L1", "C", "curve", 0, 1000, "SOL")], swaps,
                  SEEDS + legs + (extra or []), [("solana", "POOL", "pool")], [("SOL", 0, 1.0)])
    if check:
        check_token_market(made)
    return made


def found(trades: list[tuple], members: set[str] | None = None, extra: list[tuple] | None = None, obs: int = OBS,
          check: bool = True) -> list[tuple]:
    """The rugs rows (kind, rug_time, detected, insider) of the trades, the insider set being `members` (default CRE)."""
    made = build(trades, extra, obs, check)
    frame = rugs.rugs(made.launches, made.venues, made.swaps, made.transfers, made.labels, made.quote_usd,
                      {"L1": {"CRE"} if members is None else members})
    assert frame.columns == ["chain", "launch_id", "rug_time", "detected", "kind", "insider"]
    return frame.select("kind", "rug_time", "detected", "insider").rows()


def creator_sells(prices: list[float], first: int = 3000, step: int = 50, who: str = "CRE") -> list[tuple]:
    """The opening print, then `who` selling 50 tokens at each price, every `step` seconds from `first`."""
    sells = [(first + i * step, who, "sell", 50.0, 50.0 * price) for i, price in enumerate(prices)]
    return [OPEN, *sells]


# 3000: 50 at .9; 3050 at .8; 3100 at .7; 3150 at .6; 3200 at .4 (quote 20.0 exactly): the seller has sold 50, 100,
# 150, 200, 250 tokens of Q = 1000 (20% from 3150, but the price is .6 then, above half of 1.0); at 3200 it has sold
# 25% and the price is .4: down 60%. detected 3200; the peak is the print before the window, 2000.
FALL = [0.9, 0.8, 0.7, 0.6, 0.4]


def test_an_insider_dump_the_creator_sells_a_quarter_of_q_in_200_s_and_the_price_falls_60_percent() -> None:
    assert found(creator_sells(FALL)) == [("insider_dump", 2000, 3200, True)]


def test_the_same_sells_by_an_outsider_are_no_insider_dump_and_a_60_percent_fall_is_no_collapse() -> None:
    assert found(creator_sells(FALL, who="O1")) == []


def test_an_outsider_collapse_has_insider_false_and_the_creators_has_it_true_with_its_dump() -> None:
    # 3000: 250 tokens at .08 (quote 20.0): a print at 8% of the peak 1.0 (<= 10%): a collapse at 3000, peak 2000
    dump = [OPEN, (3000, "O1", "sell", 250.0, 20.0)]
    assert found(dump) == [("collapse", 2000, 3000, False)]
    # by the creator it is also 25% of Q in one second and a fall of 92%: both kinds, the insider set sold all of it
    by_creator = [OPEN, (3000, "CRE", "sell", 250.0, 20.0)]
    assert found(by_creator) == [("collapse", 2000, 3000, True), ("insider_dump", 2000, 3000, True)]


def test_the_closure_a_wallet_the_creator_sent_tokens_to_is_an_insider_and_its_dump_counts() -> None:
    # CRE sends its 250 to B by a plain transfer at 2500; B sells 250 as in FALL
    to_b = [move(2500, 50, "CRE", "B", 250.0)]
    trades = creator_sells(FALL, who="B")
    made = build(trades, to_b)
    members = rugs.insiders("L1", made.swaps, made.transfers, made.labels, "CRE", [])
    assert members == {"CRE", "B"}
    assert found(trades, members, to_b) == [("insider_dump", 2000, 3200, True)]
    assert found(trades, {"CRE"}, to_b) == []  # without the closure B is an outsider


def test_the_insider_set_closure_buyers_swap_legs_labels_and_mints() -> None:
    plain = [move(2000, 0, "CRE", "B", 5.0), move(2100, 1, "B", "C", 3.0),  # CRE -> B -> C: both members
             move(2200, 2, "B", "POOL", 1.0),  # to a labelled address: not a member, and nothing flows on from it
             move(2300, 3, None, "CRE", 9.0),  # a mint: no sender
             move(3000, 4, "CRE", "V", 1.0),  # shares its key with the swap below: a swap's own leg, not a transfer
             move(2400, 5, "X", "Y", 1.0),  # X is nobody's
             move(2500, 6, "BUY1", "D", 1.0),  # a create-transaction buyer sends on to D
             move(2600, 7, "POOL", "E", 1.0)]  # a labelled sender
    made = market([("solana", "L1", 1000, None, "alive", OBS)], [("solana", "L1", "C", "curve", 0, 1000, "SOL")],
                  [swap(3000, 4, "W", "sell", 10.0, 1.0, "C")], plain, [("solana", "POOL", "pool")], [("SOL", 0, 1.0)])
    members = rugs.insiders("L1", made.swaps, made.transfers, made.labels, "CRE", ["BUY1", "POOL"])
    assert members == {"CRE", "B", "C", "BUY1", "D"}


# 1. a collapse: exactly 0.10 of the peak is a collapse, a little above is not
def test_a_print_at_exactly_10_percent_of_the_peak_is_a_collapse_and_11_percent_is_not() -> None:
    assert found([OPEN, (3000, "O1", "sell", 200.0, 20.0)]) == [("collapse", 2000, 3000, False)]  # .1 <= .10 x 1.0
    assert found([OPEN, (3000, "O1", "sell", 200.0, 22.0)]) == []  # .11


def test_the_peak_is_looked_for_in_the_closed_hour_up_to_the_print() -> None:
    low = (5600, "O1", "sell", 200.0, 20.0)  # exactly 3600 s after the peak at 2000: inside [r - 3600, r]
    assert found([OPEN, low]) == [("collapse", 2000, 5600, False)]
    assert found([OPEN, (5601, "O1", "sell", 200.0, 20.0)]) == []  # one second later the peak is outside


# 2. recovery: half the peak, at or above, within (r, min(r + h, observed_until)]
def test_a_collapse_that_recovers_to_half_the_peak_is_not_a_rug_and_one_that_stops_just_under_is() -> None:
    drop = (3000, "O1", "sell", 250.0, 20.0)  # price .08: a collapse at 3000
    assert found([OPEN, drop, (4000, "O1", "buy", 40.0, 20.0)]) == []  # .5 is exactly half the peak: recovered
    assert found([OPEN, drop, (4000, "O1", "buy", 50.0, 24.5)]) == [("collapse", 2000, 3000, False)]  # .49


def test_the_recovery_span_is_closed_at_r_plus_h_and_a_print_after_it_is_not_seen() -> None:
    drop = (3000, "O1", "sell", 250.0, 20.0)
    assert found([OPEN, drop, (3000 + 86_400, "O1", "buy", 100.0, 60.0)]) == []  # at r + h exactly: recovered
    late = [OPEN, drop, (3000 + 86_401, "O1", "buy", 100.0, 60.0)]
    assert found(late) == [("collapse", 2000, 3000, False)]  # one second later: too late


def test_the_recovery_span_stops_at_observed_until_and_a_collapse_with_no_time_left_is_a_rug() -> None:
    drop = (3000, "O1", "sell", 250.0, 20.0)
    assert found([OPEN, drop], obs=5000) == [("collapse", 2000, 3000, False)]  # r + h is past the data
    assert found([OPEN, drop, (5000, "O1", "buy", 100.0, 60.0)], obs=5000) == []  # at observed_until: seen
    past = [OPEN, drop, (5001, "O1", "buy", 100.0, 60.0)]  # beyond observed_until: not data, not seen
    assert found(past, obs=5000, check=False) == [("collapse", 2000, 3000, False)]


# 3. the insider dump's boundaries; Q = 1000 at the start, the creator sells in one swap at 3000
def test_the_insider_set_selling_exactly_20_percent_of_q_is_a_dump_and_199_tokens_is_not() -> None:
    assert found([OPEN, (3000, "CRE", "sell", 200.0, 80.0)]) == [("insider_dump", 2000, 3000, True)]  # 200 >= .2 x 1000
    assert found([OPEN, (3000, "CRE", "sell", 199.0, 79.6)]) == []


def test_a_fall_to_exactly_half_the_start_price_is_a_dump_and_to_51_percent_is_not() -> None:
    assert found([OPEN, (3000, "CRE", "sell", 250.0, 125.0)]) == [("insider_dump", 2000, 3000, True)]  # .5 <= .5 x 1.0
    assert found([OPEN, (3000, "CRE", "sell", 250.0, 127.5)]) == []  # .51


def test_the_dump_window_is_300_s_closed() -> None:
    # 100 tokens at .9 at 3000 and 100 at .4 at 3300: 200 sold in [3000, 3300], 20% of Q = 1000, price -60%
    inside = [OPEN, (3000, "CRE", "sell", 100.0, 90.0), (3300, "CRE", "sell", 100.0, 40.0)]
    assert found(inside) == [("insider_dump", 2000, 3300, True)]
    # the second at 3301: from 3000 only 100 (10%); from 3301 Q is 900 and 100 is 11%: no dump
    outside = [OPEN, (3000, "CRE", "sell", 100.0, 90.0), (3301, "CRE", "sell", 100.0, 40.0)]
    assert found(outside) == []


# 4. insider: the insider set sold at least half the tokens sold between rug_time and detected
def test_insider_is_true_at_exactly_half_the_tokens_sold_between_the_peak_and_the_detection() -> None:
    # 3000: CRE sells 250 at .6 (no dump yet: .6 is above half); 3001: O1 sells 250 at .08: a collapse, detected 3001
    # tokens sold in [2000, 3001]: 250 + 250 = 500; the insider set sold 250: exactly half
    half = [OPEN, (3000, "CRE", "sell", 250.0, 150.0), (3001, "O1", "sell", 250.0, 20.0)]
    assert [row for row in found(half) if row[0] == "collapse"] == [("collapse", 2000, 3001, True)]
    # 249 of 499 is under half
    under = [OPEN, (3000, "CRE", "sell", 249.0, 149.4), (3001, "O1", "sell", 250.0, 20.0)]
    assert [row for row in found(under) if row[0] == "collapse"] == [("collapse", 2000, 3001, False)]


def test_no_launch_gives_an_empty_frame_of_the_right_columns() -> None:
    made = build([OPEN])
    frame = rugs.rugs(made.launches.clear(), made.venues, made.swaps, made.transfers, made.labels, made.quote_usd, {})
    assert frame.is_empty() and frame.schema == pl.Schema(rugs.SCHEMA)
    assert found([OPEN]) == [] and Q_MIN == 20.0  # a launch that does not fall has no row
