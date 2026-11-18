"""The front end's live fetch (R-059 as amended 2026-11-17, slice (iii)): one Avalanche launch that is not on disk,
fetched from its create to A = 7 days as the census fetches it (`avaxcensus`), into a viewing cache outside the
repository that no index, labelling pass, trial or probe reads. Solana's is a later task (off until SOL/USD is whole).

  1. The create check (`find_create`), before anything else: the Data API's `addresses/<token>` names the token's
     deployment transaction; its receipt must hold exactly one Create of the launchpad, for this token; anything
     else is refused, NO_DECODER. Then its name (slice (iv), R-059's amendment on a live launch's name): the create
     transaction read once (`record_name`), a request of the count's (inside its COUNT_CAP and in the ledger's
     count), kept as NAME in the launch's own folder, never in the names table (`scripts/names.py` writes that); no
     request when the table or the folder has the token's name. A folder holding a name and no RECORD is not a
     launch on disk.
  2. The count (`count`): the create check, the 7 days' last block (or the head for a younger launch), every page of
     the token's Data API transfers; at most COUNT_CAP requests, else refused, TOO_LARGE_TO_COUNT. The estimate is
     the requests spent so far, a receipt per other transaction, and a migrated launch's eth_call and sample windows
     (POOL_READS). The plan (create, span, transactions, rows) is kept under `work/`, so the fetch reads no page again.
  3. The fetch (`fetch`): at most FETCH_CAP requests in all; over that refused with the count, or with `prefix` the
     oldest transactions that fit (whole transactions, place order), marked truncated, `observed_until` the last
     trade read. Each receipt is appended to `work/receipts.jsonl` as read, so a stopped fetch resumes. The launch's
     frames are `avaxframes.batch`'s, written to `<live>/avalanche/<launch>/` with counts.json and RECORD (written
     last: a folder without it is not whole), and a line is appended to `<live>/ledger.jsonl`.
One count or fetch at a time (a lock file under `<live>`); every request goes through R-056's shared limiter and a
second per host under `<live>` that holds DAILY live requests a UTC day; a 413, or 429s past STOP_SHARE of this
fetch's requests (judged from STOP_AFTER requests on), stops it (`Stopped`) with the checkpoint kept. The transport,
clock and sleep are arguments (MOD-05), so the tests run offline. A token Ghost names takes `caps(named=True)`
(R-059's third amendment) through `scripts/frontend_named.py`; the page's caps are read when called. R-059's fifth
amendment: the newest launches are `frontlive_list.py`, a young launch's refresh `frontlive_refresh.py` (through
`built`, so its frames are staged before they replace these); a RECORD ending before create + 7 days carries `window`."""
import json
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

import polars as pl

from neonrain.chain import arena, evm
from scripts.checks import avaxcensus, avaxclient, avaxframes, filelock, frontnames, launchfetch

FOLDER = "live"  # under the data folder; read by the front end only (R-059 (3))
NETWORK = "avalanche"
ROUTE = "Avalanche Data API and public RPC (R-056)"
RECORD = "live.json"
NAME = "name.json"  # a live launch's names table line, in its own folder (the server writes under live/ only)
LEDGER = "ledger.jsonl"
COUNT_CAP = 60
FETCH_CAP = 2_000
DAILY = 10_000  # live requests per host per UTC day
STOP_SHARE = 0.15
STOP_AFTER = 20
POOL_READS = 1 + avaxcensus.SAMPLE_WINDOWS  # the position's eth_call and the sample's eth_getLogs windows
NO_DECODER = f"not a launch of {arena.LAUNCHPAD}: no decoder"
TOO_LARGE_TO_COUNT = f"too large to count: over {COUNT_CAP} requests"
NAMED = (400, 20_000, 25_000)  # a token Ghost names (R-059's third amendment): count, fetch, live requests a day
SOLANA_OFF = "Solana live fetch is off until SOL/USD is whole (R-059)"
HEX = frozenset("0123456789abcdef")


class Caps(NamedTuple):
    """The count's, the fetch's and the live day's requests: COUNT_CAP, FETCH_CAP and DAILY unless a token is named."""

    count: int
    fetch: int
    daily: int


def caps(named: bool = False) -> Caps:
    """A named token's caps (NAMED), else the module's, read when called."""
    return Caps(*NAMED) if named else Caps(COUNT_CAP, FETCH_CAP, DAILY)


class LiveError(Exception):
    """A refusal: not an address, not a launch of the launchpad, too large, a fetch already running."""


class Stopped(avaxclient.FetchError):
    """A 413, or 429s past STOP_SHARE: the fetch stops and keeps its checkpoint."""


class Guard:
    """The transport, counting what this fetch sent; raises Stopped on a 413 or too many 429s."""

    def __init__(self, transport: avaxclient.Transport) -> None:
        self.transport, self.sent, self.refused = transport, 0, 0

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        status, data = self.transport(method, url, headers, body)
        self.sent += 1
        self.refused += status == 429
        if status == 413:
            raise Stopped(f"413 from {url.split('?')[0]}: stopped, the checkpoint kept")
        if self.sent >= STOP_AFTER and self.refused > STOP_SHARE * self.sent:
            raise Stopped(f"{self.refused} of {self.sent} requests answered 429: stopped, the checkpoint kept")
        return status, data


class Both:
    """R-056's shared limiter of a host and the live one beside it (the live day's cap checked first)."""

    def __init__(self, shared: avaxclient.Limiter, live: avaxclient.Limiter) -> None:
        self.shared, self.live = shared, live

    def acquire(self) -> None:
        self.live.acquire()
        self.shared.acquire()

    def report(self, status: int) -> None:
        self.shared.report(status)
        self.live.report(status)


def make_client(transport: avaxclient.Transport, shared: dict[str, avaxclient.Limiter], live: Path,
                clock: Callable[[], float], sleep: Callable[[float], None],
                daily: int | None = None) -> tuple[avaxclient.Client, Guard]:
    """A client whose every request passes the shared limiter of its host, the live day's cap and the guard."""
    guard = Guard(transport)
    limiters = {host: Both(limiter, avaxclient.Limiter(live, f"live_{host}", clock, sleep,
                                                    DAILY if daily is None else daily))
                for host, limiter in shared.items()}
    return avaxclient.Client(guard, limiters, sleep), guard


def address(token: str) -> str:
    """The token as lowercase hex, else LiveError."""
    found = token.strip().lower()
    if len(found) != 42 or not found.startswith("0x") or not set(found[2:]) <= HEX:
        raise LiveError(f"{token.strip()[:60]!r} is not an address (0x and 40 hex digits)")
    return found


@contextmanager
def one_at_a_time(live: Path) -> Iterator[None]:
    """Hold the live lock, else LiveError."""
    live.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        try:
            stack.enter_context(filelock.held(live / ".fetch.lock", block=False))
        except filelock.Held as error:
            raise LiveError("a live fetch is running; one at a time") from error
        yield


def find_create(client: avaxclient.Client, blocks: avaxclient.Blocks, token: str) -> tuple[dict, dict]:
    """(the create, its receipt): the token's deployment transaction holding the launchpad's one Create of it."""
    try:
        meta = client.data_api(f"addresses/{token}", {})
    except avaxclient.FetchError as error:
        if " answered 404" in str(error):
            raise LiveError(NO_DECODER) from error
        raise
    tx = str((meta.get("deploymentDetails") or {}).get("txHash") or "").lower()
    if not tx:
        raise LiveError(NO_DECODER)
    first = avaxcensus.receipt(client, tx)
    made = [e for e in map(arena.decode_launchpad, evm.receipt_logs(first)) if isinstance(e, arena.Create)]
    if len(made) != 1 or made[0].token != token:
        raise LiveError(NO_DECODER)
    block = made[0].block
    create = {"tx": tx, "block": block, "time": blocks.time(block), "creates_in_receipt": 1, "id": made[0].token_id,
              "token": token, "creator": made[0].creator,
              "transaction_index": int(first.get("transactionIndex", "0x0"), 16)}
    return create, first


def record_name(client: avaxclient.Client, data: Path, create: dict) -> None:
    """The create's names (one eth_getTransactionByHash, counted with the count's) as NAME in the launch's folder
    under `<data>/live`, unless the names table (read only) or that folder has the token's name already."""
    path = data / FOLDER / NETWORK / create["token"] / NAME
    table = frontnames.table(data, NETWORK)
    if path.is_file() or any(line.get("address") == create["token"] for line in frontnames.read_table(table)):
        return
    found = client.rpc("eth_getTransactionByHash", [create["tx"]])
    write_json(path, frontnames.avalanche_entry(create["token"], create["tx"], found if isinstance(found, dict) else None))


def live_names(data: Path, network: str) -> list[dict]:
    """The names kept in the live folders of a network, in path order, each marked `live`."""
    found = sorted((data / FOLDER / network).glob(f"*/{NAME}"))
    return [{**json.loads(p.read_text()), "live": True} for p in found]


def span(blocks: avaxclient.Blocks, created: int) -> dict:
    """The last block read, the second rows must be before, and observed_until: A = 7 days, or the head's second."""
    head = blocks.time("latest")
    if created + avaxcensus.AGE <= head:
        end = created + avaxcensus.AGE
        return {"last_block": blocks.first_at(end) - 1, "before": end, "observed_until": end - 1}
    return {"last_block": blocks.head, "before": head + 1, "observed_until": head}


def read_rows(client: avaxclient.Client, token: str, first_block: int, plan: dict, pages: int,
              cap: int | None = None) -> list[dict]:
    """Every Data API transfer row of the token over the span, at most `pages` pages, else too large to count."""
    params = {"startBlock": first_block, "endBlock": plan["last_block"], "pageSize": 100}
    rows: list[dict] = []
    following = None
    for _ in range(max(pages, 0)):
        answer = client.data_api(f"tokens/{token}/transfers", {**params, **({"pageToken": following} if following
                                                                           else {})})
        rows += next((v for v in answer.values() if isinstance(v, list)), [])
        following = answer.get("nextPageToken")
        if not following:
            return [r for r in rows if int(r["blockTimestamp"]) < plan["before"]]
    raise LiveError(TOO_LARGE_TO_COUNT if cap is None else f"too large to count: over {cap} requests")


def transactions(rows: list[dict], create_tx: str) -> tuple[list[str], int | None]:
    """The other transactions in place order (each at its first row) and the index of the first touching the pool."""
    first: dict[str, tuple[int, int]] = {}
    pool: set[str] = set()
    for r in rows:
        tx = r["txHash"].lower()
        first[tx] = min(first.get(tx, (1 << 62, 0)), (int(r["blockNumber"]), int(r["logIndex"])))
        if arena.POOL_MANAGER in (r["from"]["address"].lower(), r["to"]["address"].lower()):
            pool.add(tx)
    order = sorted((tx for tx in first if tx != create_tx), key=lambda tx: (first[tx], tx))
    return order, next((k for k, tx in enumerate(order) if tx in pool), None)


def estimate(plan: dict) -> int:
    """The live fetch's requests in all: spent so far, a receipt per other transaction, the pool's reads."""
    return plan["spent"] + len(plan["others"]) + (POOL_READS if plan["pool_at"] is not None else 0)


def fitting(plan: dict, cap: int | None = None) -> int:
    """How many other transactions, oldest first, fit in `cap` (FETCH_CAP unless named; the pool's reads counted once
    its first is in)."""
    budget = (FETCH_CAP if cap is None else cap) - plan["spent"]
    kept = max(min(len(plan["others"]), budget), 0)
    at = plan["pool_at"]
    if at is not None and kept > at:
        fewer = min(len(plan["others"]), budget - POOL_READS)
        kept = fewer if fewer > at else at
    return kept


def summary(plan: dict, limits: Caps | None = None) -> dict:
    """What the page shows after a count."""
    cap = (limits or caps()).fetch
    total = estimate(plan)
    left = max(total - plan["spent"], 0)
    return {"network": NETWORK, "launch": plan["create"]["token"], "requests": total, "spent": plan["spent"],
            "minutes": round(left / avaxclient.PER_SECOND / 60, 1), "cap": cap, "over": total > cap,
            "transactions": len(plan["others"]) + 1, "prefix_transactions": fitting(plan, cap) + 1,
            "migrated": plan["pool_at"] is not None, "observed_until": plan["observed_until"]}


def write_json(path: Path, value: object) -> None:
    """`value` as JSON, written beside `path` and moved into place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(value, sort_keys=True))
    temp.replace(path)


def plan_launch(client: avaxclient.Client, blocks: avaxclient.Blocks, guard: Guard, token: str, work: Path,
                limits: Caps | None = None) -> dict:
    """The count's reads, kept under `work` (the plan, the rows, the create's receipt); the plan returned."""
    create, first = find_create(client, blocks, token)
    record_name(client, work.parents[3], create)  # work is <data>/live/avalanche/<token>/work
    plan = {"create": create, **span(blocks, create["time"])}
    cap = (limits or caps()).count
    rows = read_rows(client, token, create["block"], plan, cap - guard.sent, cap)
    plan["others"], plan["pool_at"] = transactions(rows, create["tx"])
    plan["spent"] = guard.sent
    write_json(work / "rows.json", rows)
    (work / "receipts.jsonl").write_text(json.dumps(first) + "\n")  # the create's receipt, the checkpoint's first line
    write_json(work / "plan.json", plan)  # last: a plan on disk means the count is whole
    return plan


def read_plan(work: Path) -> dict | None:
    """The kept plan, None before a count."""
    path = work / "plan.json"
    return json.loads(path.read_text()) if path.is_file() else None


def count(client: avaxclient.Client, blocks: avaxclient.Blocks, guard: Guard, live: Path, token: str,
          limits: Caps | None = None) -> dict:
    """The count of a launch not yet fetched (a kept plan answers with no request); `cached` when it is whole."""
    token = address(token)
    folder = live / NETWORK / token
    with one_at_a_time(live):
        if (folder / RECORD).is_file():
            return {"cached": True, **json.loads((folder / RECORD).read_text())}
        plan = read_plan(folder / "work") or plan_launch(client, blocks, guard, token, folder / "work", limits)
        return {"cached": False, **summary(plan, limits)}


def gather(client: avaxclient.Client, work: Path, wanted: list[str], tick: Callable[[int, int], None]) -> dict:
    """Every wanted transaction's receipt, from the checkpoint or read and appended to it."""
    path = work / "receipts.jsonl"
    avaxclient.repair_tail(path)
    with path.open() as handle:
        have = {r["transactionHash"].lower(): r for r in map(json.loads, handle) if r}
    with path.open("a") as handle:
        for done, tx in enumerate(wanted, 1):
            if tx not in have:
                have[tx] = avaxcensus.receipt(client, tx)
                handle.write(json.dumps(have[tx]) + "\n")
                handle.flush()
            tick(done, len(wanted))
    return have


def record_of(client: avaxclient.Client, plan: dict, kept: list[str], have: dict, rows: list[dict]) -> dict:
    """The launch as the census's checkpoint line, cut to the kept transactions."""
    create = plan["create"]
    inside = {create["tx"], *kept}
    rows = [r for r in rows if r["txHash"].lower() in inside]
    last_block = plan["last_block"] if len(kept) == len(plan["others"]) else \
        max([create["block"]] + [int(r["blockNumber"]) for r in rows])
    record = {**create, "last_block": last_block, "rows": rows, "receipts": [have[create["tx"]]] +
              [have[tx] for tx in kept]}
    record["pool"] = avaxcensus.pool_record(client, record["receipts"], record, last_block)
    return record


def window_note(created: int, observed_until: int) -> str | None:
    """"observed until <time>, window not complete" for a record ending before create + 7 days (R-059's fifth
    amendment (3)), else None."""
    if observed_until >= created + avaxcensus.AGE - 1:
        return None
    return f"observed until {datetime.fromtimestamp(observed_until, UTC):%Y-%m-%d %H:%M:%S} UTC, window not complete"


def built(record: dict, facts: dict) -> tuple[launchfetch.Window, dict]:
    """The launch's frames (observed_until set) and RECORD's content; the window's counts say if the launch is kept."""
    window = avaxframes.batch([record])
    swaps = window.frames["swaps"]
    observed = int(swaps["time"].max()) if facts["truncated"] and swaps.height else (
        record["time"] if facts["truncated"] else facts["observed_until"])
    launches = window.frames["launches"].with_columns(pl.lit(observed, pl.Int64).alias("observed_until"))
    found = {**facts, "network": NETWORK, "launch": record["token"], "route": ROUTE, "observed_until": observed,
             "created": record["time"], "last_block": record["last_block"],
             "window": window_note(record["time"], observed)}
    return launchfetch.Window({**window.frames, "launches": launches}, window.counts), found


def append_ledger(live: Path, line: dict) -> None:
    """One line of `<live>/ledger.jsonl`."""
    with (live / LEDGER).open("a") as handle:
        handle.write(json.dumps(line) + "\n")


def finish(folder: Path, live: Path, record: dict, facts: dict) -> dict:
    """The frames, counts.json and RECORD (last) into `folder`, a line in the ledger; RECORD's content returned."""
    window, found = built(record, facts)
    launchfetch.write_window(folder, window)
    append_ledger(live, {"time": facts["fetched_at"], "network": NETWORK, "launch": record["token"],
                         "requests": facts["requests"], "truncated": facts["truncated"], **facts.get("named", {})})
    if window.counts["launches_kept"] != 1:
        raise LiveError(f"the extract left the launch out: {window.counts['left_out']}")
    write_json(folder / RECORD, found)
    return found


def fetch(client: avaxclient.Client, blocks: avaxclient.Blocks, guard: Guard, live: Path, token: str,
          clock: Callable[[], float], prefix: bool = False, progress: Callable[[dict], None] = lambda _: None,
          limits: Caps | None = None) -> dict:
    """The live fetch (the module docstring's step 3); RECORD's content. LiveError when refused, FetchError (Stopped,
    DailyCap) when stopped with the checkpoint kept."""
    token = address(token)
    folder = live / NETWORK / token
    with one_at_a_time(live):
        if (folder / RECORD).is_file():
            return json.loads((folder / RECORD).read_text())
        plan = read_plan(folder / "work") or plan_launch(client, blocks, guard, token, folder / "work", limits)
        total, cap = estimate(plan), (limits or caps()).fetch
        if total > cap and not prefix:
            raise LiveError(f"{total} requests, over the {cap} a live fetch may spend: refused (the first "
                            f"part only is a second, explicit choice)")
        kept = plan["others"][:fitting(plan, cap)] if total > cap else plan["others"]
        mark = guard.sent
        try:
            have = gather(client, folder / "work", [plan["create"]["tx"], *kept], lambda done, of: progress(
                {"step": "receipts", "done": done, "of": of, "requests": plan["spent"] + guard.sent - mark}))
            record = record_of(client, plan, kept, have, json.loads((folder / "work/rows.json").read_text()))
        finally:
            plan["spent"] += guard.sent - mark
            write_json(folder / "work/plan.json", plan)
        facts = {"fetched_at": int(clock()), "requests": plan["spent"], "truncated": len(kept) < len(plan["others"]),
                 "observed_until": plan["observed_until"], "transactions": len(kept) + 1,
                 "of": len(plan["others"]) + 1,
                 **({"named": {"named": True, "caps": list(limits)}} if limits is not None else {})}
        return finish(folder, live, record, facts)
