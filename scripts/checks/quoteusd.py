"""SOL's USD series from Orca's SOL/USDC pool (R-050), as a library: the pure rules and a resumable fetch.

The price of SOL at a grid second is |ΔUSDC| / |ΔSOL| of the pool's own token balances in the first successful
transaction at or after it (limit 5, within `STEP` seconds) whose two deltas have opposite signs and whose |ΔUSDC| is
at least `MIN_USDC`; the row's `time` is that transaction's own `blockTime`. Every call goes through a
`transport(method, url, headers, body) -> (status, body bytes)`, so the tests run offline; `scripts/chain/quote_usd.py`
supplies the real one. Helius's key is injected by the session's proxy: none is sent. Nothing here reads the clock
or sleeps on its own: `clock` and `sleep` are arguments.
"""
import json
from collections.abc import Callable, Iterable
from pathlib import Path

URL = "https://mainnet.helius-rpc.com/"
POOL = "Czfq3xZZDmsdGdUyrNLtRhGc47cXcZtLG4crryfu44zE"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"  # read from a real response of the pool, 2026-11-13
WSOL = "So11111111111111111111111111111111111111112"
STEP = 300
MIN_USDC = 100.0
LIMIT = 5
MAX_VERSION = 1  # the newest transaction version read: a lower one makes the RPC refuse a block or transaction that holds a newer one (-32015)
MAX_PER_SECOND = 8
MAX_TRIES = 5
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]
Row = tuple[int, float]


class QuoteError(Exception):
    """A request that failed for good, or a checkpoint that cannot be read; the message says why."""


def _amount(balance: dict) -> float:
    """A token balance's amount in whole tokens, from the raw integer string and the decimals."""
    ui = balance["uiTokenAmount"]
    return int(ui["amount"]) / 10 ** int(ui["decimals"])


def _held(balances: list[dict], owner: str, mint: str) -> float:
    """The sum of the owner's balances of one mint (an owner may hold more than one account of it)."""
    return sum(_amount(b) for b in balances if b.get("owner") == owner and b.get("mint") == mint)


def pool_deltas(tx: dict, pool: str = POOL) -> tuple[float, float]:
    """(ΔUSDC, ΔSOL) of the pool's own token balances, post minus pre, in whole tokens."""
    meta = tx.get("meta") or {}
    pre = meta.get("preTokenBalances") or []
    post = meta.get("postTokenBalances") or []
    return (
        _held(post, pool, USDC) - _held(pre, pool, USDC),
        _held(post, pool, WSOL) - _held(pre, pool, WSOL),
    )


NOT_A_SWAP = ("Liquidity", "Position", "Collect")


def is_plain_swap(tx: dict) -> bool:
    """A swap instruction is logged, and no liquidity, position or fee-collection instruction is (R-050's precision:
    a position opened or closed beside a swap moves both of the pool's balances, so its deltas are no price)."""
    lines = [line for line in tx["meta"].get("logMessages") or [] if "Instruction:" in line]
    swaps = any("Swap" in line for line in lines)
    return swaps and not any(word in line for line in lines for word in NOT_A_SWAP)


def price_of(tx: dict, pool: str = POOL) -> float | None:
    """|ΔUSDC| / |ΔSOL| for a plain swap whose deltas have opposite signs and |ΔUSDC| ≥ MIN_USDC, else None."""
    if not is_plain_swap(tx):
        return None
    d_usdc, d_sol = pool_deltas(tx, pool)
    if d_usdc * d_sol >= 0 or abs(d_usdc) < MIN_USDC:
        return None
    return abs(d_usdc) / abs(d_sol)


def grid(first: int, last: int, step: int = STEP) -> list[int]:
    """first, first + step, ... up to and including last."""
    return list(range(first, last + 1, step))


def row_for(transactions: Iterable[dict], pool: str = POOL) -> Row | None:
    """(blockTime, price) of the first transaction in order that has a price, else None."""
    for tx in transactions:
        price = price_of(tx, pool)
        if price is not None:
            return int(tx["blockTime"]), price
    return None


def dedupe(rows: Iterable[Row]) -> list[Row]:
    """The rows by time, ascending, the first of any time kept: strictly ascending."""
    kept: list[Row] = []
    for time, usd in sorted(rows, key=lambda row: row[0]):
        if not kept or time > kept[-1][0]:
            kept.append((time, usd))
    return kept


def summary(rows: list[Row]) -> dict[str, int | None]:
    """rows, first, last (times) and the largest gap in seconds between neighbours; None when there are none."""
    times = [time for time, _ in rows]
    gaps = [b - a for a, b in zip(times, times[1:])]
    return {
        "rows": len(rows),
        "first": times[0] if times else None,
        "last": times[-1] if times else None,
        "largest_gap": max(gaps) if gaps else None,
    }


def request_body(start: int, step: int = STEP) -> bytes:
    """The JSON-RPC call for the window [start, start + step)."""
    return json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "getTransactionsForAddress",
        "params": [POOL, {
            "transactionDetails": "full", "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1,
            "limit": LIMIT, "sortOrder": "asc",
            "filters": {"blockTime": {"gte": start, "lt": start + step}, "status": "succeeded"},
        }],
    }).encode()


def transactions_of(reply: bytes) -> list[dict]:
    """The transactions of a reply, else QuoteError (a JSON-RPC error, or a body that is not one)."""
    result = result_of(reply)
    if not isinstance(result, dict):
        raise QuoteError(f"no result: {reply[:200]!r}")
    return result.get("data") or []


NETWORK = 599
RETRY = frozenset({429, 502, 503, 504, NETWORK})


class Client:
    """Requests at most `per_second` a second (MAX_PER_SECOND for Helius); on a passing failure (RETRY: 429, a
    gateway's 502 to 504, or the transport's NETWORK status for a dropped connection) backs off and retries, `tries`
    tries a request (MAX_TRIES for Helius)."""

    def __init__(self, transport: Transport, clock: Callable[[], float], sleep: Callable[[float], None],
                 url: str = URL, per_second: float = MAX_PER_SECOND, tries: int = MAX_TRIES) -> None:
        self.transport = transport
        self.clock = clock
        self.sleep = sleep
        self.url = url
        self.per_second = per_second
        self.tries = tries
        self.requests = 0
        self._next = 0.0

    def post(self, body: bytes) -> bytes:
        """One call's reply body; every try counts as a request."""
        headers = {"Content-Type": "application/json"}
        for attempt in range(self.tries):
            wait = self._next - self.clock()
            if wait > 0:
                self.sleep(wait)
            self._next = self.clock() + 1 / self.per_second
            self.requests += 1
            status, data = self.transport("POST", self.url, headers, body)
            if status in RETRY:
                self.sleep(2.0 ** attempt)
                continue
            if not 200 <= status < 300:
                raise QuoteError(f"POST {self.url} answered {status}: {data[:200]!r}")
            return data
        raise QuoteError(f"POST {self.url} answered {status} {self.tries} times")


def read_checkpoint(path: Path) -> dict[int, tuple[Row | None, int]]:
    """grid second -> (row or None, transactions returned) for every finished point; empty if no file."""
    done: dict[int, tuple[Row | None, int]] = {}
    if not path.exists():
        return done
    for number, line in enumerate(path.read_text().splitlines(), 1):
        try:
            item = json.loads(line)
            row = None if item["row"] is None else (int(item["row"][0]), float(item["row"][1]))
            done[int(item["g"])] = (row, int(item["tx"]))
        except (ValueError, KeyError, TypeError, IndexError) as error:
            raise QuoteError(f"{path} line {number} is not a checkpoint line") from error
    return done


def fetch(client: Client, points: list[int], checkpoint: Path, limit_requests: int | None = None,
          step: int = STEP) -> dict[str, int]:
    """Fetches each grid point not yet in the checkpoint, appending a line per point as it finishes.

    Stops after `limit_requests` requests of this run (None: no limit). Returns this run's counts:
    requests, transactions, points_done (including earlier runs'), points_total."""
    done = read_checkpoint(checkpoint)
    transactions = 0
    start = client.requests
    with checkpoint.open("a") as out:
        for point in points:
            if point in done:
                continue
            if limit_requests is not None and client.requests - start >= limit_requests:
                break
            found = transactions_of(client.post(request_body(point, step)))
            row = row_for(found)
            transactions += len(found)
            done[point] = (row, len(found))
            out.write(json.dumps({"g": point, "row": row, "tx": len(found)}) + "\n")
            out.flush()
    return {"requests": client.requests - start, "transactions": transactions,
            "points_done": sum(1 for p in points if p in done), "points_total": len(points)}


JUMP = 1.5


def continuous(rows: list[Row], jump: float = JUMP) -> tuple[list[Row], int]:
    """The rows that agree with the series so far, and how many were dropped (R-050's precision).

    Looking back only: a row is kept when its price is within a factor `jump` of the last kept row's (SOL does not
    move 1.5x between two swaps minutes apart; a swap and a liquidity change in one transaction does). The series
    starts at the first row that agrees with one of the next two (so one bad row cannot be the anchor); rows before
    it are dropped.
    """
    start = next((i for i in range(len(rows) - 1) if agrees_ahead(rows, i, jump)), len(rows))
    kept: list[Row] = []
    for row in rows[start:]:
        if not kept or within(kept[-1][1], row[1], jump):
            kept.append(row)
    return kept, len(rows) - len(kept)


def agrees_ahead(rows: list[Row], i: int, jump: float) -> bool:
    """Row i agrees with row i + 1 or row i + 2."""
    return any(within(rows[i][1], rows[j][1], jump) for j in (i + 1, i + 2) if j < len(rows))


def within(a: float, b: float, jump: float) -> bool:
    """b is within a factor `jump` of a, either way."""
    return a / jump <= b <= a * jump


def rows_from(checkpoint: Path, points: list[int]) -> list[Row]:
    """The deduplicated rows of the finished points among `points`, before the continuity check."""
    done = read_checkpoint(checkpoint)
    return dedupe(done[p][0] for p in points if p in done and done[p][0] is not None)


# Decision: R-050 (amended 2026-11-15). The public route: the same rule through Solana's public RPC (no key, no
# getTransactionsForAddress): the pool's signatures paged backward from an anchor block, candidates read one by one.

PUBLIC_URL = "https://api.mainnet-beta.solana.com"
PUBLIC_PER_SECOND = 2  # the endpoint allows more; 2 is polite (measured 2026-11-15)
PUBLIC_MAX_TRIES = 8  # back-off 1, 2, ..., 64 s: about two minutes before a run stops
# R-050's fourth route (2026-11-19): the same calls through Alchemy's Solana RPC, its key injected by the session's
# proxy as a bearer header (never in the URL or the code). Its free plan is 30M compute units a month and 300 a second;
# getTransaction, getSignaturesForAddress and getBlock are 40 each, getSlot and getBlockTime 20 (Alchemy's table,
# read 2026-11-18): 6 a second stays under 300.
ALCHEMY_URL = "https://solana-mainnet.g.alchemy.com/v2"
ALCHEMY_PER_SECOND = 6
PAGE = 1000  # getSignaturesForAddress's largest page
CHUNK = 288  # grid points paged backward from one anchor (a day at 300 s)
SLOTS_PER_SECOND = 2.5  # a slot's 400 ms, to aim the anchor search; corrected by each block's own blockTime
ANCHOR_SLACK = 60  # an anchor block's blockTime is in [when, when + ANCHOR_SLACK]
ANCHOR_TRIES = 20
SKIPPED = frozenset({-32007, -32009})  # getBlock: the slot was skipped, or is missing from long-term storage


class Skipped(QuoteError):
    """getBlock named a slot that holds no block."""


def rpc_body(method: str, params: list) -> bytes:
    """A JSON-RPC call."""
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()


def result_of(reply: bytes) -> object:
    """A reply's `result`, else QuoteError (Skipped for a skipped slot); a null result is QuoteError."""
    try:
        decoded = json.loads(reply)
    except ValueError as error:
        raise QuoteError(f"not JSON: {reply[:200]!r}") from error
    if not isinstance(decoded, dict):
        raise QuoteError(f"no result: {reply[:200]!r}")
    error = decoded.get("error")
    if isinstance(error, dict) and error.get("code") in SKIPPED:
        raise Skipped(str(error))
    if error is not None or decoded.get("result") is None:
        raise QuoteError(f"no result: {reply[:200]!r}")
    return decoded["result"]


def call(client: Client, method: str, params: list) -> object:
    """One JSON-RPC call through the client: its result."""
    return result_of(client.post(rpc_body(method, params)))


def latest(client: Client) -> tuple[int, int]:
    """(slot, blockTime) of the newest finalized slot: where the anchor search starts."""
    slot = int(call(client, "getSlot", [{"commitment": "finalized"}]))
    return slot, int(call(client, "getBlockTime", [slot]))


def aim(slot: int, time: int, when: int) -> int:
    """The slot estimated to have blockTime when + ANCHOR_SLACK / 2, from a block's (slot, time); never `slot` itself
    when the block is outside [when, when + ANCHOR_SLACK], so the search always moves."""
    target = slot + round((when + ANCHOR_SLACK / 2 - time) * SLOTS_PER_SECOND)
    if time < when:
        return max(target, slot + 1)
    return min(target, slot - 1)


def anchor(client: Client, when: int, near: tuple[int, int]) -> tuple[int, int, str]:
    """(slot, blockTime, first signature) of a block whose blockTime is in [when, when + ANCHOR_SLACK], searched from
    a known (slot, blockTime): every signature of the pool timed before `when` is older than the anchor."""
    slot = aim(near[0], near[1], when)
    options = {"encoding": "json", "transactionDetails": "signatures", "rewards": False,
               "maxSupportedTransactionVersion": MAX_VERSION, "commitment": "finalized"}
    for _ in range(ANCHOR_TRIES):
        try:
            block = call(client, "getBlock", [slot, options])
        except Skipped:
            slot += 1
            continue
        time = int(block["blockTime"])
        if when <= time <= when + ANCHOR_SLACK and block["signatures"]:
            return slot, time, block["signatures"][0]
        slot = aim(slot, time, when) if not when <= time <= when + ANCHOR_SLACK else slot + 1
    raise QuoteError(f"no anchor block for {when} in {ANCHOR_TRIES} tries")


def window(signatures: Iterable[dict], start: int, step: int = STEP) -> list[dict]:
    """The first LIMIT successful signatures timed in [start, start + step), ascending by (slot, index in the block):
    the transactions Helius's call returns for the window."""
    inside = [s for s in signatures if s.get("err") is None and start <= (s.get("blockTime") or -1) < start + step]
    return sorted(inside, key=lambda s: (s["slot"], s.get("transactionIndex", 0)))[:LIMIT]


class Pager:
    """The pool's signatures paged backward from an anchor signature, handed out one window at a time, newest
    window first."""

    def __init__(self, client: Client, before: str) -> None:
        self.client = client
        self.before = before
        self.buffer: list[dict] = []
        self.exhausted = False

    def down_to(self, start: int) -> list[dict]:
        """Every signature timed at or after `start` not yet handed out; pages until one older than `start` is seen."""
        while not self.exhausted and (not self.buffer or self.buffer[-1].get("blockTime", 0) >= start):
            page = call(self.client, "getSignaturesForAddress", [POOL, {"before": self.before, "limit": PAGE,
                                                                       "commitment": "finalized"}])
            if not page:
                self.exhausted = True
                break
            self.buffer.extend(page)
            self.before = page[-1]["signature"]
        taken = [s for s in self.buffer if s.get("blockTime", 0) >= start]
        self.buffer = [s for s in self.buffer if s.get("blockTime", 0) < start]
        return taken


def runs(points: list[int], step: int, size: int) -> list[list[int]]:
    """Ascending points cut into runs of consecutive grid points (one step apart), at most `size` a run."""
    chunks: list[list[int]] = []
    for point in points:
        if chunks and point - chunks[-1][-1] == step and len(chunks[-1]) < size:
            chunks[-1].append(point)
        else:
            chunks.append([point])
    return chunks


def fetch_public(client: Client, points: list[int], checkpoint: Path, limit_requests: int | None = None,
                 step: int = STEP) -> dict[str, int]:
    """`fetch` through the public route, into the same checkpoint: each run of unfinished points is paged backward
    from an anchor just after its last window, newest point first; a point's line is written when it finishes."""
    done = read_checkpoint(checkpoint)
    counts = {"requests": client.requests, "transactions": 0}
    near: tuple[int, int] | None = None
    with checkpoint.open("a") as out:
        for chunk in runs([p for p in points if p not in done], step, CHUNK):
            if limit_requests is not None and client.requests - counts["requests"] >= limit_requests:
                break
            near = near or latest(client)
            slot, time, first = anchor(client, chunk[-1] + step, near)
            near = (slot, time)
            pager = Pager(client, first)
            for point in reversed(chunk):
                if limit_requests is not None and client.requests - counts["requests"] >= limit_requests:
                    break
                done[point] = public_point(client, pager, point, step, counts)
                out.write(json.dumps({"g": point, "row": done[point][0], "tx": done[point][1]}) + "\n")
                out.flush()
    return {"requests": client.requests - counts["requests"], "transactions": counts["transactions"],
            "points_done": sum(1 for p in points if p in done), "points_total": len(points)}


def public_point(client: Client, pager: Pager, point: int, step: int, counts: dict[str, int]) -> tuple[Row | None, int]:
    """(row, candidates) of one grid point: its window's candidates read in order until one has a price."""
    found = window(pager.down_to(point), point, step)
    options = {"encoding": "json", "maxSupportedTransactionVersion": MAX_VERSION, "commitment": "finalized"}
    for signature in found:
        counts["transactions"] += 1
        row = row_for([call(client, "getTransaction", [signature["signature"], options])])
        if row is not None:
            return row, len(found)
    return None, len(found)
