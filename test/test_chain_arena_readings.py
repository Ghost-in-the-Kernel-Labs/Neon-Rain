"""R-058's third amendment, item 2: the decoder's readings (lower, middle, upper). Hand-built rows, made-up addresses
only (the builders of test_chain_arena_history)."""
from collections import Counter

import pytest
from test_chain_arena_history import OTHER, ROUTER, TOKEN, WALLET, ZERO, leg, line, row

from neonrain.chain import arena_history as ah
from neonrain.chain.arena import POOL_MANAGER

ROWS = [row([leg(ZERO, WALLET, 1), leg(WALLET, ZERO, 2)]),
        row([leg(ZERO, WALLET, 3), leg(WALLET, ZERO, 4), leg(POOL_MANAGER, WALLET, 5), leg(WALLET, POOL_MANAGER, 6),
             leg(OTHER, WALLET, 7), leg(WALLET, OTHER, 8), leg(OTHER, WALLET, 9, 0), leg(WALLET, OTHER, 10, 0),
             leg(ZERO, OTHER, 11), leg(ZERO, WALLET, 12, 0)], to=ROUTER),
        row([leg(ZERO, WALLET, 13), leg(WALLET, OTHER, 14)], status="0")]
GROUPS = Counter({"buy": 1, "sell": 1, "unmarked_mint": 1, "unmarked_burn": 1, "pool_manager_leg": 2, "transfer": 2,
                  "zero_amount": 3, "foreign_leg": 1, "failed_transaction": 1})


def sides(reading: str) -> tuple[list[tuple[int, str, str]], Counter]:
    counts: Counter = Counter()
    got = ah.decode(line(ROWS), counts=counts, reading=reading)
    return [(t["index"], t["side"], t["venue_kind"]) for t in got], counts


def test_the_lower_reading_is_the_marked_mints_and_burns() -> None:
    got, counts = sides("lower")
    assert got == [(1, "buy", "curve"), (2, "sell", "curve")]
    assert counts == GROUPS + Counter({"trade_buy": 1, "trade_sell": 1})


def test_the_middle_reading_adds_the_unmarked_mints_and_burns_and_the_pool_manager_legs() -> None:
    got, counts = sides("middle")
    assert got == [(1, "buy", "curve"), (2, "sell", "curve"), (3, "buy", "unmarked"), (4, "sell", "unmarked"),
                   (5, "buy", "pool"), (6, "sell", "pool")]
    assert counts == GROUPS + Counter({"trade_buy": 3, "trade_sell": 3})


def test_the_upper_reading_is_every_non_zero_leg_to_the_wallet_and_every_leg_from_it() -> None:
    got, counts = sides("upper")
    assert got == [(1, "buy", "curve"), (2, "sell", "curve"), (3, "buy", "unmarked"), (4, "sell", "unmarked"),
                   (5, "buy", "pool"), (6, "sell", "pool"), (7, "buy", "unmarked"), (8, "sell", "unmarked"),
                   (10, "sell", "unmarked")]
    assert counts == GROUPS + Counter({"trade_buy": 4, "trade_sell": 5})


def test_the_upper_reading_reads_a_repeated_place_once() -> None:
    twice = row([leg(OTHER, WALLET, 1), leg(OTHER, WALLET, 1), leg(OTHER, WALLET, 1, token=OTHER)], to=ROUTER)
    got = ah.decode(line([twice]), reading="upper")
    assert [(t["launch_id"], t["index"], t["token_amount"]) for t in got] == [(TOKEN.lower(), 1, 5.0), (OTHER, 1, 5.0)]


def test_side_of_each_kind_under_each_reading() -> None:
    w = WALLET.lower()
    assert [ah.side("foreign_leg", w, w, 1, r) for r in ah.READINGS] == [None, None, None]
    assert [ah.side("transfer", w, w, 1, r) for r in ah.READINGS] == [None, None, "buy"]
    assert [ah.side("transfer", OTHER, w, 1, r) for r in ah.READINGS] == [None, None, "sell"]
    assert [ah.side("unmarked_burn", None, w, 1, r) for r in ah.READINGS] == [None, "sell", "sell"]
    assert [ah.side("buy", w, w, 0, r) for r in ah.READINGS] == [None, None, None]
    assert [ah.side("sell", None, w, 0, r) for r in ah.READINGS] == [None, None, "sell"]
    assert [ah.side("sell", None, w, 3, r) for r in ah.READINGS] == ["sell", "sell", "sell"]


def test_another_reading_is_refused_by_name() -> None:
    with pytest.raises(ValueError, match=r"^reading 'widest' is not one of \('lower', 'middle', 'upper'\)$"):
        ah.decode(line([]), reading="widest")


def test_decode_all_passes_the_reading_on_and_defaults_to_lower() -> None:
    assert len(ah.decode_all([line(ROWS)], reading="upper")[0]) == 9
    assert len(ah.decode_all([line(ROWS)])[0]) == 2
    assert len(ah.decode(line(ROWS))) == 2
