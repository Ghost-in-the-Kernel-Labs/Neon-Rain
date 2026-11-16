"""Reading EVM logs, offline: the pieces every EVM chain's adapter shares (R-055: one adapter, written for Avalanche's
C-Chain and reused by Ethereum; R-056 4). What a launchpad's own events mean is its reader's
(`neonrain.chain.arena` for Avalanche's). Pure: no clock, no network, no polars.

Input shapes, as the two free routes serve them (NR-F-18, `docs/ACCESS-ROUTES.md` §8):
  * a JSON-RPC log (`eth_getLogs`' rows, a receipt's `logs`): `blockNumber`, `logIndex`, `transactionHash`,
    `address`, `topics`, `data` as hex strings (`rpc_log`);
  * an Avalanche Data API token transfer row (`/v1/chains/43114/tokens/{address}/transfers`): `blockNumber` (a decimal
    string), `blockTimestamp`, `txHash`, `from.address`, `to.address`, `logIndex`, `value` (a decimal string),
    `erc20Token.address` and `decimals` (`glacier_transfer`). Its addresses come checksummed; every address here is
    lowercase hex.
A log's place is `(block, index)`: the block's number and the log's `logIndex`, unique and ordered in a block, so
events of blocks that share a second are ordered by it (TKH-01's key `(chain, block, logIndex)`).

Events decoded (layouts read from the raw responses of NR-F-18; the standard ABIs agree):
  * ERC-20 `Transfer(address indexed from, address indexed to, uint256 value)`: from 0x0 is a mint (`src` None),
    to 0x0 a burn (`dst` None).
  * Uniswap V4 PoolManager `Initialize(id, currency0, currency1 indexed; fee, tickSpacing, hooks, sqrtPriceX96,
    tick)`, `Swap(id, sender indexed; int128 amount0, int128 amount1, sqrtPriceX96, liquidity, tick, fee)` and
    `ModifyLiquidity(id, sender indexed; int24 tickLower, int24 tickUpper, int256 liquidityDelta, bytes32 salt)`.
    A V4 Swap's amounts are the swapper's side (positive: the swapper receives; read in NR-F-18: a buy's token amount
    is positive and equals the sum of the token's transfers out of the PoolManager in its transaction).
  * Uniswap v3 pool `Swap(sender, recipient indexed; int256 amount0, int256 amount1, sqrtPriceX96, liquidity,
    tick)`, the pool's side (positive: the pool receives); the quote's price is |amount1| / |amount0| in whole units.
A log with a known topic but the wrong number of words or topics is counted `unknown_layout` by the caller
(`decode_*` return None for it), never read by guess.
"""
from collections import Counter
from typing import NamedTuple

ZERO = "0x" + "0" * 40
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
V4_INITIALIZE = "0xdd466e674ea557f56295e2d0218a125ea4b4f0f6f3307b95f85e6110838d6438"
V4_SWAP = "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f"
V4_MODIFY = "0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"


class Log(NamedTuple):
    """One EVM log: its place (block, index), transaction, emitting address and topics (lowercase hex), data words
    as unsigned integers (32 bytes each; a trailing partial word is refused by `rpc_log`)."""
    block: int
    index: int
    tx: str
    address: str
    topics: tuple[str, ...]
    words: tuple[int, ...]


class Transfer(NamedTuple):
    """An ERC-20 Transfer: `src` None for a mint, `dst` None for a burn; `raw` in the token's base units; `time` the
    block's second when the route gives it (the Data API does; a log does not)."""
    block: int
    index: int
    tx: str
    token: str
    src: str | None
    dst: str | None
    raw: int
    time: int | None


class V4Swap(NamedTuple):
    """A Uniswap V4 PoolManager Swap, the swapper's side: positive is what the swapper receives."""
    block: int
    index: int
    tx: str
    pool_id: str
    sender: str
    amount0: int
    amount1: int
    sqrt_price: int
    liquidity: int
    tick: int
    fee: int


class V4Liquidity(NamedTuple):
    """A Uniswap V4 PoolManager ModifyLiquidity: `delta` > 0 adds, < 0 removes, 0 collects fees only."""
    block: int
    index: int
    tx: str
    pool_id: str
    sender: str
    tick_lower: int
    tick_upper: int
    delta: int
    salt: int


class V4Pool(NamedTuple):
    """A Uniswap V4 PoolManager Initialize: the pool id, its currencies (currency0 < currency1), fee, spacing, hook."""
    block: int
    index: int
    tx: str
    pool_id: str
    currency0: str
    currency1: str
    fee: int
    tick_spacing: int
    hooks: str


class V3Swap(NamedTuple):
    """A Uniswap v3 pool Swap, the pool's side: positive is what the pool receives."""
    block: int
    index: int
    tx: str
    pool: str
    amount0: int
    amount1: int
    sqrt_price: int


def hex_int(value: str | int) -> int:
    """An RPC quantity ("0x1a") or a Data API decimal string ("26") or an int, as an int."""
    if isinstance(value, int):
        return value
    return int(value, 16) if value.startswith("0x") else int(value)


def signed(word: int, bits: int = 256) -> int:
    """A word's low `bits` bits as two's complement (an ABI-encoded int128 or int24 is sign-extended to 256 bits)."""
    word &= (1 << bits) - 1
    return word - (1 << bits) if word >> (bits - 1) else word


def topic_address(topic: str) -> str:
    """The address in a 32-byte topic or word (its low 20 bytes), lowercase hex."""
    return "0x" + topic[-40:].lower()


def word_address(word: int) -> str:
    """The address in a data word (its low 20 bytes), lowercase hex."""
    return "0x" + format(word & ((1 << 160) - 1), "040x")


def rpc_log(row: dict) -> Log:
    """A JSON-RPC log row as a Log; ValueError when its data is not whole 32-byte words."""
    data = row["data"][2:]
    if len(data) % 64:
        raise ValueError(f"log data of {len(data) // 2} bytes is not whole words")
    return Log(hex_int(row["blockNumber"]), hex_int(row["logIndex"]), row["transactionHash"].lower(),
               row["address"].lower(), tuple(t.lower() for t in row["topics"]),
               tuple(int(data[i:i + 64], 16) for i in range(0, len(data), 64)))


def receipt_logs(receipt: dict) -> list[Log]:
    """A transaction receipt's logs (`eth_getTransactionReceipt`'s `result`), in log order; none for a failed one."""
    if hex_int(receipt.get("status", "0x1")) != 1:
        return []
    return sorted((rpc_log(row) for row in receipt.get("logs") or []), key=place)


def place(item: Log | Transfer | V4Swap | V4Liquidity | V3Swap) -> tuple[int, int]:
    """The order of events on one chain: (block, logIndex), whatever the blocks' seconds."""
    return item.block, item.index


def party(address: str) -> str | None:
    """An address, None for the zero address (a mint's source, a burn's destination)."""
    address = address.lower()
    return None if address == ZERO else address


def decode_transfer(log: Log) -> Transfer | None:
    """An ERC-20 Transfer log as a Transfer; None for another topic or a layout that is not ERC-20's (ERC-721's
    Transfer has a third indexed topic and no data)."""
    if not log.topics or log.topics[0] != TRANSFER or len(log.topics) != 3 or len(log.words) != 1:
        return None
    return Transfer(log.block, log.index, log.tx, log.address, party(topic_address(log.topics[1])),
                    party(topic_address(log.topics[2])), log.words[0], None)


def glacier_transfer(row: dict) -> Transfer:
    """A Data API token transfer row as a Transfer, with its block's second."""
    return Transfer(hex_int(row["blockNumber"]), int(row["logIndex"]), row["txHash"].lower(),
                    row["erc20Token"]["address"].lower(), party(row["from"]["address"]), party(row["to"]["address"]),
                    int(row["value"]), int(row["blockTimestamp"]))


def decode_v4(log: Log) -> V4Pool | V4Swap | V4Liquidity | None:
    """A PoolManager log as Initialize, Swap or ModifyLiquidity; None for another topic or a layout that differs."""
    head = (log.block, log.index, log.tx)
    topic = log.topics[0] if log.topics else None
    w = log.words
    if topic == V4_SWAP and len(log.topics) == 3 and len(w) == 6:
        return V4Swap(*head, log.topics[1], topic_address(log.topics[2]), signed(w[0], 128), signed(w[1], 128),
                      w[2], w[3], signed(w[4], 24), w[5])
    if topic == V4_MODIFY and len(log.topics) == 3 and len(w) == 4:
        return V4Liquidity(*head, log.topics[1], topic_address(log.topics[2]), signed(w[0], 24), signed(w[1], 24),
                           signed(w[2]), w[3])
    if topic == V4_INITIALIZE and len(log.topics) == 4 and len(w) == 5:
        return V4Pool(*head, log.topics[1], topic_address(log.topics[2]), topic_address(log.topics[3]), w[0],
                      signed(w[1], 24), word_address(w[2]))
    return None


def decode_v3_swap(log: Log) -> V3Swap | None:
    """A Uniswap v3 pool's Swap log; None for another topic or a layout that differs."""
    if not log.topics or log.topics[0] != V3_SWAP or len(log.topics) != 3 or len(log.words) != 5:
        return None
    return V3Swap(log.block, log.index, log.tx, log.address, signed(log.words[0]), signed(log.words[1]), log.words[2])


def known_layout_broken(log: Log) -> bool:
    """True when a log carries one of the topics above but cannot be read by its layout (counted `unknown_layout`)."""
    if not log.topics or log.topics[0] not in (TRANSFER, V4_INITIALIZE, V4_SWAP, V4_MODIFY, V3_SWAP):
        return False
    if log.topics[0] == TRANSFER:
        return decode_transfer(log) is None and len(log.topics) != 4  # an ERC-721 Transfer is not broken
    return (decode_v3_swap(log) if log.topics[0] == V3_SWAP else decode_v4(log)) is None


def liquidity_kind(event: V4Liquidity) -> str:
    """`add` for a positive delta, `pull` for a negative one (liquidity removed), `fee_collection` for 0 (R-056 3: a
    delta of 0 collects fees and is not a pull)."""
    return "add" if event.delta > 0 else "pull" if event.delta < 0 else "fee_collection"


def liquidity_counts(events: list[V4Liquidity], pool_id: str, after: tuple[int, int] = (-1, -1)) -> Counter:
    """The pool's ModifyLiquidity events strictly after the place `after` (the migration's), counted by kind."""
    return Counter(liquidity_kind(e) for e in events if e.pool_id == pool_id and place(e) > after)


def v3_price(swap: V3Swap, decimals0: int, decimals1: int) -> float | None:
    """Token1 per token0 from a v3 Swap's own amounts, |amount1| / |amount0| in whole units (the quote's rule,
    NR-F-18: no transaction read); None when either amount is 0 or both move the same way (not a trade)."""
    if swap.amount0 == 0 or swap.amount1 == 0 or (swap.amount0 > 0) == (swap.amount1 > 0):
        return None
    return (abs(swap.amount1) / 10 ** decimals1) / (abs(swap.amount0) / 10 ** decimals0)


def disagreements(first: list[Transfer], second: list[Transfer]) -> tuple[int, int]:
    """Route agreement (R-056 4): the transfers in `first` and not in `second`, and the reverse, compared by place,
    token, parties and amount (not time: a log carries none)."""
    def keys(rows: list[Transfer]) -> Counter:
        return Counter((t.block, t.index, t.token, t.src, t.dst, t.raw) for t in rows)
    a, b = keys(first), keys(second)
    return sum((a - b).values()), sum((b - a).values())
