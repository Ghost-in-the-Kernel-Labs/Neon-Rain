"""Avalanche holders' history rows (`scripts/checks/avaxhistory.py`'s `histories.jsonl` lines) as the wallet's trades,
in the columns `scripts/checks/historyfetch.TRADES` gives T-08 from Solana's histories (R-058 (4) and its second
amendment). Pure: no clock, no network, no polars; the caller builds the frame. Never a real row in a test.

A stored row is the Data API's transaction: `nativeTransaction` (block, second, status, `to`), its `erc20Transfers`
and `internalTransactions`, only the legs where the wallet is a party, and no logs (J-133). So the launchpad's trade
event is not there, and a trade is read from the transaction instead (the amendment's item 1):
  * a trade is the wallet's mint (`from` the zero address: a buy) or burn (`to` the zero address: a sell) of a token,
    in a successful transaction (`txStatus` "1") that is MARKED: sent to the launchpad (`nativeTransaction.to`) or
    holding an internal transaction to it. `venue_kind` "curve"; `quote_amount` None (item 2: T-08 reads no quote,
    and the fee ratio is never used); `token_amount` the value over 10 ** the token's decimals.
  * the place: `height` the block number, `index` the leg's `logIndex`, the key the census gives a curve swap
    (`arena`: a curve swap shares its mint's or burn's key); `time` the block's second. Addresses lowercase, as the
    census's ids.
Left out, each counted (item 3): `unmarked_mint`, `unmarked_burn` (a mint or burn of the wallet in a transaction not
marked: the rows cannot show the token is the launchpad's), `pool_manager_leg` (a leg between the wallet and the
PoolManager: no Swap log tells a trade from liquidity), `transfer` (any other leg of the wallet), `foreign_leg` (a
leg without the wallet), `zero_amount`, `duplicate_leg` (a place already read in the entry: the Data API repeats a
leg), `failed_transaction` (rows). Item 4: `census_match:<group>` counts the left-out legs whose (token, height,
index) is a census swap's key (routed curve trades missed). Unlike Solana's, a position closed in the pool reads as
censored (its sell is a `pool_manager_leg`).
"""
from collections import Counter
from collections.abc import Iterable

from neonrain.chain import evm
from neonrain.chain.arena import LAUNCHPAD, POOL_MANAGER

CensusKeys = frozenset[tuple[str, int, int]]  # (token, height, index) of the census's swaps
LEFT_OUT = ("unmarked_mint", "unmarked_burn", "pool_manager_leg", "transfer")


def marked(row: dict) -> bool:
    """The transaction is sent to the launchpad or holds an internal transaction to it."""
    if row["nativeTransaction"]["to"]["address"].lower() == LAUNCHPAD:
        return True
    return any(item["to"]["address"].lower() == LAUNCHPAD for item in row.get("internalTransactions", []))


def leg_kind(src: str | None, dst: str | None, wallet: str, mark: bool) -> str:
    """What one leg of the wallet's transaction is: "buy", "sell", or the group it is left out in."""
    if wallet not in (src, dst):
        return "foreign_leg"
    if src is None:
        return "buy" if mark else "unmarked_mint"
    if dst is None:
        return "sell" if mark else "unmarked_burn"
    return "pool_manager_leg" if POOL_MANAGER in (src, dst) else "transfer"


def decode(item: dict, census: CensusKeys = frozenset(), counts: Counter | None = None) -> list[dict]:
    """One history line's trades (historyfetch.TRADES' columns), in the rows' order and each row's legs' order;
    what is left out is counted in `counts` (the module docstring)."""
    counts = Counter() if counts is None else counts
    wallet, entry = item["wallet"].lower(), item["launch_id"].lower()
    seen: set[tuple[str, int, int]] = set()
    out: list[dict] = []
    for row in item["rows"]:
        native = row["nativeTransaction"]
        if native["txStatus"] != "1":
            counts["failed_transaction"] += 1
            continue
        mark, height, time = marked(row), int(native["blockNumber"]), int(native["blockTimestamp"])
        for leg in row.get("erc20Transfers", []):
            token = leg["erc20Token"]["address"].lower()
            key = (token, height, int(leg["logIndex"]))
            if key in seen:
                counts["duplicate_leg"] += 1
                continue
            seen.add(key)
            raw = int(leg["value"])
            kind = leg_kind(evm.party(leg["from"]["address"]), evm.party(leg["to"]["address"]), wallet, mark)
            if kind != "foreign_leg" and raw == 0:
                kind = "zero_amount"
            counts[kind] += 1
            if kind in LEFT_OUT and key in census:
                counts[f"census_match:{kind}"] += 1
            if kind in ("buy", "sell"):
                out.append({"wallet": wallet, "entry_launch_id": entry, "launch_id": token, "time": time,
                            "height": height, "index": key[2], "side": kind,
                            "token_amount": raw / 10 ** int(leg["erc20Token"]["decimals"]), "quote_amount": None,
                            "venue_kind": "curve"})
    return out


def decode_all(items: Iterable[dict], census: CensusKeys = frozenset()) -> tuple[list[dict], Counter]:
    """Every line's trades, in the lines' order, and the counts over them (`entries` and `rows` besides)."""
    counts: Counter = Counter()
    out: list[dict] = []
    for item in items:
        counts["entries"] += 1
        counts["rows"] += len(item["rows"])
        out += decode(item, census, counts)
    return out, counts
