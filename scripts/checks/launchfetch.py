"""The window fetcher (TODO 10.1/10.2, R-044, R-045, R-049): one creation window to the token harness's frames.

For one window `[start, end)` of `neonrain.chain.windows.windows()`:
  1. the creates: Helius `getTransactionsForAddress` on the mint authority over the window (succeeded, ascending,
     limit 100, `paginationToken` to the last page), keeping the rows where `pump.find_create` finds one;
  2. each launch's history: the same call on its mint over `[created, created + AGE)`, every page, so the launch is
     observed to `created + AGE - 1` (R-045 c);
  3. `pump.extract_launch` per launch and `pump.merge` over the launches that stay;
  4. a launch that migrates in its own creation second is left out whole and counted by reason
     (`migration_not_after_create`, else `pool_event_no_venue`): R-045's share the route could not return; every
     skip reason of every fetched launch, those left out included, is counted in `skipped`;
  5. the frames with TKH-03's columns and dtypes. `launches` has `chain`, `launch_id`, `created` and
     `observed_until`; `end` and `end_kind` are R-049's labelling pass, not set here.

A page that fails after the retries (the client's 429 back-off, then `PAGE_TRIES` tries here) fails the window whole:
`FetchError`, nothing written. Files go to a per-window folder outside the repository; with a store each is uploaded
by its SHA-256 (`scripts/checks/r2store.py`) and its three-column line is appended to `index.tsv` only when all six
are stored, so a window is either in the index whole or not at all. Every call goes through a transport, so the tests
run offline; `scripts/chain/launches.py` supplies the real ones. The clock and sleep are arguments (MOD-05).
"""
import json
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple

import polars as pl

from neonrain.chain import pump
from neonrain.tokenharness.market import LABELS, LAUNCHES, SWAPS, TRANSFERS, VENUES
from scripts.checks import quoteusd, r2store

AGE = 604800  # R-045 (c): each launch is fetched to seven days after its creation
PAGE_LIMIT = 100
PAGE_TRIES = 3
LEFT_OUT = ("migration_not_after_create", "pool_event_no_venue")
LAUNCH_SCHEMA = {name: kind for name, kind in LAUNCHES.items() if name not in ("end", "end_kind")}
# R-049 (c): the insider set starts from the creator and the create transaction's buyers (its swaps' holders: the
# swaps whose (height, index // 1000) is the create's); not a TokenMarket frame, so stored beside them
CREATES = {"chain": pl.String, "launch_id": pl.String, "creator": pl.String, "height": pl.Int64,
           "transaction_index": pl.Int64}
SCHEMAS = {"launches": LAUNCH_SCHEMA, "venues": VENUES, "swaps": SWAPS, "transfers": TRANSFERS, "labels": LABELS,
           "creates": CREATES}
FILES = tuple(f"{name}.parquet" for name in SCHEMAS) + ("counts.json",)


class FetchError(Exception):
    """A window that cannot be fetched whole, or an index that cannot be read; the message says why."""


class Window(NamedTuple):
    """One fetched window: the frames by name, the counts and the extract's skipped reasons (inside the counts)."""
    frames: dict[str, pl.DataFrame]
    counts: dict


class Fetcher:
    """The calls of one run: a throttled client, the transactions read and a sleep for the retries."""

    def __init__(self, client: quoteusd.Client, sleep: Callable[[float], None]) -> None:
        self.client = client
        self.sleep = sleep
        self.transactions = 0

    def request(self, address: str, start: int, end: int, token: str | None) -> bytes:
        """The JSON-RPC body of one page of `address` over `[start, end)`."""
        options: dict = {
            "transactionDetails": "full", "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1,
            "limit": PAGE_LIMIT, "sortOrder": "asc",
            "filters": {"blockTime": {"gte": start, "lt": end}, "status": "succeeded"},
        }
        if token:
            options["paginationToken"] = token
        return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "getTransactionsForAddress",
                           "params": [address, options]}).encode()

    def page(self, address: str, start: int, end: int, token: str | None) -> tuple[list[dict], str | None]:
        """One page's rows and the next token (None on the last), retried PAGE_TRIES times; else FetchError."""
        body = self.request(address, start, end, token)
        for attempt in range(PAGE_TRIES):
            try:
                result = self.parsed(self.client.post(body))
                return result.get("data") or [], result.get("paginationToken") or None
            except (quoteusd.QuoteError, OSError) as error:
                if attempt == PAGE_TRIES - 1:
                    raise FetchError(f"{address} over [{start}, {end}): {error}") from error
                self.sleep(2.0 ** attempt)
        raise AssertionError("unreachable")

    @staticmethod
    def parsed(reply: bytes) -> dict:
        """The `result` object of a reply, else QuoteError."""
        try:
            decoded = json.loads(reply)
        except ValueError as error:
            raise quoteusd.QuoteError(f"not JSON: {reply[:200]!r}") from error
        if not isinstance(decoded, dict) or "error" in decoded or not isinstance(decoded.get("result"), dict):
            raise quoteusd.QuoteError(f"no result: {reply[:200]!r}")
        return decoded["result"]

    def pages(self, address: str, start: int, end: int) -> Iterator[list[dict]]:
        """The rows of `address` over `[start, end)` a page at a time, following the pagination token to the last."""
        token: str | None = None
        while True:
            data, token = self.page(address, start, end, token)
            self.transactions += len(data)
            yield data
            if not token:
                return

    def rows(self, address: str, start: int, end: int) -> list[dict]:
        """Every row of `address` over `[start, end)`, the pages joined."""
        return [row for page in self.pages(address, start, end) for row in page]


def creates(fetcher: Fetcher, start: int, end: int, skipped: Counter) -> list[tuple[pump.Create, int, dict]]:
    """The launches created in `[start, end)`: (create, its second, its `creates` row: the creator, the create
    transaction's fee payer, and the transaction's place), the first create of a mint only; a create row with no
    block time is counted `create_no_block_time` and left out."""
    found: dict[str, tuple[pump.Create, int, dict]] = {}
    for row in fetcher.rows(pump.MINT_AUTHORITY, start, end):
        create = pump.find_create(row)
        if create is None or create.mint in found:
            continue
        if row.get("blockTime") is None:
            skipped["create_no_block_time"] += 1
            continue
        creator = row["transaction"]["message"]["accountKeys"][0]
        info = {"chain": pump.CHAIN, "launch_id": create.mint,
                "creator": creator["pubkey"] if isinstance(creator, dict) else creator,
                "height": int(row["slot"]), "transaction_index": int(row["transactionIndex"])}
        found[create.mint] = (create, int(row["blockTime"]), info)
    return list(found.values())


def history(fetcher: Fetcher, mint: str, created: int) -> pump.Extract:
    """The mint's rows over `[created, created + AGE)`, extracted a page at a time (a launch of a hundred thousand
    transactions is never held whole: one of them took a fetch past 13 GB, J-105)."""
    stream = pump.LaunchStream()
    for page in fetcher.pages(mint, created, created + AGE):
        stream.feed(sorted(page, key=lambda r: (r["slot"], r.get("transactionIndex") or 0)))
    return stream.result()


def left_out_reason(extract: pump.Extract) -> str | None:
    """The reason a launch is left out whole (it migrated in its creation second), else None."""
    return next((reason for reason in LEFT_OUT if reason in extract.skipped), None)


def frame(name: str, rows: list[dict]) -> pl.DataFrame:
    """The rows as the frame `name` with TKH-03's columns and dtypes; swaps and transfers in key order (height, index)."""
    if name in ("swaps", "transfers"):
        rows = sorted(rows, key=lambda r: (r["height"], r["index"]))
    return pl.DataFrame(rows, schema=SCHEMAS[name])


def fetch_window(fetcher: Fetcher, start: int, end: int, clock: Callable[[], float]) -> Window:
    """One window's frames and counts (see the module docstring); FetchError when any page fails."""
    began = clock()
    requests = fetcher.client.requests
    transactions = fetcher.transactions
    skipped: Counter = Counter()
    left_out: Counter = Counter()
    kept: list[pump.Extract] = []
    made: list[dict] = []
    found = creates(fetcher, start, end, skipped)
    for create, created, info in found:
        try:
            extract = history(fetcher, create.mint, created)
        except ValueError as error:
            raise FetchError(f"{create.mint}: {error}") from error
        skipped.update(extract.skipped)
        reason = left_out_reason(extract)
        if reason is not None:
            left_out[reason] += 1
            continue
        extract.launches[0]["observed_until"] = created + AGE - 1
        kept.append(extract)
        made.append(info)
    merged = pump.merge(kept)
    frames = {name: frame(name, made if name == "creates" else getattr(merged, name)) for name in SCHEMAS}
    counts = {
        "launches_found": len(found), "launches_kept": len(kept), "left_out": dict(sorted(left_out.items())),
        "skipped": dict(sorted(skipped.items())), "requests": fetcher.client.requests - requests,
        "transactions": fetcher.transactions - transactions, "seconds": round(clock() - began, 3),
    }
    return Window(frames, counts)


def window_folder(out: Path, day_index: int) -> Path:
    """The window's folder under `out`."""
    return out / f"day_{day_index:03d}"


def write_window(folder: Path, window: Window) -> None:
    """The Parquet files and counts.json into `folder`, each written beside its target and moved into place."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in window.frames.items():
        target = folder / f"{name}.parquet"
        temp = target.with_name(target.name + ".tmp")
        data.write_parquet(temp)
        temp.replace(target)
    target = folder / "counts.json"
    temp = target.with_name(target.name + ".tmp")
    temp.write_text(json.dumps(window.counts, indent=1, sort_keys=True) + "\n")
    temp.replace(target)


def read_index(path: Path) -> dict[int, dict[str, str]]:
    """day_index -> {file: sha256} from `index.tsv`; empty if no file; a line that is not three fields is FetchError."""
    stored: dict[int, dict[str, str]] = {}
    if not path.exists():
        return stored
    for number, line in enumerate(path.read_text().splitlines(), 1):
        parts = line.split("\t")
        try:
            if len(parts) != 3:
                raise ValueError(line)
            stored.setdefault(int(parts[0]), {})[parts[1]] = r2store.check_hash(parts[2])
        except (ValueError, r2store.R2Error) as error:
            raise FetchError(f"{path} line {number} is not `day_index<TAB>file<TAB>sha256`") from error
    return stored


def is_stored(index: dict[int, dict[str, str]], day_index: int) -> bool:
    """All six files of the window are in the index."""
    return set(index.get(day_index, {})) >= set(FILES)


def store_window(transport: r2store.Transport, account: str, folder: Path, day_index: int, index_path: Path) -> list[str]:
    """Uploads the six files by SHA-256 and then appends their six lines to `index_path` in one write; an upload that
    fails raises R2Error with nothing appended. Returns the lines."""
    lines = []
    for name in FILES:
        digest, _ = r2store.put(transport, account, (folder / name).read_bytes())
        lines.append(f"{day_index}\t{name}\t{digest}")
    with index_path.open("a") as out:
        out.write("".join(line + "\n" for line in lines))
    return lines


def pick(spec: str, table: pl.DataFrame) -> list[int]:
    """The day_indexes a `--windows` value names: `all`, `even`, `odd` or a comma list; FetchError if one is unknown."""
    days = table["day_index"].to_list()
    if spec == "all":
        return days
    if spec in ("even", "odd"):
        return [d for d in days if (d % 2 == 0) == (spec == "even")]
    try:
        chosen = [int(part) for part in spec.split(",")]
    except ValueError as error:
        raise FetchError(f"--windows is all, even, odd or a comma list of day indexes, not {spec!r}") from error
    unknown = [d for d in chosen if d not in days]
    if unknown:
        raise FetchError(f"no such window: {unknown}")
    return chosen


def run(fetcher: Fetcher, table: pl.DataFrame, spec: str, out: Path, clock: Callable[[], float],
        store: tuple[r2store.Transport, str] | None = None, limit: int | None = None) -> list[tuple[int, str]]:
    """Fetches the windows `spec` names, in order, `limit` windows at most (a stored one is skipped, not counted).

    Returns (day_index, "fetched" | "skipped") per window handled. A window that fails raises FetchError: the earlier
    windows stay, this one wrote nothing to the index, and a rerun resumes at it."""
    index_path = out / "index.tsv"
    done: list[tuple[int, str]] = []
    fetched = 0
    for day_index in pick(spec, table):
        if store is not None and is_stored(read_index(index_path), day_index):
            done.append((day_index, "skipped"))
            continue
        if limit is not None and fetched >= limit:
            break
        row = table.filter(pl.col("day_index") == day_index).row(0, named=True)
        window = fetch_window(fetcher, row["start"], row["end"], clock)
        folder = window_folder(out, day_index)
        write_window(folder, window)
        if store is not None:
            try:
                store_window(store[0], store[1], folder, day_index, index_path)
            except r2store.R2Error as error:
                raise FetchError(f"window {day_index}: the store failed: {error}") from error
        fetched += 1
        done.append((day_index, "fetched"))
    return done
