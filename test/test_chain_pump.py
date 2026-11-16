"""TODO 10.2: Helius transactions of one pump.fun launch to the token harness's frames (TKH-03).

Every transaction here is made by hand, with made-up addresses (32 repeated bytes in base58): a real transaction never
enters the repository (CLAUDE.md, "Market data never enters this repository"). The program ids and the mint
authority are the public constants of the programs, not data."""
import base64
import struct
from collections import Counter, defaultdict

import polars as pl
import pytest

from neonrain.chain import pump, tx
from neonrain.tokenharness.market import (
    LAUNCHES,
    QUOTE_USD,
    SWAPS,
    TRANSFERS,
    VENUES,
    LABELS,
    TokenMarket,
    check_token_market,
)


def addr(n: int) -> str:
    """A made-up address."""
    return tx.b58encode(bytes([n]) * 32)


MINT, CURVE, CURVE_ATA, DEV, DEV_ATA = addr(1), addr(2), addr(3), addr(4), addr(5)
ALICE, ALICE_ATA, BOB, BOB_ATA = addr(6), addr(7), addr(8), addr(9)
POOL, POOL_TOKEN, POOL_WSOL, AUTH, AUTH_ATA, CONFIG, FEE = addr(10), addr(11), addr(12), addr(13), addr(14), addr(15), addr(16)
STRANGER, STRANGER_ATA, OTHER_ATA = addr(17), addr(18), addr(19)
RENT = 1_366_520
SUPPLY = 1_000_000_000_000_000  # one billion tokens, 6 decimals


def spl(kind: str, info: dict) -> dict:
    """A parsed spl-token instruction."""
    return {"program": "spl-token", "programId": "Tokenz", "parsed": {"type": kind, "info": info}}


def checked(src: str, dst: str, raw: int, mint: str = MINT, dec: int = 6) -> dict:
    return spl("transferChecked", {"source": src, "destination": dst, "mint": mint, "authority": "x",
                                 "tokenAmount": {"amount": str(raw), "decimals": dec}})


def plain(src: str, dst: str, raw: int) -> dict:
    return spl("transfer", {"source": src, "destination": dst, "amount": str(raw), "authority": "x"})


def mint_to(account: str, raw: int) -> dict:
    return spl("mintTo", {"account": account, "mint": MINT, "amount": str(raw), "mintAuthority": pump.MINT_AUTHORITY})


def burn(account: str, raw: int) -> dict:
    return spl("burn", {"account": account, "mint": MINT, "amount": str(raw), "authority": "x"})


def bal(account: str, owner: str, raw: int, mint: str = MINT, dec: int = 6) -> tuple:
    return account, owner, mint, raw, dec


def trade_log(sol: int, tokens: int, buy: bool, reserve_after: int, mint: str = MINT) -> str:
    """pump's TradeEvent as a log line: discriminator, mint, amounts, side, user, time, four reserves."""
    raw = tx.TRADE_EVENT + tx.b58decode(mint) + struct.pack("<QQB", sol, tokens, buy) + bytes(32)
    raw += struct.pack("<q4Q", 0, 0, 0, reserve_after, 0)
    return "Program data: " + base64.b64encode(raw).decode()


def amm_log(buy: bool, tokens: int, quote: int, reserve_before: int, pool: str = POOL) -> str:
    """PumpSwap's BuyEvent or SellEvent: fourteen u64s (the tokens second, the pool's quote reserve seventh, the
    quote amount that moved in the pool's account thirteenth), then the pool and the user."""
    numbers = [0] * 14
    numbers[1], numbers[6], numbers[12] = tokens, reserve_before, quote
    disc = tx.BUY_EVENT if buy else tx.SELL_EVENT
    return "Program data: " + base64.b64encode(disc + struct.pack("<14Q", *numbers) + tx.b58decode(pool) + bytes(32)).decode()


def row(slot: int, ti: int, time: int | None, ixs: list, logs: list | None = None, pre: list | None = None,
        post: list | None = None, lam: dict | None = None, err: object = None) -> dict:
    """A Helius row: `ixs` the instructions in execution order (all top-level here: an inner instruction reads the
    same), `pre` and `post` the token balances as `bal`, `lam` the lamports before and after by address."""
    pre, post, lam = pre or [], post or [], lam or {}
    keys = list(dict.fromkeys([FEE] + [b[0] for b in pre + post] + list(lam)))

    def balances(items: list) -> list[dict]:
        return [{"accountIndex": keys.index(a), "mint": m, "owner": o,
                 "uiTokenAmount": {"amount": str(raw), "decimals": d}} for a, o, m, raw, d in items]

    return {"slot": slot, "transactionIndex": ti, "blockTime": time,
            "transaction": {"message": {"accountKeys": [{"pubkey": k} for k in keys], "instructions": ixs}},
            "meta": {"err": err, "logMessages": logs or [], "innerInstructions": [],
                     "preTokenBalances": balances(pre), "postTokenBalances": balances(post),
                     "preBalances": [lam.get(k, (5, 5))[0] for k in keys],
                     "postBalances": [lam.get(k, (5, 5))[1] for k in keys]}}


def create_row() -> dict:
    """The create (slot 100, second 1000): the mint to the curve, then the creator's first buy of 8M tokens."""
    create = {"programId": pump.PUMP, "accounts": [MINT, pump.MINT_AUTHORITY, CURVE, CURVE_ATA]}
    return row(100, 5, 1000, [create, mint_to(CURVE_ATA, SUPPLY), checked(CURVE_ATA, DEV_ATA, 8_000_000_000_000)],
               ["Program log: Instruction: CreateV2", trade_log(250_000_000, 8_000_000_000_000, True, 250_000_000)],
               post=[bal(CURVE_ATA, CURVE, SUPPLY - 8_000_000_000_000), bal(DEV_ATA, DEV, 8_000_000_000_000)],
               lam={CURVE: (0, RENT + 250_000_000)})


def buy_row() -> dict:
    """Alice buys 1M tokens for 0.1 SOL."""
    return row(101, 9, 1001, [checked(CURVE_ATA, ALICE_ATA, 1_000_000_000_000)],
               [trade_log(100_000_000, 1_000_000_000_000, True, 350_000_000)],
               pre=[bal(CURVE_ATA, CURVE, 1)], post=[bal(CURVE_ATA, CURVE, 1), bal(ALICE_ATA, ALICE, 1_000_000_000_000)],
               lam={CURVE: (RENT + 250_000_000, RENT + 350_000_000)})


def sell_row() -> dict:
    """Alice sells 0.5M tokens for 0.04 SOL."""
    return row(102, 3, 1002, [checked(ALICE_ATA, CURVE_ATA, 500_000_000_000)],
               [trade_log(40_000_000, 500_000_000_000, False, 310_000_000)],
               pre=[bal(ALICE_ATA, ALICE, 1_000_000_000_000), bal(CURVE_ATA, CURVE, 1)],
               post=[bal(ALICE_ATA, ALICE, 500_000_000_000), bal(CURVE_ATA, CURVE, 1)],
               lam={CURVE: (RENT + 350_000_000, RENT + 310_000_000)})


def share_row() -> dict:
    """Alice sends Bob 100k tokens, a plain `transfer` whose accounts only the balances resolve."""
    return row(103, 7, 1003, [plain(ALICE_ATA, BOB_ATA, 100_000_000_000)],
               pre=[bal(ALICE_ATA, ALICE, 500_000_000_000), bal(BOB_ATA, BOB, 0)],
               post=[bal(ALICE_ATA, ALICE, 400_000_000_000), bal(BOB_ATA, BOB, 100_000_000_000)])


def burn_row() -> dict:
    """Bob burns 50k tokens."""
    return row(104, 2, 1004, [burn(BOB_ATA, 50_000_000_000)],
               pre=[bal(BOB_ATA, BOB, 100_000_000_000)], post=[bal(BOB_ATA, BOB, 50_000_000_000)])


def two_buys_row(extra: int = 0) -> dict:
    """Alice buys 100k tokens for 0.01 SOL and Bob 200k for 0.03 SOL, both on the curve, in one transaction."""
    return row(105, 11, 1005, [checked(CURVE_ATA, ALICE_ATA, 100_000_000_000), checked(CURVE_ATA, BOB_ATA, 200_000_000_000)],
               [trade_log(10_000_000, 100_000_000_000, True, 320_000_000),
                trade_log(30_000_000, 200_000_000_000, True, 350_000_000)],
               pre=[bal(CURVE_ATA, CURVE, 1)], post=[bal(CURVE_ATA, CURVE, 1), bal(ALICE_ATA, ALICE, 1), bal(BOB_ATA, BOB, 1)],
               lam={CURVE: (RENT + 310_000_000, RENT + 350_000_000 + extra)})


def migration_row() -> dict:
    """The migration (second 1100): the curve's tokens to the migration authority, who deposits them in the pool."""
    create_pool = {"programId": pump.PUMPSWAP, "accounts": [POOL, CONFIG, AUTH, MINT, pump.WSOL],
                   "data": tx.b58encode(pump.CREATE_POOL + bytes(16))}
    return row(106, 1, 1100, [create_pool, checked(CURVE_ATA, AUTH_ATA, 700_000_000_000_000),
                              checked(AUTH_ATA, POOL_TOKEN, 700_000_000_000_000)],
               ["Program log: Instruction: MigrateV2"],
               post=[bal(CURVE_ATA, CURVE, 1), bal(AUTH_ATA, AUTH, 0), bal(POOL_TOKEN, POOL, 700_000_000_000_000),
                     bal(POOL_WSOL, POOL, 1_000_000_000, pump.WSOL, 9)])


def pool_buy_row(wsol_after: int = 1_020_000_000) -> dict:
    """Alice buys 300k tokens from the pool; 0.02 SOL reach the pool's WSOL account (1 SOL in it before)."""
    return row(107, 4, 1101, [checked(POOL_TOKEN, ALICE_ATA, 300_000_000_000)],
               [amm_log(True, 300_000_000_000, 20_000_000, 1_000_000_000)],
               pre=[bal(POOL_TOKEN, POOL, 1), bal(POOL_WSOL, POOL, 1_000_000_000, pump.WSOL, 9)],
               post=[bal(POOL_TOKEN, POOL, 1), bal(ALICE_ATA, ALICE, 1), bal(POOL_WSOL, POOL, wsol_after, pump.WSOL, 9)])


def story(names: str = "") -> list[dict]:
    """The create and the named rows (space-separated)."""
    return [create_row()] + [globals()[n + "_row"]() for n in names.split()]


def balances(extract: pump.Extract) -> dict[str, float]:
    """Balances rebuilt from the transfers."""
    out: dict[str, float] = defaultdict(float)
    for t in extract.transfers:
        if t["from_id"] is not None:
            out[t["from_id"]] -= t["amount"]
        if t["to_id"] is not None:
            out[t["to_id"]] += t["amount"]
    return out


def test_base58_round_trips() -> None:
    for data in (bytes(32), bytes([7]) * 32, b"\x00\x00\x01\xff", b"abc"):
        assert tx.b58decode(tx.b58encode(data)) == data


def test_a_create_with_its_first_buy() -> None:
    got = pump.extract_launch([create_row()])
    assert got.launches == [{"chain": "solana", "launch_id": MINT, "created": 1000}]
    assert got.venues == [{"chain": "solana", "launch_id": MINT, "venue_id": CURVE, "kind": "curve", "order": 0,
                           "start": 1000, "quote_asset": "SOL"}]
    assert got.labels == [{"chain": "solana", "address": CURVE, "class": "pool"}]
    base = {"chain": "solana", "launch_id": MINT, "time": 1000, "height": 100}
    assert got.transfers == [
        {**base, "index": 5001, "from_id": None, "to_id": CURVE, "amount": 1e9},
        {**base, "index": 5002, "from_id": CURVE, "to_id": DEV, "amount": 8e6}]
    assert got.swaps == [{**base, "index": 5002, "holder_id": DEV, "side": "buy", "token_amount": 8e6,
                          "quote_amount": 0.25, "venue_id": CURVE}]
    assert got.skipped == {}


def test_a_plain_buy_and_a_sell() -> None:
    got = pump.extract_launch(story("buy sell"))
    buy, sell = got.swaps[1], got.swaps[2]
    assert (buy["holder_id"], buy["side"], buy["token_amount"], buy["quote_amount"], buy["index"]) == \
        (ALICE, "buy", 1e6, 0.1, 9000)
    assert (sell["holder_id"], sell["side"], sell["token_amount"], sell["quote_amount"], sell["index"]) == \
        (ALICE, "sell", 5e5, 0.04, 3000)
    assert got.skipped == {}
    assert balances(got)[ALICE] == pytest.approx(5e5)


def test_a_transfer_between_holders_is_a_transfer_only() -> None:
    got = pump.extract_launch(story("buy sell share"))
    assert len(got.swaps) == 3
    last = got.transfers[-1]
    assert (last["from_id"], last["to_id"], last["amount"], last["index"]) == (ALICE, BOB, 1e5, 7000)
    assert got.skipped == {}


def test_a_burn_has_no_destination() -> None:
    got = pump.extract_launch(story("buy sell share burn"))
    last = got.transfers[-1]
    assert (last["from_id"], last["to_id"], last["amount"]) == (BOB, None, 5e4)
    assert len(got.swaps) == 3 and got.skipped == {}
    assert balances(got)[BOB] == pytest.approx(5e4)


def test_two_buys_on_the_curve_in_one_transaction_are_split_by_the_events() -> None:
    got = pump.extract_launch(story("buy sell two_buys"))
    pair = [s for s in got.swaps if s["time"] == 1005]
    assert [(s["holder_id"], s["token_amount"], s["quote_amount"], s["index"]) for s in pair] == \
        [(ALICE, 1e5, 0.01, 11000), (BOB, 2e5, 0.03, 11001)]
    assert got.skipped == {}


def test_a_lamport_delta_that_disagrees_with_the_events_refuses_the_swaps_and_counts_it() -> None:
    got = pump.extract_launch(story("buy sell") + [two_buys_row(extra=-1)])
    assert [s for s in got.swaps if s["time"] == 1005] == []
    assert len([t for t in got.transfers if t["time"] == 1005]) == 2  # the balances stay complete
    assert got.skipped == {"curve_lamport_mismatch": 1}


def test_extra_lamports_on_the_curve_are_noted_and_the_swaps_kept() -> None:
    got = pump.extract_launch(story("buy sell") + [two_buys_row(extra=50_800)])
    assert len([s for s in got.swaps if s["time"] == 1005]) == 2
    assert got.skipped == {"curve_extra_lamports": 1}


def test_a_broken_reserve_chain_refuses_the_swaps() -> None:
    bad = two_buys_row()
    bad["meta"]["logMessages"][1] = trade_log(30_000_000, 200_000_000_000, True, 999)
    got = pump.extract_launch([create_row(), bad])
    assert [s for s in got.swaps if s["time"] == 1005] == []
    assert got.skipped == {"curve_chain_mismatch": 1}


def test_a_migration_then_a_pool_swap() -> None:
    got = pump.extract_launch(story("buy migration pool_buy"))
    assert got.venues[1] == {"chain": "solana", "launch_id": MINT, "venue_id": POOL, "kind": "pool", "order": 1,
                             "start": 1100, "quote_asset": "SOL"}
    assert {"chain": "solana", "address": POOL, "class": "pool"} in got.labels
    swap = got.swaps[-1]
    assert (swap["venue_id"], swap["holder_id"], swap["side"], swap["token_amount"], swap["quote_amount"]) == \
        (POOL, ALICE, "buy", 3e5, 0.02)
    # the migration's own moves are transfers, not swaps, and are not counted
    assert [s["venue_id"] for s in got.swaps].count(CURVE) == 2 and got.skipped == {}
    moved = [t for t in got.transfers if t["time"] == 1100]
    assert [(t["from_id"], t["to_id"]) for t in moved] == [(CURVE, AUTH), (AUTH, POOL)]


def test_a_pool_whose_balance_disagrees_with_its_event_refuses_the_swap() -> None:
    got = pump.extract_launch(story("migration") + [pool_buy_row(wsol_after=1_020_000_001)])
    assert [s for s in got.swaps if s["venue_id"] == POOL] == []
    assert got.skipped == {"pool_balance_mismatch": 1}
    assert any(t["time"] == 1101 for t in got.transfers)


def test_a_migration_in_the_create_second_has_no_venue_and_its_pool_trades_are_counted() -> None:
    quick = migration_row()
    quick["blockTime"] = 1000
    got = pump.extract_launch([create_row(), quick, pool_buy_row()])
    assert len(got.venues) == 1
    assert got.skipped == {"migration_not_after_create": 1, "pool_event_no_venue": 1}


def test_an_unknown_transaction_is_counted_not_dropped_silently() -> None:
    failed = row(110, 1, 1010, [checked(CURVE_ATA, ALICE_ATA, 1)], err={"InstructionError": [0, "Custom"]})
    unplaced = row(111, 1, 1011, [plain(STRANGER_ATA, OTHER_ATA, 1_000_000)])
    stray = row(112, 1, 1012, [checked(STRANGER_ATA, CURVE_ATA, 1_000_000)],
                post=[bal(STRANGER_ATA, STRANGER, 0), bal(CURVE_ATA, CURVE, 1)])
    notime = row(113, 1, None, [checked(CURVE_ATA, ALICE_ATA, 1)])
    got = pump.extract_launch([create_row(), failed, unplaced, stray, notime])
    assert got.skipped == {"failed_tx": 1, "unresolved_token_account": 1, "venue_transfer_without_trade": 1,
                           "no_block_time": 1}
    assert len(got.swaps) == 1  # the creator's buy
    assert (STRANGER, CURVE, 1.0) in [(t["from_id"], t["to_id"], t["amount"]) for t in got.transfers]


def test_what_is_not_a_create_is_not_found() -> None:
    ata_only = row(1, 1, 1, [{"programId": "ATA", "accounts": [MINT, pump.MINT_AUTHORITY, CURVE]}],
                   ["Program log: CreateIdempotent"])
    assert pump.find_create(ata_only) is None
    assert pump.find_create(create_row()) == pump.Create(MINT, CURVE)
    other_program = create_row()
    other_program["transaction"]["message"]["instructions"][0]["programId"] = addr(99)
    assert pump.find_create(other_program) is None
    with pytest.raises(ValueError):
        pump.extract_launch([buy_row()])


def test_a_decoded_event_for_another_mint_is_left_alone() -> None:
    other = buy_row()
    other["meta"]["logMessages"] = [trade_log(100_000_000, 1_000_000_000_000, True, 350_000_000, mint=addr(50))]
    got = pump.extract_launch([create_row(), other])
    assert len(got.swaps) == 1 and got.skipped == {"venue_transfer_without_trade": 1}


def test_merge_joins_launches_and_labels_an_address_once() -> None:
    one = pump.extract_launch(story("buy"))
    two = pump.extract_launch(story("buy"))
    both = pump.merge([one, two])
    assert len(both.launches) == 2 and len(both.swaps) == 4 and len(both.labels) == 1
    assert both.skipped == {}


def frames(extract: pump.Extract, observed: int) -> TokenMarket:
    """The extract as the harness's frames: the launch alive, a dummy SOL price series."""
    launches = [{**r, "end": None, "end_kind": "alive", "observed_until": observed} for r in extract.launches]
    keyed = sorted(extract.swaps, key=lambda r: (r["height"], r["index"]))
    moved = sorted(extract.transfers, key=lambda r: (r["height"], r["index"]))
    return TokenMarket(
        pl.DataFrame(launches, schema=LAUNCHES), pl.DataFrame(extract.venues, schema=VENUES),
        pl.DataFrame(keyed, schema=SWAPS), pl.DataFrame(moved, schema=TRANSFERS),
        pl.DataFrame(extract.labels, schema=LABELS),
        pl.DataFrame([{"quote_asset": "SOL", "time": 900, "usd": 100.0}], schema=QUOTE_USD), observed)


def test_the_frames_pass_the_token_harness_layout_check() -> None:
    check_token_market(frames(pump.extract_launch(story("buy sell share burn two_buys")), 2000))
    check_token_market(frames(pump.extract_launch(story("buy migration pool_buy")), 2000))


def test_two_mints_in_one_transaction_never_share_a_place() -> None:
    # TKH-01: the key (chain, height, index) is unique in the frame, across launches too; the place is the
    # instruction's among all the transaction's, so mint A's event (place 0) and mint B's (place 1) differ
    other = addr(90)
    a_src, a_dst, b_src, b_dst = addr(91), addr(92), addr(93), addr(94)
    both = row(120, 4, 1020, [checked(a_src, a_dst, 7_000_000), checked(b_src, b_dst, 9_000_000, mint=other)],
               pre=[bal(a_src, ALICE, 7_000_000), bal(a_dst, BOB, 0), bal(b_src, ALICE, 9_000_000, mint=other),
                    bal(b_dst, BOB, 0, mint=other)],
               post=[bal(a_src, ALICE, 0), bal(a_dst, BOB, 7_000_000), bal(b_src, ALICE, 0, mint=other),
                     bal(b_dst, BOB, 9_000_000, mint=other)])
    places_a = [op.pos for op in tx.token_ops(both, MINT, Counter())]
    places_b = [op.pos for op in tx.token_ops(both, other, Counter())]
    assert places_a == [0] and places_b == [1]


def test_a_launch_fed_a_page_at_a_time_is_the_same_as_whole() -> None:
    rows = story("buy sell share burn migration pool_buy")
    whole = pump.extract_launch(rows)
    ordered = sorted(rows, key=lambda r: (r["slot"], r["transactionIndex"]))
    for split in range(1, len(ordered)):
        stream = pump.LaunchStream()
        stream.feed(ordered[:split])
        stream.feed(ordered[split:])
        assert stream.result() == whole, split


def test_a_stream_refuses_a_row_out_of_place_order_and_a_launch_without_its_create() -> None:
    ordered = sorted(story("buy sell"), key=lambda r: (r["slot"], r["transactionIndex"]))
    stream = pump.LaunchStream()
    stream.feed(ordered[1:])
    with pytest.raises(ValueError, match="out of place order"):
        stream.feed(ordered[:1])
    with pytest.raises(ValueError, match="no pump.fun create"):
        pump.LaunchStream().result()


def test_a_second_mint_in_the_create_labels_its_receiver_contract() -> None:
    # R-057 (1): the create mints to the curve and to another address (NR-F-20's "vault"); that address is a contract
    vault, vault_ata = addr(20), addr(21)
    create = create_row()
    create["transaction"]["message"]["instructions"].insert(2, mint_to(vault_ata, SUPPLY))
    keys = create["transaction"]["message"]["accountKeys"]
    keys.append({"pubkey": vault_ata})
    create["meta"]["postTokenBalances"].append({"accountIndex": len(keys) - 1, "mint": MINT, "owner": vault,
                                                "uiTokenAmount": {"amount": str(SUPPLY), "decimals": 6}})
    create["meta"]["preBalances"].append(5)
    create["meta"]["postBalances"].append(5)
    got = pump.extract_launch([create])
    assert any(t["from_id"] is None and t["to_id"] == vault for t in got.transfers)
    assert got.labels == [{"chain": "solana", "address": CURVE, "class": "pool"},
                          {"chain": "solana", "address": vault, "class": "contract"}]
    check_token_market(frames(got, 2000))
