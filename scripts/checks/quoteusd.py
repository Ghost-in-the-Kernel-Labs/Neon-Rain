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
    try:
        decoded = json.loads(reply)
    except ValueError as error:
        raise QuoteError(f"not JSON: {reply[:200]!r}") from error
    if not isinstance(decoded, dict) or "error" in decoded or not isinstance(decoded.get("result"), dict):
        raise QuoteError(f"no result: {reply[:200]!r}")
    return decoded["result"].get("data") or []


NETWORK = 599
RETRY = frozenset({429, 502, 503, 504, NETWORK})


class Client:
    """Requests at most MAX_PER_SECOND a second; on a passing failure (RETRY: 429, a gateway's 502 to 504, or the
    transport's NETWORK status for a dropped connection) backs off and retries, MAX_TRIES tries a request."""

    def __init__(self, transport: Transport, clock: Callable[[], float], sleep: Callable[[float], None]) -> None:
        self.transport = transport
        self.clock = clock
        self.sleep = sleep
        self.requests = 0
        self._next = 0.0

    def post(self, body: bytes) -> bytes:
        """One call's reply body; every try counts as a request."""
        headers = {"Content-Type": "application/json"}
        for attempt in range(MAX_TRIES):
            wait = self._next - self.clock()
            if wait > 0:
                self.sleep(wait)
            self._next = self.clock() + 1 / MAX_PER_SECOND
            self.requests += 1
            status, data = self.transport("POST", URL, headers, body)
            if status in RETRY:
                self.sleep(2.0 ** attempt)
                continue
            if not 200 <= status < 300:
                raise QuoteError(f"POST {URL} answered {status}: {data[:200]!r}")
            return data
        raise QuoteError(f"POST {URL} answered {status} {MAX_TRIES} times")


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
