"""A fake Avalanche behind the transport of `scripts/checks/avaxclient.py`: the public RPC (headers, receipts,
`eth_getLogs` capped at 100 blocks, `eth_call`) and the Data API (an address's transactions, a token's transfers,
paged with offsets as tokens), and a fake wall clock. Every row is made by hand in the real shapes with made-up
addresses; a real response never enters the repository (CLAUDE.md)."""
import json
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from scripts.checks import avaxclient


class Clock:
    """Wall seconds that move only when something sleeps; each sleep recorded."""

    def __init__(self, now: float = 1_800_000_000.0) -> None:
        self.now = now
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class Chain:
    """Blocks `0..head` at `seconds(block)`; logs (raw RPC rows); receipts by hash; Data API rows by path."""

    def __init__(self, seconds: Callable[[int], int], head: int) -> None:
        self.seconds, self.head = seconds, head
        self.receipts: dict[str, dict] = {}
        self.transactions: dict[str, dict] = {}  # eth_getTransactionByHash's answers (none: null)
        self.extra_logs: list[dict] = []
        self.data: dict[str, list[dict]] = {}
        self.calls: dict[str, str] = {}
        self.page = 100
        self.served: list[str] = []
        self.fail: list[int] = []  # statuses served before the next real answer

    def logs(self) -> list[dict]:
        rows = [row for r in self.receipts.values() for row in r.get("logs") or []] + self.extra_logs
        unique = {(row["transactionHash"], row["logIndex"], row["address"]): row for row in rows}
        return list(unique.values())

    def rpc(self, method: str, params: list) -> object:
        if method == "eth_getBlockByNumber":
            number = self.head if params[0] == "latest" else int(params[0], 16)
            return None if number > self.head else {"number": hex(number), "timestamp": hex(self.seconds(number))}
        if method == "eth_getTransactionReceipt":
            return self.receipts.get(params[0])
        if method == "eth_getTransactionByHash":
            return self.transactions.get(params[0])
        if method == "eth_call":
            return self.calls[params[0]["data"]]
        first, last = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        if last - first + 1 > 100:
            raise ValueError("block range too large")
        topics = params[0].get("topics") or []
        return [row for row in self.logs() if first <= int(row["blockNumber"], 16) <= last
                and row["address"].lower() == params[0]["address"]
                and all(t is None or (len(row["topics"]) > k and row["topics"][k] == t) for k, t in enumerate(topics))]

    def data_api(self, url: str) -> dict:
        parsed = urlparse(url)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        path = parsed.path.split("/43114/", 1)[1]
        rows = [r for r in self.data.get(path, []) if self.within(r, query)]
        rows.sort(key=lambda r: int(block_of(r)), reverse=query.get("sortOrder", "desc") == "desc")
        at = int(query.get("pageToken", 0))
        size = min(int(query["pageSize"]), self.page)
        more = at + size < len(rows)
        return {"transactions" if "transactions" in path else "transfers": rows[at:at + size],
                **({"nextPageToken": str(at + size)} if more else {})}

    @staticmethod
    def within(row: dict, query: dict) -> bool:
        block = int(block_of(row))
        return int(query.get("startBlock", 0)) <= block <= int(query.get("endBlock", 10 ** 12))

    def __call__(self, method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
        self.served.append(url)
        if self.fail:
            return self.fail.pop(0), b"error code: 1015"
        if url == avaxclient.RPC:
            call = json.loads(body)
            try:
                result = self.rpc(call["method"], call["params"])
            except ValueError as error:
                return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": str(error)}}).encode()
            return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}).encode()
        return 200, json.dumps(self.data_api(url)).encode()


def block_of(row: dict) -> str:
    return row.get("blockNumber") or row["nativeTransaction"]["blockNumber"]


def client(chain: Chain, folder: Path, clock: Clock | None = None) -> avaxclient.Client:
    """A client of the fake chain with both limiters under `folder`."""
    clock = clock or Clock()
    limiters = {"rpc": avaxclient.Limiter(folder, "rpc", clock, clock.sleep),
                "data": avaxclient.Limiter(folder, "data", clock, clock.sleep, avaxclient.DAILY_CAP)}
    return avaxclient.Client(chain, limiters, clock.sleep)
