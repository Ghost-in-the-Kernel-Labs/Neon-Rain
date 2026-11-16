"""Avalanche's census fetch (R-056 (2) (A); TODO 10.8 step 5): every create of the launchpad inside the bounds, each
launch read to A = 7 days, checkpointed per launch.

  1. `creates`: the Data API's pages of the launchpad's transactions over the blocks of `[first, end)` (the first
     block at or after each bound, from headers), ascending, keeping both create methods (`CREATE_METHODS`) with a
     second inside the bounds; written whole to `creates.jsonl` once read, so a rerun reads no page twice.
  2. per create (`fetch_launch`): its receipt (the token id and token: `arena.decode_launchpad`'s Create; a receipt
     with none, or with two, is recorded and counted); the token's Data API transfers over the create's block to the
     last block before `created + AGE` (rows at or after that second dropped); one receipt per other transaction
     holding a transfer; if the launch migrated, its pool (`arena.find_pool`), the PoolManager's logs of the pool id
     taken from those receipts (the coordinator's choice on the pilot's point 1), one `eth_call` of the position's
     liquidity (`getPositionLiquidity`, the migration's ModifyLiquidity salt) at the last block before
     `observed_until + 1`, and `SAMPLE_WINDOWS` `eth_getLogs` windows of 100 blocks of the pool id at seeded random
     places from the migration to that block, each compared with the receipts' pool logs in its blocks
     (disagreements counted either way).
  3. each launch is one line of `launches.jsonl`, appended when the launch is whole; a rerun skips the creates
     already there (a part line left by a stop is cut first, `avaxclient.repair_tail`).
`ids` says whether the token ids are contiguous: every id from the first to the last present exactly once, the
missing and repeated counted (F-17). The frames are `scripts/checks/avaxframes.py`'s. Nothing here reads the clock.
"""
import json
import random
from collections import Counter
from pathlib import Path

from neonrain.chain import arena, evm
from scripts.checks import avaxclient

FIRST = 1778025600  # R-056 (2): Solana's bounds, to the second
END = 1793836800
AGE = 604800  # A = 7 days (R-045 (c))
CREATE_METHODS = ("0xa9b3f3e5", "0x30f51a46")
SAMPLE_WINDOWS = 10
SAMPLE_SEED = "neon-rain-R-056-pool-sample"
POSITION_LIQUIDITY = "0x1efeed33"  # PositionManager.getPositionLiquidity(uint256), read by the pilot (NR-F-19)


def create_row(row: dict) -> dict | None:
    """A Data API transaction row as a create (tx, block, time, method), None for another method."""
    native = row.get("nativeTransaction") or {}
    method = (native.get("method") or {}).get("methodHash")
    if method not in CREATE_METHODS:
        return None
    return {"tx": native["txHash"].lower(), "block": int(native["blockNumber"]),
            "time": int(native["blockTimestamp"]), "method": method}


def creates(client: avaxclient.Client, blocks: avaxclient.Blocks, out: Path, first: int = FIRST,
            end: int = END) -> list[dict]:
    """The creates inside `[first, end)` in block order, from `out/creates.jsonl` when a run has read them."""
    path = out / "creates.jsonl"
    if path.exists():
        return [json.loads(line) for line in path.read_text().splitlines()]
    params = {"startBlock": blocks.first_at(first), "endBlock": blocks.first_at(end) - 1, "sortOrder": "asc"}
    found: dict[str, dict] = {}
    for page in client.pages(f"addresses/{arena.LAUNCHPAD}/transactions", params):
        for row in page:
            made = create_row(row)
            if made is not None and first <= made["time"] < end:
                found.setdefault(made["tx"], made)
    rows = sorted(found.values(), key=lambda r: (r["block"], r["tx"]))
    temp = path.with_name(path.name + ".tmp")
    temp.write_text("".join(json.dumps(r) + "\n" for r in rows))
    temp.replace(path)
    return rows


def receipt(client: avaxclient.Client, tx: str) -> dict:
    """A transaction's receipt; FetchError when the RPC has none."""
    found = client.rpc("eth_getTransactionReceipt", [tx])
    if not isinstance(found, dict):
        raise avaxclient.FetchError(f"no receipt for {tx}")
    return found


def transfers(client: avaxclient.Client, token: str, first_block: int, last_block: int, before: int) -> list[dict]:
    """The token's Data API transfer rows over the blocks, those at or after `before` dropped."""
    params = {"startBlock": first_block, "endBlock": last_block}
    rows = [r for page in client.pages(f"tokens/{token}/transfers", params) for r in page]
    return [r for r in rows if int(r["blockTimestamp"]) < before]


def pool_logs(receipts: list[dict], pool_id: str) -> list[dict]:
    """The PoolManager's raw logs of the pool id in the receipts, in place order."""
    rows = [row for r in receipts for row in r.get("logs") or []
            if row["address"].lower() == arena.POOL_MANAGER and len(row["topics"]) > 1
            and row["topics"][1].lower() == pool_id]
    return sorted(rows, key=lambda row: evm.place(evm.rpc_log(row)))


def sample_windows(pool_id: str, first_block: int, last_block: int, count: int = SAMPLE_WINDOWS) -> list[int]:
    """The first blocks of `count` windows of 100 blocks inside [first_block, last_block], seeded by the pool id."""
    span = last_block - first_block - 98
    if span <= 0:
        return [first_block]
    chosen = random.Random(f"{SAMPLE_SEED}:{pool_id}").sample(range(span), min(count, span))
    return sorted(first_block + k for k in chosen)


def sample_check(client: avaxclient.Client, pool_id: str, starts: list[int], seen: list[dict]) -> dict:
    """eth_getLogs of the pool id over each window against the receipts' pool logs in the same blocks: the logs
    each route has alone (by block, logIndex)."""
    only_logs = only_receipts = 0
    places = {evm.place(evm.rpc_log(row)) for row in seen}
    for start in starts:
        window = {"address": arena.POOL_MANAGER, "topics": [None, pool_id], "fromBlock": hex(start),
                  "toBlock": hex(start + 99)}
        got = {evm.place(evm.rpc_log(row)) for row in client.rpc("eth_getLogs", [window])}
        mine = {p for p in places if start <= p[0] <= start + 99}
        only_logs += len(got - mine)
        only_receipts += len(mine - got)
    return {"windows": len(starts), "only_logs": only_logs, "only_receipts": only_receipts}


def migration_of(receipts: list[dict], token: str, token_id: int) -> tuple[arena.Migration, evm.V4Pool] | None:
    """The launch's first migration and its pool, when both are in the receipts."""
    logs = [log for r in receipts for log in evm.receipt_logs(r)]
    moves = sorted((e for e in map(arena.decode_launchpad, logs)
                    if isinstance(e, arena.Migration) and e.token_id == token_id), key=evm.place)
    if not moves:
        return None
    pool = arena.find_pool([log for log in logs if log.tx == moves[0].tx], token)
    return (moves[0], pool) if pool is not None else None


def position_of(rows: list[dict], migration_tx: str) -> int | None:
    """The position (the salt) of the migration's first adding ModifyLiquidity."""
    for row in rows:
        found = evm.decode_v4(evm.rpc_log(row))
        if isinstance(found, evm.V4Liquidity) and found.tx == migration_tx and found.delta > 0:
            return found.salt
    return None


def pool_record(client: avaxclient.Client, receipts: list[dict], launch: dict, last_block: int) -> dict | None:
    """The migrated launch's pool: id, migration block, position, its liquidity at `last_block`, the sample check."""
    found = migration_of(receipts, launch["token"], launch["id"])
    if found is None:
        return None
    migration, pool = found
    rows = pool_logs(receipts, pool.pool_id)
    position = position_of(rows, migration.tx)
    liquidity = None if position is None else int(client.rpc("eth_call", [
        {"to": arena.POSITION_MANAGER, "data": POSITION_LIQUIDITY + format(position, "064x")}, hex(last_block)]), 16)
    starts = sample_windows(pool.pool_id, migration.block, last_block)
    return {"pool_id": pool.pool_id, "migration_block": migration.block, "position": position,
            "liquidity_at_end": liquidity, "logs": rows, "sample": sample_check(client, pool.pool_id, starts, rows)}


def fetch_launch(client: avaxclient.Client, blocks: avaxclient.Blocks, create: dict) -> dict:
    """One launch whole (the module docstring's step 2) as its checkpoint line."""
    first = receipt(client, create["tx"])
    made = [e for e in map(arena.decode_launchpad, evm.receipt_logs(first)) if isinstance(e, arena.Create)]
    record = {**create, "creates_in_receipt": len(made)}
    if len(made) != 1:
        return record
    last_block = blocks.first_at(create["time"] + AGE) - 1
    record.update(id=made[0].token_id, token=made[0].token, creator=made[0].creator, last_block=last_block,
                  transaction_index=int(first.get("transactionIndex", "0x0"), 16))
    record["rows"] = transfers(client, made[0].token, create["block"], last_block, create["time"] + AGE)
    others = sorted({r["txHash"].lower() for r in record["rows"]} - {create["tx"]})
    receipts = [first] + [receipt(client, tx) for tx in others]
    record["receipts"] = receipts
    record["pool"] = pool_record(client, receipts, record, last_block)
    return record


def done_creates(path: Path) -> set[str]:
    """The create transactions already whole in `launches.jsonl` (a part line cut first)."""
    avaxclient.repair_tail(path)
    if not path.exists():
        return set()
    with path.open() as handle:
        return {json.loads(line)["tx"] for line in handle}


def run(client: avaxclient.Client, blocks: avaxclient.Blocks, out: Path, first: int = FIRST, end: int = END,
        limit: int | None = None) -> dict:
    """Fetches every create not yet in `out/launches.jsonl`, `limit` launches at most; returns this run's counts."""
    path = out / "launches.jsonl"
    found = creates(client, blocks, out, first, end)
    done = done_creates(path)
    fetched = 0
    with path.open("a") as handle:
        for create in found:
            if create["tx"] in done:
                continue
            if limit is not None and fetched >= limit:
                break
            handle.write(json.dumps(fetch_launch(client, blocks, create)) + "\n")
            handle.flush()
            fetched += 1
    return {"creates": len(found), "fetched": fetched, "done": len(done) + fetched}


def ids(numbers: list[int]) -> dict:
    """Completeness by token id (F-17): first, last, present, missing between them, repeated."""
    if not numbers:
        return {"first": None, "last": None, "present": 0, "missing": 0, "repeated": 0}
    counted = Counter(numbers)
    first, last = min(counted), max(counted)
    return {"first": first, "last": last, "present": len(counted), "missing": last - first + 1 - len(counted),
            "repeated": sum(n - 1 for n in counted.values())}
