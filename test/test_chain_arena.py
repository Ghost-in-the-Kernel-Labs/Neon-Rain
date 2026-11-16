"""R-056 (2): one launch of Avalanche's launchpad `0x8315f1eb…` to the token harness's frames (TKH-03), offline.

Every receipt, log and Data API row here is made by hand in the routes' shapes (NR-F-18), with made-up addresses (a
repeated byte), transaction hashes and amounts: a real response never enters the repository (CLAUDE.md). The
launchpad's, the PoolManager's and the event topics are public constants, not data."""
import polars as pl
import pytest

from neonrain.chain import arena, evm
from neonrain.tokenharness.market import (
    LABELS,
    LAUNCHES,
    QUOTE_USD,
    SWAPS,
    TRANSFERS,
    VENUES,
    TokenMarket,
    check_token_market,
)


def address(n: int) -> str:
    return "0x" + format(n, "02x") * 20


TOKEN, CREATOR, ALICE, BOB, ROUTER, CUT = (address(n) for n in (0x11, 0xC0, 0xA1, 0xB0, 0x26, 0x3C))
POOL_ID = "0x" + "77" * 32
ID = 113_000
T0 = 1_800_000_000
UNIT = 10 ** 18


def topic(a: str) -> str:
    return "0x" + "0" * 24 + a[2:]


def enc(values: list[int]) -> str:
    return "0x" + "".join(format(v % (1 << 256), "064x") for v in values)


class Story:
    """A launch built transaction by transaction: receipts (RPC), the token's transfer rows (Data API), the pool's
    logs, and the seconds of blocks that have no transfer row."""

    def __init__(self) -> None:
        self.receipts: dict[str, dict] = {}
        self.rows: list[dict] = []
        self.pool_logs: list[dict] = []
        self.times: dict[int, int] = {}
        self.supply = 0

    def log(self, tx: str, block: int, index: int, at: str, topics: list[str], data: str, receipt: bool = True) -> dict:
        row = {"blockNumber": hex(block), "logIndex": hex(index), "transactionHash": tx, "address": at,
               "topics": topics, "data": data}
        if receipt:
            self.receipts.setdefault(tx, {"status": "0x1", "transactionHash": tx, "logs": []})["logs"].append(row)
        return row

    def move(self, tx: str, block: int, index: int, src: str | None, dst: str | None, raw: int, second: int) -> None:
        """A token Transfer: its log and its duplicate `0xb8b26cb1` in the receipt, its Data API row."""
        ends = [topic(src or evm.ZERO), topic(dst or evm.ZERO)]
        self.log(tx, block, index, TOKEN, [evm.TRANSFER, *ends], enc([raw]))
        self.log(tx, block, index + 1, TOKEN, [arena.DUPLICATE, *ends], enc([raw]))
        self.rows.append({"blockNumber": str(block), "blockTimestamp": second, "txHash": tx, "logIndex": index,
                          "value": str(raw), "from": {"address": src or evm.ZERO}, "to": {"address": dst or evm.ZERO},
                          "erc20Token": {"address": TOKEN.upper().replace("0X", "0x"), "decimals": 18}})

    def create(self, block: int = 100, second: int = T0) -> "Story":
        words = [ID, 232_210_432_401, 901, 0, 0, 27, 73, 0, int(CREATOR, 16), 0, int(TOKEN, 16), 10 ** 28]
        self.log("0xc1", block, 5, arena.LAUNCHPAD, [arena.CREATE], enc(words))
        self.times[block] = second
        return self

    def trade(self, tx: str, block: int, second: int, holder: str, tokens: int, gross: int, fee: int = 0,
              referral: int = 0, buy: bool = True, words: int = 9, supply: int | None = None) -> "Story":
        """A curve buy (a mint to the holder) or sell (a burn from it), its fee log and the launchpad's event."""
        self.move(tx, block, 0, None if buy else holder, holder if buy else None, tokens * UNIT, second)
        self.log(tx, block, 2, address(0x98), ["0x3d0ce9bf" + "00" * 28, topic(address(0x0A))], enc([fee // 3]))
        self.supply += tokens if buy else -tokens
        body = [int(holder, 16), ID, tokens, gross, self.supply if supply is None else supply,
                int(address(0xEE), 16) if referral else 0, referral, 0, fee][:words]
        self.log(tx, block, 3, arena.LAUNCHPAD, [arena.BUY if buy else arena.SELL], enc(body))
        return self

    def migrate(self, block: int = 200, second: int = T0 + 600) -> "Story":
        """The migration: its mints to the launchpad and the reserve, the pool's Initialize and liquidity, the event."""
        tx = "0xd0"
        self.move(tx, block, 10, None, arena.LAUNCHPAD, 2_450_000_000 * UNIT, second)
        self.move(tx, block, 12, None, arena.RESERVE, 250_000_000 * UNIT, second)
        self.move(tx, block, 14, arena.LAUNCHPAD, arena.POOL_MANAGER, 2_450_000_000 * UNIT, second)
        hook = int(address(0xE3), 16)
        init = [evm.V4_INITIALIZE, POOL_ID, topic(TOKEN), topic(arena.WAVAX)]
        self.pool_logs.append(self.log(tx, block, 16, arena.POOL_MANAGER, init, enc([3000, 200, hook, 2 ** 96, -100])))
        self.liquidity(tx, block, 17, 10 ** 22)
        self.log(tx, block, 18, arena.LAUNCHPAD, [arena.MIGRATE], enc([ID, 2_450_000_000 * UNIT, 503 * UNIT, 0]))
        return self

    def liquidity(self, tx: str, block: int, index: int, delta: int) -> "Story":
        topics = [evm.V4_MODIFY, POOL_ID, topic(arena.POSITION_MANAGER)]
        self.pool_logs.append(self.log(tx, block, index, arena.POOL_MANAGER, topics, enc([-200, 200, delta, 1]),
                                       receipt=False))
        return self

    def pool_swap(self, tx: str, block: int, second: int, tokens: int, avax: int, ends: list[tuple],
                  index: int = 5) -> "Story":
        """A V4 Swap (token is currency0: positive tokens is a buy) and the token's transfers (src, dst, raw)."""
        topics = [evm.V4_SWAP, POOL_ID, topic(ROUTER)]
        self.pool_logs.append(self.log(tx, block, index, arena.POOL_MANAGER, topics,
                                       enc([tokens, -avax if tokens > 0 else avax, 2 ** 96, 10 ** 22, -90, 3000]),
                                       receipt=False))
        for k, (src, dst, raw) in enumerate(ends):
            self.move(tx, block, index + 10 + 2 * k, src, dst, raw, second)
        return self

    def hook_cut(self, tx: str, block: int, index: int, cut0: int, cut1: int, pool_id: str = POOL_ID) -> "Story":
        """The hook's cut event in the swap's receipt: the pool id, the swap's sender, the cut in currency0 and 1."""
        self.log(tx, block, index, arena.HOOK, [arena.HOOK_CUT, pool_id, topic(ROUTER)], enc([cut0, cut1]))
        return self

    def extract(self, contracts: frozenset[str] = frozenset()) -> arena.Extract:
        return arena.extract_launch(TOKEN, list(self.receipts.values()), self.rows, self.pool_logs, self.times,
                                    contracts)


def market(extract: arena.Extract) -> TokenMarket:
    """The extract as the harness's frames: the launch alive, a dummy AVAX price."""
    end = T0 + 7 * 86_400
    launches = [{**r, "end": None, "end_kind": "alive", "observed_until": end} for r in extract.launches]
    moved = sorted(extract.transfers, key=lambda r: (r["height"], r["index"]))
    return TokenMarket(
        pl.DataFrame(launches, schema=LAUNCHES), pl.DataFrame(extract.venues, schema=VENUES),
        pl.DataFrame(extract.swaps, schema=SWAPS), pl.DataFrame(moved, schema=TRANSFERS),
        pl.DataFrame(extract.labels, schema=LABELS),
        pl.DataFrame([{"quote_asset": "AVAX", "time": T0, "usd": 7.3}], schema=QUOTE_USD), end)


def buy_and_sell() -> Story:
    # a buy of 1,000 tokens for 81 AVAX paid (fees 1 on top: 0.8 protocol, 0.2 referral), then a sell of 400 for 80
    # AVAX out of the curve before its fee of 1
    return Story().create().trade("0xa1", 101, T0 + 13, ALICE, 1000, 81 * UNIT, fee=8 * UNIT // 10,
                                  referral=2 * UNIT // 10) \
        .trade("0xa2", 102, T0 + 20, ALICE, 400, 80 * UNIT, fee=UNIT, buy=False)


def test_a_buy_and_a_sell_become_swaps_and_transfers() -> None:
    got = buy_and_sell().extract()
    assert [(s["side"], s["holder_id"], s["token_amount"], s["height"], s["index"]) for s in got.swaps] == \
        [("buy", ALICE, 1000.0, 101, 0), ("sell", ALICE, 400.0, 102, 0)]
    assert [(t["from_id"], t["to_id"], t["amount"]) for t in got.transfers] == [(None, ALICE, 1000.0), (ALICE, None, 400.0)]
    assert got.launches == [{"chain": "avalanche", "launch_id": TOKEN, "created": T0}]
    assert got.venues[0]["venue_id"] == f"{arena.LAUNCHPAD}:{ID}" and len(got.venues) == 1
    assert got.skipped == {}
    check_token_market(market(got))


def test_the_quote_is_the_avax_that_entered_or_left_the_curve() -> None:
    # pump.py's convention: the fees on top of a buy are excluded; a sell's amount is before its fee is taken
    got = buy_and_sell().extract()
    assert [s["quote_amount"] for s in got.swaps] == [pytest.approx(80.0), pytest.approx(80.0)]


def shift(story: Story, tx: str, by: int) -> None:
    """Move a transaction's logs and rows `by` places later in its block."""
    story.receipts[tx]["logs"] = [{**r, "logIndex": hex(int(r["logIndex"], 16) + by)} for r in story.receipts[tx]["logs"]]
    for row in story.rows:
        row["logIndex"] += by if row["txHash"] == tx else 0


def test_blocks_that_share_a_second_keep_the_key_order() -> None:
    # three trades in one second over two blocks: block 102's sits at logIndex 30, after block 103's first two by
    # index; the key (block, logIndex) puts it first, whatever the second or the rows' order
    story = Story().create().trade("0xa1", 103, T0 + 30, ALICE, 10, UNIT).trade("0xa2", 102, T0 + 30, BOB, 20, UNIT)
    story.trade("0xa3", 103, T0 + 30, BOB, 5, UNIT, buy=False)
    shift(story, "0xa2", 30)
    shift(story, "0xa3", 20)
    got = story.extract()
    assert [(s["height"], s["index"], s["holder_id"]) for s in got.swaps] == [(102, 30, BOB), (103, 0, ALICE), (103, 20, BOB)]
    assert [(t["height"], t["index"]) for t in got.transfers] == [(102, 30), (103, 0), (103, 20)]
    assert {s["time"] for s in got.swaps} == {T0 + 30}
    story.rows.reverse()
    assert story.extract().swaps == got.swaps


def test_a_mint_without_its_event_is_withheld_and_counted() -> None:
    story = Story().create().trade("0xa1", 101, T0 + 1, ALICE, 10, UNIT)
    story.move("0xa1", 101, 8, None, BOB, 5 * UNIT, T0 + 1)  # a second mint, no event for it
    story.move("0xff", 105, 0, None, BOB, 5 * UNIT, T0 + 5)  # a mint whose receipt was not fetched
    del story.receipts["0xff"]
    got = story.extract()
    assert [s["holder_id"] for s in got.swaps] == [ALICE]
    assert len(got.transfers) == 3
    assert got.skipped == {"mint_without_event": 1, "receipt_missing": 1}


def test_an_event_whose_amount_matches_no_mint_is_withheld() -> None:
    story = Story().create().trade("0xa1", 101, T0 + 1, ALICE, 10, UNIT)
    story.rows[0]["value"] = str(11 * UNIT)
    got = story.extract()
    assert got.swaps == [] and len(got.transfers) == 1
    assert got.skipped == {"trade_event_unmatched": 1, "mint_without_event": 1}


def test_a_balance_below_zero_is_counted() -> None:
    got = Story().create().trade("0xa1", 101, T0 + 1, ALICE, 10, UNIT) \
        .trade("0xa2", 102, T0 + 2, ALICE, 15, UNIT, buy=False).extract()
    assert got.skipped == {"negative_balance": 1, "supply_chain_break": 1}


def test_an_event_of_another_layout_is_counted_and_not_read() -> None:
    got = Story().create().trade("0xa1", 101, T0 + 1, ALICE, 10, UNIT, words=8).extract()
    assert got.swaps == []
    assert got.skipped == {"unknown_layout": 1, "mint_without_event": 1}


def test_a_supply_word_that_does_not_follow_is_a_note() -> None:
    got = Story().create().trade("0xa1", 101, T0 + 1, ALICE, 10, UNIT) \
        .trade("0xa2", 102, T0 + 2, BOB, 10, UNIT, supply=25).extract()
    assert len(got.swaps) == 2 and got.skipped == {"supply_chain_break": 1}


def test_no_create_among_the_receipts_is_refused() -> None:
    story = Story().trade("0xa1", 101, T0 + 1, ALICE, 10, UNIT)
    with pytest.raises(ValueError, match="no launchpad create"):
        story.extract()


def migrated() -> Story:
    story = Story().create().trade("0xa1", 101, T0 + 1, ALICE, 10_000, 100 * UNIT).migrate()
    return story.pool_swap("0xe1", 210, T0 + 700, 4000 * UNIT, 2 * UNIT, [(arena.POOL_MANAGER, ALICE, 4000 * UNIT)])


def test_a_migration_opens_the_pool_and_its_mints_are_not_trades() -> None:
    got = migrated().extract()
    assert [(v["venue_id"], v["kind"], v["start"]) for v in got.venues] == \
        [(f"{arena.LAUNCHPAD}:{ID}", "curve", T0), (POOL_ID, "pool", T0 + 600)]
    assert [(s["venue_id"], s["side"], s["holder_id"], s["quote_amount"], s["index"]) for s in got.swaps][1] == \
        (POOL_ID, "buy", ALICE, 2.0, 5)
    assert got.skipped == {}
    assert {(r["address"], r["class"]) for r in got.labels} >= {(arena.LAUNCHPAD, "pool"), (arena.POOL_MANAGER, "pool"),
                                                               (arena.RESERVE, "contract")}
    check_token_market(market(got))


def test_after_the_migration_a_negative_delta_is_a_pull_and_zero_a_fee_collection() -> None:
    story = migrated().liquidity("0xe2", 220, 1, -(10 ** 20)).liquidity("0xe3", 230, 1, 0)
    assert story.extract().skipped == {"liquidity_pull": 1, "fee_collection": 1}


def test_a_pool_swap_with_two_end_parties_is_withheld_until_one_is_named() -> None:
    story = migrated().pool_swap("0xe4", 240, T0 + 800, 1000 * UNIT, UNIT,
                                 [(arena.POOL_MANAGER, ALICE, 990 * UNIT), (arena.POOL_MANAGER, CUT, 10 * UNIT)])
    assert story.extract().skipped == {"pool_holder_ambiguous": 1}
    got = story.extract(contracts=frozenset({CUT}))
    assert got.skipped == {"pool_holder_net_differs": 1}
    assert got.swaps[-1]["token_amount"] == 1000.0 and (CUT, "contract") in {(r["address"], r["class"]) for r in got.labels}


def test_two_swaps_of_the_pool_in_one_transaction_are_withheld() -> None:
    story = migrated().pool_swap("0xe5", 250, T0 + 900, 10 * UNIT, UNIT, [(arena.POOL_MANAGER, BOB, 10 * UNIT)])
    story.pool_swap("0xe5", 250, T0 + 900, -5 * UNIT, UNIT, [(BOB, arena.POOL_MANAGER, 5 * UNIT)], index=40)
    assert story.extract().skipped == {"pool_multi_swap": 2}


def test_a_pool_sell_takes_its_holder_from_the_tokens_sent() -> None:
    story = migrated().pool_swap("0xe6", 260, T0 + 950, -1000 * UNIT, UNIT // 2, [(ALICE, arena.POOL_MANAGER, 1000 * UNIT)])
    last = story.extract().swaps[-1]
    assert (last["side"], last["holder_id"], last["token_amount"], last["quote_amount"]) == ("sell", ALICE, 1000.0, 0.5)


def test_a_buy_in_the_create_transaction_leaves_out_the_creation_fee() -> None:
    # the pilot (NR-F-19): a create with a first buy pays 0.25 AVAX to the launchpad's creation-fee address inside the
    # buy's word 3; it never reaches the curve (80 AVAX net, fees 1 on top, 0.25 the creation fee)
    story = Story().create().trade("0xc1", 100, T0, CREATOR, 1000, 81 * UNIT + arena.CREATION_FEE, fee=8 * UNIT // 10,
                                   referral=2 * UNIT // 10)
    got = story.extract()
    assert [(s["holder_id"], s["quote_amount"]) for s in got.swaps] == [(CREATOR, pytest.approx(80.0))]
    later = story.trade("0xa1", 101, T0 + 5, ALICE, 10, 81 * UNIT + arena.CREATION_FEE, fee=UNIT).extract()
    assert later.swaps[-1]["quote_amount"] == pytest.approx(80.25)  # outside the create's transaction: no creation fee


def hook_buy(cut: int, hook_pool: str = POOL_ID) -> Story:
    """A pool buy of 1,000 tokens whose hook takes 4.5 of them: 2 to the creator, 2.5 to the protocol, in log order
    after the hook's event and before the holder's 995.5."""
    story = migrated().pool_swap("0xe7", 270, T0 + 990, 1000 * UNIT, UNIT,
                                 [(arena.POOL_MANAGER, CREATOR, 2 * UNIT), (arena.POOL_MANAGER, arena.PROTOCOL_CUT, 25 * UNIT // 10),
                                  (arena.POOL_MANAGER, ALICE, 9955 * UNIT // 10)])
    return story.hook_cut("0xe7", 270, 7, cut, 0, hook_pool)


def test_a_pool_buy_settles_its_holder_after_the_hooks_cut() -> None:
    # the pilot: every pool buy of LIKE paid the hook's cut (0.45% of the tokens out) from the PoolManager to the
    # launch's creator and the protocol before the holder; the cut's transfers are not the holder's
    got = hook_buy(45 * UNIT // 10).extract()
    last = got.swaps[-1]
    assert (last["side"], last["holder_id"], last["token_amount"], last["quote_amount"]) == ("buy", ALICE, 1000.0, 1.0)
    assert got.skipped == {}
    assert (arena.PROTOCOL_CUT, "contract") in {(r["address"], r["class"]) for r in got.labels}
    assert sum(t["amount"] for t in got.transfers if t["to_id"] == CREATOR) == 2.0  # the creator's cut stays a transfer
    check_token_market(market(got))


def test_a_cut_its_transfers_do_not_add_up_to_is_counted_and_withheld() -> None:
    assert hook_buy(5 * UNIT).extract().skipped == {"pool_hook_cut_unmatched": 1, "pool_holder_ambiguous": 1}


def test_another_pools_hook_event_is_not_this_swaps_cut() -> None:
    assert hook_buy(45 * UNIT // 10, "0x" + "78" * 32).extract().skipped == {"pool_holder_ambiguous": 1}
