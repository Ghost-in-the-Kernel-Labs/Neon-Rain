"""R-056 (2): the generic EVM log readers, offline, on hand-built logs in the routes' shapes (NR-F-18).

Every log here is made by hand with made-up addresses (a repeated byte) and amounts: a real response never enters the
repository (CLAUDE.md, "Market data never enters this repository"). The topic hashes are the public event signatures."""
import pytest

from neonrain.chain import evm


def address(n: int) -> str:
    """A made-up address, lowercase."""
    return "0x" + format(n, "02x") * 20


def topic(a: str) -> str:
    """An address as a 32-byte topic."""
    return "0x" + "0" * 24 + a[2:]


def enc(values: list[int]) -> str:
    """ABI words: each value as 32 bytes, a negative one in two's complement."""
    return "0x" + "".join(format(v % (1 << 256), "064x") for v in values)


def log(block: int, index: int, topics: list[str], data: str, at: str = address(1), tx: str = "0xab") -> dict:
    """A JSON-RPC log row."""
    return {"blockNumber": hex(block), "logIndex": hex(index), "transactionHash": tx, "address": at,
            "topics": topics, "data": data}


ALICE, BOB, TOKEN = address(0xA1), address(0xB0), address(0x11)
POOL_ID = "0x" + "77" * 32


def test_a_log_is_read_as_its_place_and_words() -> None:
    got = evm.rpc_log(log(0x10, 3, [evm.TRANSFER], enc([5, -1]), at=TOKEN.upper().replace("0X", "0x")))
    assert (got.block, got.index, got.address, got.words) == (16, 3, TOKEN, (5, (1 << 256) - 1))
    with pytest.raises(ValueError):
        evm.rpc_log(log(1, 0, [evm.TRANSFER], "0x" + "00" * 31))


def test_signed_reads_twos_complement_at_its_width() -> None:
    assert evm.signed((1 << 256) - 1) == -1
    assert evm.signed((1 << 256) - 3, 24) == -3
    assert evm.signed(5, 128) == 5
    assert evm.signed((1 << 127), 128) == -(1 << 127)


def test_a_transfer_from_zero_is_a_mint_and_to_zero_a_burn() -> None:
    zero = topic(evm.ZERO)
    mint = evm.decode_transfer(evm.rpc_log(log(1, 0, [evm.TRANSFER, zero, topic(ALICE)], enc([7]), at=TOKEN)))
    burn = evm.decode_transfer(evm.rpc_log(log(1, 1, [evm.TRANSFER, topic(ALICE), zero], enc([7]), at=TOKEN)))
    assert (mint.src, mint.dst, mint.raw, mint.token) == (None, ALICE, 7, TOKEN)
    assert (burn.src, burn.dst) == (ALICE, None)


def test_an_erc721_transfer_is_not_an_erc20_one_and_not_a_broken_layout() -> None:
    nft = evm.rpc_log(log(1, 0, [evm.TRANSFER, topic(evm.ZERO), topic(ALICE), "0x" + "0" * 63 + "9"], "0x"))
    assert evm.decode_transfer(nft) is None
    assert not evm.known_layout_broken(nft)
    short = evm.rpc_log(log(1, 0, [evm.TRANSFER, topic(ALICE)], enc([7])))
    assert evm.decode_transfer(short) is None and evm.known_layout_broken(short)


def test_a_data_api_row_is_a_transfer_with_its_second() -> None:
    row = {"blockNumber": "120", "blockTimestamp": 1_800_000_000, "txHash": "0xAB", "logIndex": 4, "value": "9",
           "from": {"address": "0x" + "00" * 20}, "to": {"address": "0x" + "Ab" * 20},
           "erc20Token": {"address": "0x" + "1F" * 20, "decimals": 18}}
    got = evm.glacier_transfer(row)
    assert got == evm.Transfer(120, 4, "0xab", "0x" + "1f" * 20, None, "0x" + "ab" * 20, 9, 1_800_000_000)


def test_a_v4_swap_keeps_its_signs() -> None:
    row = log(5, 2, [evm.V4_SWAP, POOL_ID, topic(BOB)], enc([10 ** 21, -(10 ** 18), 2 ** 96, 55, -3, 3000]))
    got = evm.decode_v4(evm.rpc_log(row))
    assert isinstance(got, evm.V4Swap)
    assert (got.pool_id, got.sender, got.amount0, got.amount1, got.tick, got.fee) == \
        (POOL_ID, BOB, 10 ** 21, -(10 ** 18), -3, 3000)


def test_a_v4_initialize_names_its_currencies_and_hook() -> None:
    hook = address(0xE3)
    row = log(5, 0, [evm.V4_INITIALIZE, POOL_ID, topic(TOKEN), topic(ALICE)],
              enc([3000, 200, int(hook, 16), 2 ** 96, -100]))
    got = evm.decode_v4(evm.rpc_log(row))
    assert (got.currency0, got.currency1, got.fee, got.tick_spacing, got.hooks) == (TOKEN, ALICE, 3000, 200, hook)


def modify(block: int, delta: int, index: int = 0) -> evm.V4Liquidity:
    row = log(block, index, [evm.V4_MODIFY, POOL_ID, topic(BOB)], enc([-200, 200, delta, 1]))
    return evm.decode_v4(evm.rpc_log(row))


def test_a_negative_liquidity_delta_is_a_pull_and_zero_a_fee_collection() -> None:
    assert (modify(1, -5).tick_lower, modify(1, -5).delta) == (-200, -5)
    assert [evm.liquidity_kind(modify(1, d)) for d in (5, -5, 0)] == ["add", "pull", "fee_collection"]


def test_liquidity_is_counted_only_after_the_migration() -> None:
    events = [modify(10, 9, 1), modify(10, 0, 4), modify(11, -2), modify(12, 0)]
    assert evm.liquidity_counts(events, POOL_ID, after=(10, 3)) == {"fee_collection": 2, "pull": 1}
    assert evm.liquidity_counts(events, "0x" + "00" * 32) == {}


def test_a_known_topic_with_another_word_count_is_not_read() -> None:
    broken = evm.rpc_log(log(5, 2, [evm.V4_SWAP, POOL_ID, topic(BOB)], enc([1, -1, 2, 3, 4])))
    assert evm.decode_v4(broken) is None and evm.known_layout_broken(broken)
    other = evm.rpc_log(log(5, 2, ["0x" + "12" * 32], enc([1])))
    assert evm.decode_v4(other) is None and not evm.known_layout_broken(other)


def v3(amount0: int, amount1: int) -> evm.V3Swap:
    return evm.decode_v3_swap(evm.rpc_log(log(9, 1, [evm.V3_SWAP, topic(BOB), topic(ALICE)],
                                              enc([amount0, amount1, 2 ** 96, 7, -5]))))


def test_the_v3_quote_price_is_read_from_the_swap_amounts() -> None:
    # WAVAX (18 decimals) in, USDC (6) out: 2 WAVAX for 14.6 USDC is 7.3 USD an AVAX, and the other way the same
    assert v3(2 * 10 ** 18, -14_600_000).amount1 == -14_600_000
    assert evm.v3_price(v3(2 * 10 ** 18, -14_600_000), 18, 6) == pytest.approx(7.3)
    assert evm.v3_price(v3(-(10 ** 18), 7_310_000), 18, 6) == pytest.approx(7.31)
    assert evm.v3_price(v3(10 ** 18, 7_310_000), 18, 6) is None
    assert evm.v3_price(v3(0, 7_310_000), 18, 6) is None


def test_a_receipts_logs_are_ordered_by_log_index_and_a_failed_one_has_none() -> None:
    rows = [log(3, 2, [evm.TRANSFER], enc([1])), log(3, 0, [evm.TRANSFER], enc([2]))]
    assert [x.index for x in evm.receipt_logs({"status": "0x1", "logs": rows})] == [0, 2]
    assert evm.receipt_logs({"status": "0x0", "logs": rows}) == []


def test_blocks_that_share_a_second_are_ordered_by_block_then_log_index() -> None:
    # three events in one second (1.06 s blocks): the place orders them, never the time
    late = evm.Transfer(101, 0, "0x2", TOKEN, ALICE, BOB, 1, 1_800_000_000)
    early = evm.Transfer(100, 7, "0x1", TOKEN, None, ALICE, 1, 1_800_000_000)
    middle = evm.Transfer(100, 9, "0x1", TOKEN, ALICE, BOB, 1, 1_800_000_000)
    assert sorted([late, middle, early], key=evm.place) == [early, middle, late]


def test_route_agreement_counts_what_each_route_has_alone() -> None:
    one = evm.Transfer(1, 0, "0x1", TOKEN, None, ALICE, 5, None)
    two = evm.Transfer(1, 1, "0x1", TOKEN, ALICE, BOB, 2, None)
    assert evm.disagreements([one, two], [one._replace(time=7), two]) == (0, 0)
    assert evm.disagreements([one, two], [one]) == (1, 0)
    assert evm.disagreements([one], [one, two._replace(raw=3)]) == (0, 1)
