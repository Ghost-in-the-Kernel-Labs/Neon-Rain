"""R-058 (4), second amendment: Avalanche's history rows to the wallet's trades (`neonrain.chain.arena_history`).
Third amendment: burns marked by the launchpad's payment too.
Hand-built rows in the Data API's shape; made-up addresses only, never a real row."""
from collections import Counter

from neonrain.chain import arena_history as ah
from neonrain.chain.arena import LAUNCHPAD, POOL_MANAGER

ZERO = "0x" + "0" * 40
WALLET = "0xAbC0000000000000000000000000000000000001"  # checksummed case, as the Data API gives it
W = WALLET.lower()
TOKEN = "0xDeF0000000000000000000000000000000000002"
ROUTER = "0x00000000000000000000000000000000000000a0"
OTHER = "0x00000000000000000000000000000000000000b1"


def leg(src: str, dst: str, index: int, value: int = 5 * 10 ** 18, token: str = TOKEN, decimals: int = 18) -> dict:
    return {"from": {"address": src}, "to": {"address": dst}, "logIndex": index, "value": str(value),
            "erc20Token": {"ercType": "ERC-20", "address": token, "name": "n", "symbol": "s", "decimals": decimals}}


def row(legs: list[dict], to: str = LAUNCHPAD, block: int = 100, second: int = 1_000, status: str = "1",
        internal: list[str] | None = None) -> dict:
    out = {"nativeTransaction": {"blockNumber": str(block), "blockTimestamp": second, "txStatus": status,
                                 "from": {"address": WALLET}, "to": {"address": to}, "value": "0"},
           "erc20Transfers": legs}
    if internal is not None:
        out["internalTransactions"] = [{"from": {"address": WALLET}, "to": {"address": a}, "internalTxType": "CALL",
                                        "value": "0", "isReverted": False} for a in internal]
    return out


def line(rows: list[dict]) -> dict:
    return {"wallet": WALLET, "launch_id": "0xEEe0000000000000000000000000000000000003", "first_buy_time": 9_999,
            "height": 999, "index": 1, "holder_sampled": True, "history_from": 0, "capped": False, "rows": rows}


def trade(side: str, index: int, amount: float = 5.0, block: int = 100, second: int = 1_000) -> dict:
    return {"wallet": W, "entry_launch_id": "0xeee0000000000000000000000000000000000003", "launch_id": TOKEN.lower(),
            "time": second, "height": block, "index": index, "side": side, "token_amount": amount,
            "quote_amount": None, "venue_kind": "curve"}


def test_a_marked_mint_is_a_buy_and_a_marked_burn_a_sell_with_the_legs_place() -> None:
    counts: Counter = Counter()
    got = ah.decode(line([row([leg(ZERO, WALLET, 7)], block=100, second=1_000),
                          row([leg(WALLET, ZERO, 3, 2 * 10 ** 18)], block=120, second=1_050)]), counts=counts)
    assert got == [trade("buy", 7), trade("sell", 3, 2.0, 120, 1_050)]
    assert counts == Counter({"buy": 1, "sell": 1, "trade_buy": 1, "trade_sell": 1})


def test_the_mark_is_the_transaction_sent_to_the_launchpad_or_an_internal_call_to_it_in_any_case() -> None:
    assert ah.marks(row([], to=LAUNCHPAD.upper().replace("0X", "0x")), W) == (True, True)
    assert ah.marks(row([], to=ROUTER, internal=[OTHER, LAUNCHPAD.upper().replace("0X", "0x")]), W) == (True, True)
    assert ah.marks(row([], to=ROUTER, internal=[OTHER]), W) == (False, False)
    assert ah.marks(row([], to=ROUTER), W) == (False, False)
    called = row([leg(ZERO, WALLET, 1)], to=ROUTER, internal=[LAUNCHPAD])
    assert ah.decode(line([called])) == [trade("buy", 1)]


def paid(source: str, target: str) -> dict:
    back = row([leg(ZERO, WALLET, 1), leg(WALLET, ZERO, 2)], to=ROUTER)
    back["internalTransactions"] = [{"from": {"address": source}, "to": {"address": target}}]
    return back


def test_the_launchpad_paying_the_wallet_marks_a_burn_never_a_mint() -> None:
    assert ah.marks(paid(LAUNCHPAD.upper().replace("0X", "0x"), WALLET), W) == (False, True)
    assert ah.marks(paid(LAUNCHPAD, OTHER), W) == (False, False)
    assert ah.marks(paid(OTHER, WALLET), W) == (False, False)
    counts: Counter = Counter()
    assert ah.decode(line([paid(LAUNCHPAD, WALLET)]), counts=counts) == [{**trade("sell", 2)}]
    assert counts == Counter({"unmarked_mint": 1, "sell": 1, "trade_sell": 1})


def test_each_kind_of_leg() -> None:
    assert ah.leg_kind(None, W, W, True, False) == "buy"
    assert ah.leg_kind(W, None, W, False, True) == "sell"
    assert ah.leg_kind(None, W, W, False, True) == "unmarked_mint"
    assert ah.leg_kind(W, None, W, True, False) == "unmarked_burn"
    assert ah.leg_kind(POOL_MANAGER, W, W, True, True) == "pool_manager_leg"
    assert ah.leg_kind(W, POOL_MANAGER, W, False, False) == "pool_manager_leg"
    assert ah.leg_kind(OTHER, W, W, True, True) == "transfer"
    assert ah.leg_kind(W, OTHER, W, True, True) == "transfer"
    assert ah.leg_kind(None, OTHER, W, True, True) == "foreign_leg"
    assert ah.leg_kind(OTHER, None, W, True, True) == "foreign_leg"


def test_unmarked_legs_are_left_out_and_counted_by_group_and_by_census_match() -> None:
    legs = [leg(ZERO, WALLET, 1), leg(WALLET, ZERO, 2), leg(POOL_MANAGER, WALLET, 3), leg(OTHER, WALLET, 4),
            leg(ZERO, OTHER, 5), leg(ZERO, WALLET, 6), leg(ZERO, WALLET, 8)]
    census = frozenset({(TOKEN.lower(), 100, 1), (TOKEN.lower(), 100, 2), (TOKEN.lower(), 100, 3),
                        (TOKEN.lower(), 100, 4), (TOKEN.lower(), 100, 5), (TOKEN.lower(), 100, 6),
                        (TOKEN.lower(), 101, 1)})
    counts: Counter = Counter()
    assert ah.decode(line([row(legs, to=ROUTER)]), census, counts) == []
    assert counts == Counter({"unmarked_mint": 3, "unmarked_burn": 1, "pool_manager_leg": 1, "transfer": 1,
                              "foreign_leg": 1, "census_match:unmarked_mint": 2, "census_match:unmarked_burn": 1,
                              "census_match:pool_manager_leg": 1, "census_match:transfer": 1})


def test_a_trade_at_a_census_key_is_no_census_match() -> None:
    counts: Counter = Counter()
    ah.decode(line([row([leg(ZERO, WALLET, 1)])]), frozenset({(TOKEN.lower(), 100, 1)}), counts)
    assert counts == Counter({"buy": 1, "trade_buy": 1})


def test_a_failed_transaction_a_zero_leg_and_a_repeated_place_are_left_out_and_counted() -> None:
    counts: Counter = Counter()
    rows = [row([leg(ZERO, WALLET, 1)], status="0"), row([leg(ZERO, WALLET, 2, 0), leg(OTHER, WALLET, 3, 0)]),
            row([leg(ZERO, WALLET, 4), leg(ZERO, WALLET, 4), leg(WALLET, ZERO, 5)]), row([leg(ZERO, WALLET, 4)]),
            row([leg(ZERO, OTHER, 6, 0)]), row([leg(ZERO, WALLET, 7)], status="0")]
    assert ah.decode(line(rows), counts=counts) == [trade("buy", 4), trade("sell", 5)]
    assert counts == Counter({"failed_transaction": 2, "zero_amount": 2, "duplicate_leg": 2, "buy": 1, "sell": 1,
                              "foreign_leg": 1, "trade_buy": 1, "trade_sell": 1})


def test_the_same_index_in_another_block_or_token_is_another_place() -> None:
    other = "0x00000000000000000000000000000000000000c3"
    got = ah.decode(line([row([leg(ZERO, WALLET, 1)], block=100), row([leg(ZERO, WALLET, 1)], block=101),
                          row([leg(ZERO, WALLET, 1, token=other)], block=100)]))
    assert [(t["launch_id"], t["height"], t["index"]) for t in got] == [
        (TOKEN.lower(), 100, 1), (TOKEN.lower(), 101, 1), (other, 100, 1)]


def test_the_amount_is_in_the_tokens_own_decimals() -> None:
    got = ah.decode(line([row([leg(ZERO, WALLET, 1, 1_500_000, decimals=6), leg(ZERO, WALLET, 2, 25)])]))
    assert [t["token_amount"] for t in got] == [1.5, 25e-18]


def test_a_row_without_transfers_or_internal_transactions_is_read() -> None:
    bare = row([])
    del bare["erc20Transfers"]
    counts: Counter = Counter()
    assert ah.decode(line([bare, row([leg(ZERO, WALLET, 1)], to=ROUTER)]), counts=counts) == []
    assert counts == Counter({"unmarked_mint": 1})


def test_decode_all_keeps_the_lines_order_and_counts_entries_and_rows() -> None:
    first = line([row([leg(ZERO, WALLET, 1)]), row([], status="0")])
    second = line([row([leg(WALLET, ZERO, 2)])])
    got, counts = ah.decode_all([first, second], frozenset({(TOKEN.lower(), 100, 9)}))
    assert [t["side"] for t in got] == ["buy", "sell"]
    assert counts == Counter({"entries": 2, "rows": 3, "buy": 1, "sell": 1, "failed_transaction": 1,
                              "trade_buy": 1, "trade_sell": 1})


def test_decode_all_passes_the_census_on() -> None:
    _, counts = ah.decode_all([line([row([leg(ZERO, WALLET, 1)], to=ROUTER)])], frozenset({(TOKEN.lower(), 100, 1)}))
    assert counts["census_match:unmarked_mint"] == 1


def test_decode_without_counts_still_decodes() -> None:
    assert ah.decode(line([row([leg(ZERO, WALLET, 1)])])) == [trade("buy", 1)]
