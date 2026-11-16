"""Avalanche holders' histories (R-056 (2) (A); TODO 10.8 step 6), from the census's frames.

  1. `entries`: every address that buys in a launch of the census (swaps, side buy; an address a labels frame names
     left out), with its FIRST buy in that launch by place (height, index), as `historyfetch.sampled_wallets` reads
     Solana's but with every buyer kept and `holder_sampled` (R-045 (b)'s `sha256(seed:address) % 4 == 0`, Solana's
     seed) as a column.
  2. `rule`: R-056's holder rule from the census's own count: every holder when `PAGES` requests an entry stay under
     `ALL_LIMIT` Data API requests, else only the `holder_sampled` ones; `count` reports it before any history.
  3. `history`: the Data API's transactions of the wallet, newest first, to the block before its first buy, at most
     `PAGES` pages of 100 (the cap, 200, counting back from the first buy); rows at or after the first buy's second
     or before `t − L` (L = 183 days, R-043) dropped. `capped` when the cap came back and its oldest row is not
     before `t − L`; `history_from` is then that row's second, else `t − L` (historyfetch.py's).
  4. each entry is one line of `histories.jsonl` (the rows kept whole), appended when read; a rerun skips the
     entries there (a part line cut first). `wallets` writes the wallets frame (historyfetch's WALLETS and
     `holder_sampled`) from the checkpoint.
What a history's rows are decoded into (the wallet's own trades) is not done here: the rows are kept whole.
"""
import json
from pathlib import Path
from typing import NamedTuple

import polars as pl

from neonrain.chain.windows import holder_sampled
from scripts.checks import avaxclient, historyfetch

LOOKBACK = historyfetch.LOOKBACK
PAGES = historyfetch.PAGES
CAP = historyfetch.CAP
ALL_LIMIT = 40_000  # R-056 (2): every holder if their histories stay under about 40,000 Data API requests
WALLETS = {**historyfetch.WALLETS, "holder_sampled": pl.Boolean}


class Entry(NamedTuple):
    """A holder and its first buy in one launch."""
    wallet: str
    launch_id: str
    time: int
    height: int
    index: int
    sampled: bool


def entries(census: Path) -> list[Entry]:
    """Every buyer's first buy per launch over the census's batch folders, not labelled; in place order."""
    first: dict[tuple[str, str], Entry] = {}
    for folder in sorted(census.glob("batch_*")):
        swaps = pl.read_parquet(folder / "swaps.parquet")
        labelled = set(pl.read_parquet(folder / "labels.parquet")["address"].to_list())
        buys = swaps.filter(pl.col("side") == "buy").sort(["height", "index"])
        for who, launch, time, height, index in buys.select(
                "holder_id", "launch_id", "time", "height", "index").iter_rows():
            if who not in labelled and (who, launch) not in first:
                first[(who, launch)] = Entry(who, launch, time, height, index, holder_sampled(who))
    return sorted(first.values(), key=lambda e: (e.height, e.index, e.wallet))


def rule(found: list[Entry]) -> dict:
    """R-056's holder rule from the count: `all` when every entry's PAGES requests stay under ALL_LIMIT."""
    sampled = sum(e.sampled for e in found)
    requests = PAGES * len(found)
    return {"entries": len(found), "wallets": len({e.wallet for e in found}), "sampled": sampled,
            "requests_all": requests, "requests_sampled": PAGES * sampled,
            "rule": "all" if requests <= ALL_LIMIT else "sampled"}


def history(client: avaxclient.Client, entry: Entry) -> tuple[list[dict], bool, int]:
    """The entry's kept rows, newest first, `capped`, and `history_from` (the module docstring's step 3)."""
    params = {"endBlock": entry.height - 1, "sortOrder": "desc"}
    got = [r for page in client.pages(f"addresses/{entry.wallet}/transactions", params, PAGES) for r in page]
    start = entry.time - LOOKBACK

    def second(row: dict) -> int:
        return int(row["nativeTransaction"]["blockTimestamp"])
    kept = [r for r in got if start <= second(r) < entry.time]
    capped = len(got) >= CAP and min(map(second, got)) >= start
    return kept, capped, min(map(second, kept)) if capped and kept else start


def done_entries(path: Path) -> set[tuple[str, str]]:
    """The (wallet, launch) entries already whole in the checkpoint (a part line cut first)."""
    avaxclient.repair_tail(path)
    if not path.exists():
        return set()
    with path.open() as handle:
        return {(item["wallet"], item["launch_id"]) for item in map(json.loads, handle)}


def run(client: avaxclient.Client, found: list[Entry], chosen: str, out: Path, limit: int | None = None) -> dict:
    """Fetches the entries `chosen` ("all" or "sampled") names that are not yet in `out/histories.jsonl`, `limit`
    at most; returns this run's counts."""
    path = out / "histories.jsonl"
    done = done_entries(path)
    todo = [e for e in found if (chosen == "all" or e.sampled) and (e.wallet, e.launch_id) not in done]
    fetched = capped_count = 0
    with path.open("a") as handle:
        for entry in todo[:limit]:
            rows, capped, reach = history(client, entry)
            line = {"wallet": entry.wallet, "launch_id": entry.launch_id, "first_buy_time": entry.time,
                    "height": entry.height, "index": entry.index, "holder_sampled": entry.sampled,
                    "history_from": reach, "capped": capped, "rows": rows}
            handle.write(json.dumps(line) + "\n")
            handle.flush()
            fetched += 1
            capped_count += capped
    return {"todo": len(todo), "fetched": fetched, "capped": capped_count, "done": len(done) + fetched}


def wallets(out: Path) -> pl.DataFrame:
    """The wallets frame from the checkpoint (WALLETS' columns), written to `out/wallets.parquet`."""
    path = out / "histories.jsonl"
    rows = []
    with path.open() as handle:
        for item in map(json.loads, handle):
            rows.append({"wallet": item["wallet"], "launch_id": item["launch_id"],
                         "first_buy_time": item["first_buy_time"], "history_from": item["history_from"],
                         "capped": item["capped"], "rows": len(item["rows"]), "holder_sampled": item["holder_sampled"]})
    frame = pl.DataFrame(rows, schema=WALLETS)
    frame.write_parquet(out / "wallets.parquet")
    return frame
