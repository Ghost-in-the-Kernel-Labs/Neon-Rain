"""Avalanche holders' history rows (`scripts/checks/avaxhistory.py`'s `histories.jsonl` lines) as the wallet's trades,
in the columns `scripts/checks/historyfetch.TRADES` gives T-08 from Solana's histories (R-058 (4), its second and
third amendments). Pure: no clock, no network, no polars; the caller builds the frame. Never a real row in a test.

A stored row is the Data API's transaction: `nativeTransaction` (block, second, status, `to`), its `erc20Transfers`
and `internalTransactions`, only the legs where the wallet is a party, and no logs (J-133). So the launchpad's trade
event is not there, and a trade is read from the transaction instead, under a READING (the third amendment):
  * "lower" (the second amendment's item 1, burns as the third's item 1): the wallet's mint (`from` the zero
    address: a buy) in a successful transaction (`txStatus` "1") sent to the launchpad (`nativeTransaction.to`) or
    holding an internal transaction to it; the wallet's burn (`to` the zero address: a sell) in one so marked, or
    holding an internal transaction from the launchpad to the wallet (the curve paying the sell's AVAX).
  * "middle" (the second amendment's old upper, reported, deciding nothing): those, and every unmarked mint (a buy),
    unmarked burn (a sell) and leg between the wallet and the PoolManager (a buy when to the wallet).
  * "upper" (the third amendment's item 2, a bound on any reading): in a successful transaction, every non-zero leg
    to the wallet a buy and every leg from it a sell, any token.
  `venue_kind` "curve" for a marked mint or burn, "pool" for a PoolManager leg, else "unmarked" (T-08 reads none);
  `quote_amount` None (the second amendment's item 2: T-08 reads no quote, and the fee ratio is never used);
  `token_amount` the value over 10 ** the token's decimals. A failed transaction's legs and a repeated place are
  never a trade.
  * the place: `height` the block number, `index` the leg's `logIndex`, the key the census gives a curve swap
    (`arena`: a curve swap shares its mint's or burn's key); `time` the block's second. Addresses lowercase, as the
    census's ids.
Every leg is counted by its group, whatever the reading: `buy`, `sell` (marked), `unmarked_mint`, `unmarked_burn`
(a mint or burn of the wallet in a transaction not marked: the rows cannot show the token is the launchpad's),
`pool_manager_leg` (no Swap log tells a trade from liquidity), `transfer` (any other leg of the wallet),
`foreign_leg` (a leg without the wallet), `zero_amount`, `duplicate_leg` (a place already read in the entry: the
Data API repeats a leg), `failed_transaction` (rows); `census_match:<group>` the left-out legs whose (token, height,
index) is a census swap's key; `trade_buy` and `trade_sell` the reading's trades. Unlike Solana's, a position closed
in the pool reads as censored in the lower reading (its sell is a `pool_manager_leg`).
"""
from collections import Counter
from collections.abc import Iterable

from neonrain.chain import evm
from neonrain.chain.arena import LAUNCHPAD, POOL_MANAGER

CensusKeys = frozenset[tuple[str, int, int]]  # (token, height, index) of the census's swaps
LEFT_OUT = ("unmarked_mint", "unmarked_burn", "pool_manager_leg", "transfer")
MIDDLE = ("unmarked_mint", "unmarked_burn", "pool_manager_leg")  # the third amendment's middle count adds these
READINGS = ("lower", "middle", "upper")
VENUE = {"buy": "curve", "sell": "curve", "pool_manager_leg": "pool"}  # any other trade's venue: "unmarked"


def marks(row: dict, wallet: str) -> tuple[bool, bool]:
    """(a mint is marked, a burn is marked): a mint when the transaction is sent to the launchpad or holds an
    internal transaction to it; a burn then too, or when one from the launchpad pays the wallet (the third
    amendment's item 1)."""
    internal = row.get("internalTransactions", [])
    mint = row["nativeTransaction"]["to"]["address"].lower() == LAUNCHPAD or any(
        item["to"]["address"].lower() == LAUNCHPAD for item in internal)
    paid = any(item["from"]["address"].lower() == LAUNCHPAD and item["to"]["address"].lower() == wallet
               for item in internal)
    return mint, mint or paid


def leg_kind(src: str | None, dst: str | None, wallet: str, mint_mark: bool, burn_mark: bool) -> str:
    """What one leg of the wallet's transaction is: "buy", "sell", or the group it is left out in."""
    if wallet not in (src, dst):
        return "foreign_leg"
    if src is None:
        return "buy" if mint_mark else "unmarked_mint"
    if dst is None:
        return "sell" if burn_mark else "unmarked_burn"
    return "pool_manager_leg" if POOL_MANAGER in (src, dst) else "transfer"


def side(kind: str, dst: str | None, wallet: str, raw: int, reading: str) -> str | None:
    """The leg's side as a trade under `reading`, None when it is none: "lower" the marked mints and burns; "middle"
    those and every unmarked mint, unmarked burn and PoolManager leg; "upper" every non-zero leg to the wallet a buy
    and every leg from it a sell (the third amendment's item 2). Never a leg without the wallet."""
    if kind == "foreign_leg":
        return None
    if reading == "upper":
        return ("buy" if raw else None) if dst == wallet else "sell"
    if raw == 0:
        return None
    if kind in ("buy", "sell"):
        return kind
    if reading == "middle" and kind in MIDDLE:
        return "buy" if dst == wallet else "sell"
    return None


def decode(item: dict, census: CensusKeys = frozenset(), counts: Counter | None = None,
           reading: str = "lower") -> list[dict]:
    """One history line's trades under `reading` (historyfetch.TRADES' columns), in the rows' order and each row's
    legs' order; every leg's group counted in `counts` whatever the reading (the module docstring), and the
    reading's trades as `trade_buy` and `trade_sell`."""
    if reading not in READINGS:
        raise ValueError(f"reading {reading!r} is not one of {READINGS}")
    counts = Counter() if counts is None else counts
    wallet, entry = item["wallet"].lower(), item["launch_id"].lower()
    seen: set[tuple[str, int, int]] = set()
    out: list[dict] = []
    for row in item["rows"]:
        native = row["nativeTransaction"]
        if native["txStatus"] != "1":
            counts["failed_transaction"] += 1
            continue
        (mint, burn), height, time = marks(row, wallet), int(native["blockNumber"]), int(native["blockTimestamp"])
        for leg in row.get("erc20Transfers", []):
            token = leg["erc20Token"]["address"].lower()
            key = (token, height, int(leg["logIndex"]))
            if key in seen:
                counts["duplicate_leg"] += 1
                continue
            seen.add(key)
            raw, dst = int(leg["value"]), evm.party(leg["to"]["address"])
            kind = leg_kind(evm.party(leg["from"]["address"]), dst, wallet, mint, burn)
            traded = side(kind, dst, wallet, raw, reading)
            group = "zero_amount" if kind != "foreign_leg" and raw == 0 else kind
            counts[group] += 1
            if group in LEFT_OUT and key in census:
                counts[f"census_match:{group}"] += 1
            if traded is not None:
                counts[f"trade_{traded}"] += 1
                out.append({"wallet": wallet, "entry_launch_id": entry, "launch_id": token, "time": time,
                            "height": height, "index": key[2], "side": traded,
                            "token_amount": raw / 10 ** int(leg["erc20Token"]["decimals"]), "quote_amount": None,
                            "venue_kind": VENUE.get(kind, "unmarked")})
    return out


def decode_all(items: Iterable[dict], census: CensusKeys = frozenset(),
               reading: str = "lower") -> tuple[list[dict], Counter]:
    """Every line's trades under `reading`, in the lines' order, and the counts over them (`entries` and `rows`
    besides)."""
    counts: Counter = Counter()
    out: list[dict] = []
    for item in items:
        counts["entries"] += 1
        counts["rows"] += len(item["rows"])
        out += decode(item, census, counts, reading)
    return out, counts
