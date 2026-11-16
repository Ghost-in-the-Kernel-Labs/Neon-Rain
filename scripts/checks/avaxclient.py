"""Avalanche's two free routes behind one limiter per host shared by every process (R-056 (4); TODO 10.8).

The rate (R-056): each host at most `PER_SECOND` requests a second across every process that uses the same lock
folder (a lock file and a JSON state per host: the next free second, the day's count, the last 1,000 statuses and
`slow`); on a 429 (or a gateway's 5xx, or a dropped connection) the request is retried after a back-off doubling from
1 s, capped at 60 s; once 429s pass 15% of the last 1,000 requests of a host (more than 150), that host runs at 1 a
second for the rest of the run (`slow` stays in its state until the file is removed); the Data API at most
`DAILY_CAP` requests a UTC day, past which `DailyCap` is raised (a rerun after midnight resumes). The public RPC is
`RPC`, the Data API `DATA_API`; no key is sent, no paid tier is used (R-056).

Every call goes through a `transport(method, url, headers, body) -> (status, body bytes)`, and the clock (wall
seconds, shared between processes) and sleep are arguments (MOD-05), so the tests run offline;
`scripts/chain/quote_usd.py`'s `transport` is the real one. `Blocks` finds the first block at or after a second
from headers, caching every header it reads.
"""
import bisect
import fcntl
import json
from collections.abc import Callable, Iterator
from pathlib import Path
from urllib.parse import urlencode

RPC = "https://api.avax.network/ext/bc/C/rpc"
DATA_API = "https://glacier-api.avax.network"
CHAIN_ID = 43114
PER_SECOND = 2.0
SLOW_PER_SECOND = 1.0
WINDOW = 1000  # R-056: "15% of any 1,000 requests"
SLOW_AFTER = 150  # 429s in the window past which the host goes slow
DAILY_CAP = 50_000  # the Data API's requests a UTC day (R-056)
FIRST_BACKOFF = 1.0
MAX_BACKOFF = 60.0
MAX_TRIES = 12  # 1 + 2 + ... + 32 + 60 * 6: about seven minutes before a request fails for good
NETWORK = 599  # the transport's status for a dropped connection (scripts/checks/quoteusd.py's)
HEADERS = {"Content-Type": "application/json", "User-Agent": "research-client/0.1"}  # urllib's own is refused (1010)
SECONDS_PER_BLOCK = 1.06  # NR-F-18: to aim a header search; every answer is the header's own time
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class FetchError(Exception):
    """A request that failed for good, an RPC error, or a file that cannot be read; the message says why."""


class DailyCap(FetchError):
    """The host's requests for the UTC day reached its cap: rerun after midnight UTC to resume."""


def retried(status: int) -> bool:
    """A passing failure: a 429, a gateway's 5xx, a dropped connection."""
    return status == 429 or status >= 500


class Limiter:
    """One host's share of the rate, kept in `folder/.limit_<host>.json` under the lock `folder/.limit_<host>.lock`."""

    def __init__(self, folder: Path, host: str, clock: Callable[[], float], sleep: Callable[[float], None],
                 daily_cap: int | None = None) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.lock = folder / f".limit_{host}.lock"
        self.state = folder / f".limit_{host}.json"
        self.clock, self.sleep, self.daily_cap = clock, sleep, daily_cap

    def read(self) -> dict:
        """The host's state; a fresh one when there is no file."""
        if not self.state.exists():
            return {"next": 0.0, "day": -1, "count": 0, "recent": "", "slow": False}
        return json.loads(self.state.read_text())

    def change(self, update: Callable[[dict], None]) -> dict:
        """Apply `update` to the state under the lock and write it back; returns the state."""
        with self.lock.open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                state = self.read()
                update(state)
                temp = self.state.with_name(self.state.name + ".tmp")
                temp.write_text(json.dumps(state))
                temp.replace(self.state)
                return state
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def acquire(self) -> None:
        """Wait for the host's next free slot and take it; DailyCap when the day's cap is reached."""
        def take(state: dict) -> None:
            day = int(self.clock() // 86400)
            if state["day"] != day:
                state["day"], state["count"] = day, 0
            if self.daily_cap is not None and state["count"] >= self.daily_cap:
                raise DailyCap(f"{self.state.name}: {state['count']} requests today, the cap; rerun after 00:00 UTC")
            wait = state["next"] - self.clock()
            if wait > 0:
                self.sleep(wait)
            state["next"] = self.clock() + 1 / (SLOW_PER_SECOND if state["slow"] else PER_SECOND)
            state["count"] += 1
        self.change(take)

    def report(self, status: int) -> None:
        """Record one answer's status; past SLOW_AFTER 429s in the last WINDOW the host goes slow."""
        def note(state: dict) -> None:
            state["recent"] = (state["recent"] + ("1" if status == 429 else "0"))[-WINDOW:]
            state["slow"] = state["slow"] or state["recent"].count("1") > SLOW_AFTER
        self.change(note)


class Client:
    """The two routes through their limiters: `rpc` for the public RPC, `data_api` and `pages` for the Data API."""

    def __init__(self, transport: Transport, limiters: dict[str, Limiter], sleep: Callable[[float], None],
                 tries: int = MAX_TRIES) -> None:
        self.transport, self.limiters, self.sleep, self.tries = transport, limiters, sleep, tries
        self.requests = {host: 0 for host in limiters}
        self.statuses: dict[int, int] = {}

    def send(self, host: str, method: str, url: str, body: bytes | None) -> bytes:
        """One answer's body, retried on a passing failure with the back-off; FetchError after `tries`."""
        backoff = FIRST_BACKOFF
        status, data = 0, b""
        for _ in range(self.tries):
            self.limiters[host].acquire()
            status, data = self.transport(method, url, HEADERS, body)
            self.limiters[host].report(status)
            self.requests[host] += 1
            self.statuses[status] = self.statuses.get(status, 0) + 1
            if not retried(status):
                break
            self.sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF)
        if not 200 <= status < 300:
            raise FetchError(f"{method} {url} answered {status}: {data[:200]!r}")
        return data

    def rpc(self, method: str, params: list) -> object:
        """A JSON-RPC call's result; FetchError for an error object or a body that is not JSON-RPC."""
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        reply = parsed(self.send("rpc", "POST", RPC, body))
        if "error" in reply or "result" not in reply:
            raise FetchError(f"{method} {params}: {str(reply.get('error', reply))[:200]}")
        return reply["result"]

    def data_api(self, path: str, params: dict) -> dict:
        """One Data API answer (GET `path` with `params`)."""
        url = f"{DATA_API}/v1/chains/{CHAIN_ID}/{path}?{urlencode(params)}"
        return parsed(self.send("data", "GET", url, None))

    def pages(self, path: str, params: dict, limit: int | None = None) -> Iterator[list[dict]]:
        """The rows of every page of `path` (100 a page, following `nextPageToken`), `limit` pages at most."""
        token, count = None, 0
        while limit is None or count < limit:
            answer = self.data_api(path, {**params, "pageSize": 100, **({"pageToken": token} if token else {})})
            count += 1
            yield next((v for v in answer.values() if isinstance(v, list)), [])
            token = answer.get("nextPageToken")
            if not token:
                return


def parsed(data: bytes) -> dict:
    """A JSON object, else FetchError."""
    try:
        value = json.loads(data)
    except ValueError as error:
        raise FetchError(f"not JSON: {data[:200]!r}") from error
    if not isinstance(value, dict):
        raise FetchError(f"not a JSON object: {data[:200]!r}")
    return value


class Blocks:
    """Block headers through the RPC, cached: a block's second, and the first block at or after a second. The cache
    is kept sorted by block (a block's second never falls with its number), so a bracket is two bisections."""

    def __init__(self, client: Client) -> None:
        self.client = client
        self.times: dict[int, int] = {}
        self.blocks: list[int] = []
        self.seconds: list[int] = []
        self.head: int | None = None

    def time(self, block: int | str) -> int:
        """The block's second (`block` a number or "latest", which also sets `head`)."""
        if isinstance(block, int) and block in self.times:
            return self.times[block]
        header = self.client.rpc("eth_getBlockByNumber", [hex(block) if isinstance(block, int) else block, False])
        if not isinstance(header, dict):
            raise FetchError(f"no header for block {block}")
        number, second = int(header["number"], 16), int(header["timestamp"], 16)
        if number not in self.times:
            self.times[number] = second
            at = bisect.bisect_left(self.blocks, number)
            self.blocks.insert(at, number)
            self.seconds.insert(at, second)
        if block == "latest":
            self.head = number
        return second

    def bracket(self, second: int) -> tuple[tuple[int, int], tuple[int, int]]:
        """The closest cached blocks before `second` and at or after it (block 0 standing below every second)."""
        if self.head is None:
            self.time("latest")
        at = bisect.bisect_left(self.seconds, second)
        if at == len(self.seconds):
            raise FetchError(f"second {second} is after the chain's head")
        below = (self.blocks[at - 1], self.seconds[at - 1]) if at else (0, 0)
        return below, (self.blocks[at], self.seconds[at])

    def rate(self, block: int) -> float:
        """Seconds a block near `block`, from the cached headers at least 100 blocks below it (SECONDS_PER_BLOCK
        when there are none): the quote's grid moves a few hundred blocks a point, so the aim is local."""
        at = bisect.bisect_left(self.blocks, block)
        if at == len(self.blocks) or self.blocks[at] != block:
            return SECONDS_PER_BLOCK
        back = next((j for j in range(at - 1, max(at - 50, -1), -1) if block - self.blocks[j] >= 100), None)
        if back is None or self.seconds[at] == self.seconds[back]:
            return SECONDS_PER_BLOCK
        return (self.seconds[at] - self.seconds[back]) / (block - self.blocks[back])

    def first_at(self, second: int) -> int:
        """The first block whose second is at or after `second`: aimed from the nearer anchor at about 1.06 s a
        block (or the local rate, `rate`) while the bracket is wide, then interpolated, every fourth step a bisection."""
        (lo, lo_t), (hi, hi_t) = self.bracket(second)
        step = 0
        while hi - lo > 1:
            if step % 4 == 3:
                guess = (lo + hi) // 2
            elif hi - lo > 4096:
                rate = self.rate(lo)
                guess = lo + round((second - lo_t) / rate) if second - lo_t < hi_t - second \
                    else hi - round((hi_t - second) / rate) - 1
            else:
                guess = lo + round((second - lo_t) * (hi - lo) / max(hi_t - lo_t, 1))
            guess = min(max(guess, lo + 1), hi - 1)
            found = self.time(guess)
            if found < second:
                lo, lo_t = guess, found
            else:
                hi, hi_t = guess, found
            step += 1
        return hi


def repair_tail(path: Path) -> int:
    """Cut a checkpoint back to its last whole line (a run stopped mid-write leaves a part line); returns the bytes
    cut. No file: nothing to do."""
    if not path.exists():
        return 0
    data = path.read_bytes()
    keep = data.rfind(b"\n") + 1
    if keep < len(data):
        with path.open("r+b") as handle:
            handle.truncate(keep)
    return len(data) - keep
