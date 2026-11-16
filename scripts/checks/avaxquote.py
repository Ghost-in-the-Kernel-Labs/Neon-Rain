"""AVAX's USD series from Uniswap v3's WAVAX/USDC 0.05% pool, R-050's rule as R-056 and ROADMAP §6 adapt it (TODO
10.8 step 4).

On a grid of `STEP` seconds over the census bounds plus R-050's margin (from T0 − 600 to the largest
`observed_until`), for each grid second g: the first block whose second is at or after g, found from headers
(`avaxclient.Blocks`); the pool's logs over that block and the next 99 (`eth_getLogs`' cap), then the next 100 when
none qualifies (`WINDOWS`); the first Swap in (block, logIndex) order that qualifies is the row: its two amounts move
opposite ways, |ΔUSDC| ≥ `MIN_USDC`, its transaction holds no other event of the pool (R-050's "no liquidity,
position or fee-collection" read for a v3 pool: a Mint, Burn, Collect or Flash in the transaction excludes its
swap), and its block's second, read from its header, is before g + STEP. The row is (that second, |ΔUSDC| /
|ΔWAVAX|), read from the event's own amounts; no transaction is read. Rows are deduplicated and checked for
continuity by `scripts/checks/quoteusd.py` (R-050's precision: within 1.5x of the last kept row), its checkpoint
format shared: one line per finished grid point, so a stopped run resumes.
"""
import json
from pathlib import Path

from neonrain.chain import evm
from scripts.checks import avaxclient, quoteusd

POOL = "0xfae3f424a0a47706811521e3ee268f00cfb5c45e"  # token0 WAVAX (18 decimals), token1 USDC (6)
DECIMALS = (18, 6)
STEP = 300
MIN_USDC = 100 * 10 ** 6
WINDOW_BLOCKS = 100  # the public RPC's eth_getLogs cap (ACCESS-ROUTES §8)
WINDOWS = 2
CENSUS_FIRST = 1778025600  # R-056 (2): Solana's bounds
CENSUS_END = 1793836800
AGE = 604800
GRID_FIRST = CENSUS_FIRST - 600  # R-050: T0 − 600
GRID_LAST = CENSUS_END - 1 + AGE - 1  # the largest observed_until a launch inside the bounds can have


def plain_swaps(rows: list[dict]) -> tuple[list[evm.V3Swap], int]:
    """The pool's Swaps in place order whose transaction holds no other event of the pool, and how many swaps were
    left out for one."""
    logs = [evm.rpc_log(row) for row in rows if row["address"].lower() == POOL]
    other = {log.tx for log in logs if not log.topics or log.topics[0] != evm.V3_SWAP}
    swaps = sorted((s for s in map(evm.decode_v3_swap, logs) if s is not None), key=evm.place)
    kept = [s for s in swaps if s.tx not in other]
    return kept, len(swaps) - len(kept)


def price(swap: evm.V3Swap) -> float | None:
    """USD per AVAX of a qualifying swap (opposite signs, |ΔUSDC| at least MIN_USDC), else None."""
    if abs(swap.amount1) < MIN_USDC:
        return None
    return evm.v3_price(swap, *DECIMALS)


def logs(client: avaxclient.Client, first: int) -> list[dict]:
    """The pool's logs over WINDOW_BLOCKS blocks from `first`."""
    window = {"address": POOL, "fromBlock": hex(first), "toBlock": hex(first + WINDOW_BLOCKS - 1)}
    found = client.rpc("eth_getLogs", [window])
    if not isinstance(found, list):
        raise avaxclient.FetchError(f"eth_getLogs from {first}: not a list")
    return found


def point(client: avaxclient.Client, blocks: avaxclient.Blocks, second: int, counts: dict[str, int]
          ) -> tuple[quoteusd.Row | None, int]:
    """The grid second's row (or None) and the swaps read, by the module docstring's rule."""
    start = blocks.first_at(second)
    read = 0
    for window in range(WINDOWS):
        swaps, excluded = plain_swaps(logs(client, start + window * WINDOW_BLOCKS))
        read += len(swaps) + excluded
        counts["excluded_not_plain"] = counts.get("excluded_not_plain", 0) + excluded
        for swap in swaps:
            usd = price(swap)
            if usd is None:
                continue
            when = blocks.time(swap.block)
            return ((when, usd) if when < second + STEP else None), read
    return None, read


def requests(client: avaxclient.Client) -> int:
    """Every request the client has made, both hosts."""
    return sum(client.requests.values())


def fetch(client: avaxclient.Client, blocks: avaxclient.Blocks, points: list[int], checkpoint: Path,
          limit_requests: int | None = None) -> dict[str, int]:
    """Each grid point not yet in the checkpoint, a line appended as it finishes (quoteusd's format, `tx` the swaps
    read); stops after `limit_requests` requests of this run. Returns this run's counts."""
    avaxclient.repair_tail(checkpoint)
    done = quoteusd.read_checkpoint(checkpoint)
    start = requests(client)
    counts = {"excluded_not_plain": 0, "points_none": 0}
    with checkpoint.open("a") as out:
        for second in points:
            if second in done:
                continue
            if limit_requests is not None and requests(client) - start >= limit_requests:
                break
            row, read = point(client, blocks, second, counts)
            done[second] = (row, read)
            counts["points_none"] += row is None
            out.write(json.dumps({"g": second, "row": row, "tx": read}) + "\n")
            out.flush()
    return {**counts, "requests": requests(client) - start,
            "points_done": sum(1 for p in points if p in done), "points_total": len(points)}
