"""The holders' histories (TODO 10.2/10.4, R-043, R-045 b): each sampled holder's own pump.fun trades before its entry.

For one holder window (R-045 (b) as amended 2026-11-18: every window) whose launches `scripts/checks/launchfetch.py` has stored:
  1. `sampled_wallets`: every address that buys in a launch of the window (swaps, side buy; an address the labels
     frame names is left out) with `holder_sampled(address)` true, with its FIRST buy in that launch by place
     (height, index);
  2. `history`: Helius `getTransactionsForAddress` on the wallet, newest first, succeeded only, `blockTime` in
     `[t - L, t)` with `t` the first buy's second (strictly before the entry: what is known before t) and L = 183 days
     (R-043), full jsonParsed rows, two pages of 100 at most. The cap counts back from the entry, never from today. A
     wallet with 200 rows is `capped`; its `history_from` is then its oldest row's second, else `t - L`;
  3. `own_trades`: the wallet's own pump.fun trades in those rows: on the curve (pump's TradeEvent whose `user` is the
     wallet) and on a PumpSwap pool (BuyEvent or SellEvent whose `user` is the wallet), each paired to the mint's token
     transfer to or from the wallet, which gives the mint, the exact token amount and the place (`index` is the
     transaction's `transactionIndex` * 1000 + the transfer's place, as `neonrain.chain.pump`). `quote_amount` is the
     event's SOL as `pump` reads it. A trade with no such transfer, an ambiguous pool mint or a place of 1000 or
     later is counted in `skipped`, never guessed.

Where `user` sits (checked on real data, see the report of 10.2): TradeEvent bytes 57 to 89 (after the `is_buy`
byte); Buy/SellEvent bytes 152 to 184 (after the fourteen u64 and the pool). `neonrain.chain.tx.Event` does not carry
it, so each `Program data:` line is decoded by `tx.decode_events` alone and the user read beside it. A PumpSwap
event is any pool's, so a pool trade of a token pump.fun did not launch is not told apart here (its mint's name
usually ends in `pump`, which is not a rule): `own_trades` keeps it and the report counts them.

Frames per window (a folder outside the repository, `launchfetch.window_folder`): `wallets` (wallet, launch_id: the
entry launch, first_buy_time, history_from, capped, rows) and `wallet_trades` (wallet, launch_id: the mint traded,
time, height, index, side, token_amount, quote_amount, venue_kind), `counts.json`. `--store` uploads the three files
by SHA-256 and appends `day_index<TAB>file<TAB>sha256` to `index.tsv` only when all three are stored. A page that
fails after the retries fails the window whole (nothing written). The clock and sleep are arguments (MOD-05).
"""
import base64
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import polars as pl

from neonrain.chain import pump, tx
from neonrain.chain.windows import holder_sampled
from scripts.checks import launchfetch, r2store

LOOKBACK = 183 * 86400  # R-043: the holder lookback L
PAGES = 2
CAP = PAGES * launchfetch.PAGE_LIMIT  # R-045 (b): at most 200 transactions
CURVE_USER = 57  # TradeEvent: discriminator 8, mint 32, sol 8, tokens 8, is_buy 1, then the user
POOL_USER = 152  # Buy/SellEvent: discriminator 8, fourteen u64, the pool 32, then the user
FILES = ("wallets.parquet", "wallet_trades.parquet", "counts.json")
WALLET_CACHE = ".wallets"  # a window's sampled wallets, kept one file each as they land (J-168)
WALLETS = {"wallet": pl.String, "launch_id": pl.String, "first_buy_time": pl.Int64, "history_from": pl.Int64,
           "capped": pl.Boolean, "rows": pl.Int64}
# entry_launch_id: the sampled launch whose first buy the history counts back from; a wallet sampled in two launches
# has two histories, each relative to its own entry (R-045 (b)), so its trades appear once per entry
TRADES = {"wallet": pl.String, "entry_launch_id": pl.String, "launch_id": pl.String, "time": pl.Int64, "height": pl.Int64, "index": pl.Int64,
          "side": pl.String, "token_amount": pl.Float64, "quote_amount": pl.Float64, "venue_kind": pl.String}


class HistoryError(launchfetch.FetchError):
    """A window that cannot be read or fetched whole; the message says why."""


class Wallet(NamedTuple):
    """A sampled holder and its first buy in one launch of the window."""
    wallet: str
    launch_id: str
    time: int
    height: int
    index: int


class Fetched(NamedTuple):
    """One window: the frames by name and the counts."""
    frames: dict[str, pl.DataFrame]
    counts: dict


class HistoryFetcher(launchfetch.Fetcher):
    """`launchfetch.Fetcher` asking newest first: its paging, throttle and retries, the sort order the only change."""

    def request(self, address: str, start: int, end: int, token: str | None) -> bytes:
        body = json.loads(super().request(address, start, end, token))
        body["params"][1]["sortOrder"] = "desc"
        return json.dumps(body).encode()


def sampled_wallets(folder: Path) -> list[Wallet]:
    """The window's sampled buyers: (wallet, launch_id, first buy's time, height, index) for every address that buys
    in a launch of the window, not labelled, with `holder_sampled` true; its first buy there by (height, index).
    In the order of those places, then the address."""
    try:
        swaps = pl.read_parquet(folder / "swaps.parquet")
        labelled = set(pl.read_parquet(folder / "labels.parquet")["address"].to_list())
    except (OSError, pl.exceptions.PolarsError) as error:
        raise HistoryError(f"{folder}: cannot read swaps and labels: {error}") from error
    first: dict[tuple[str, str], Wallet] = {}
    buys = swaps.filter(pl.col("side") == "buy").sort(["height", "index"])
    for who, launch, time, height, index in buys.select(
            "holder_id", "launch_id", "time", "height", "index").iter_rows():
        if who not in labelled and (who, launch) not in first and holder_sampled(who):
            first[(who, launch)] = Wallet(who, launch, time, height, index)
    return sorted(first.values(), key=lambda w: (w.height, w.index, w.wallet))


def history(fetcher: launchfetch.Fetcher, wallet: str, first_buy_time: int) -> tuple[list[dict], bool]:
    """The wallet's rows in `[first_buy_time - L, first_buy_time)`, newest first, at most CAP (two pages), and
    whether CAP came back (`capped`). A row outside the interval, were the server to send one, is dropped."""
    start = first_buy_time - LOOKBACK
    rows: list[dict] = []
    token: str | None = None
    for _ in range(PAGES):
        data, token = fetcher.page(wallet, start, first_buy_time, token)
        rows += data
        fetcher.transactions += len(data)
        if not token:
            break
    capped = len(rows) >= CAP
    return [r for r in rows if r.get("blockTime") is not None and start <= r["blockTime"] < first_buy_time], capped


def history_from(rows: list[dict], capped: bool, first_buy_time: int) -> int:
    """Where the history reaches back: the oldest row's second when capped, else `first_buy_time - L`."""
    return min(r["blockTime"] for r in rows) if capped and rows else first_buy_time - LOOKBACK


def user_events(row: dict) -> list[tuple[tx.Event, str]]:
    """The trade events of the transaction in order, each with its `user` (bytes 57 of a TradeEvent, 152 of a Buy/
    SellEvent); an event too short to carry one is left out."""
    out: list[tuple[tx.Event, str]] = []
    for line in tx.logs(row):
        if not line.startswith("Program data: "):
            continue
        found = tx.decode_events({"meta": {"logMessages": [line]}}, Counter())
        if len(found) != 1:
            continue
        raw = base64.b64decode(line[14:])
        at = CURVE_USER if found[0].venue == "curve" else POOL_USER
        if len(raw) >= at + 32:
            out.append((found[0], tx.b58encode(raw[at:at + 32])))
    return out


def own_trades(rows: list[dict], wallet: str, skipped: Counter | None = None) -> list[dict]:
    """The wallet's own trades in `rows` (see the module docstring), in the rows' order; what cannot be placed is
    counted in `skipped` by reason: trade_without_transfer, pool_mint_ambiguous, too_many_events."""
    skipped = Counter() if skipped is None else skipped
    out: list[dict] = []
    for row in rows:
        if row["meta"].get("err") is not None or row.get("blockTime") is None or row.get("transactionIndex") is None:
            continue
        mine = [(e, u) for e, u in user_events(row) if u == wallet]
        if not mine:
            continue
        acc = tx.Accounts(row)
        held = sorted({m for a, m in acc.mint.items() if acc.owner.get(a) == wallet and m != pump.WSOL})
        ops: dict[str, list[tx.Op]] = {}
        used: set[tuple[str, int]] = set()
        for event, _ in mine:
            mints = [event.key] if event.venue == "curve" else held
            found: list[tuple[str, tx.Op]] = []
            for mint in mints:
                ops.setdefault(mint, tx.token_ops(row, mint, Counter()))
                op = next((o for o in ops[mint] if (mint, o.pos) not in used and o.raw == event.tokens
                           and (o.to_owner if event.buy else o.from_owner) == wallet), None)
                if op is not None:
                    found.append((mint, op))
            if len(found) != 1:
                skipped["pool_mint_ambiguous" if found else "trade_without_transfer"] += 1
                continue
            mint, op = found[0]
            if op.pos >= pump.MAX_EVENTS:
                skipped["too_many_events"] += 1
                continue
            used.add((mint, op.pos))
            out.append({"wallet": wallet, "launch_id": mint, "time": row["blockTime"], "height": row["slot"],
                        "index": row["transactionIndex"] * 1000 + op.pos, "side": "buy" if event.buy else "sell",
                        "token_amount": op.amount, "quote_amount": event.quote / 10 ** pump.SOL_DECIMALS,
                        "venue_kind": event.venue})
    return out


def cached_history(fetcher: launchfetch.Fetcher, entry: Wallet, cache: Path | None) -> tuple[list[dict], bool]:
    """`history` of one sampled wallet, kept in `cache` as it lands (J-168): a free plan's budget runs out inside a
    window, so a window is resumed wallet by wallet. A kept wallet costs no request; its rows count as transactions."""
    if cache is None:
        return history(fetcher, entry.wallet, entry.time)
    path = cache / f"{entry.wallet}_{entry.launch_id}_{entry.time}.json"
    if path.is_file():
        kept = json.loads(path.read_text())
        fetcher.transactions += kept["returned"]
        return kept["rows"], kept["capped"]
    before = fetcher.transactions
    rows, capped = history(fetcher, entry.wallet, entry.time)
    cache.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps({"rows": rows, "capped": capped, "returned": fetcher.transactions - before}))
    temp.replace(path)
    return rows, capped


def fetch_wallets(fetcher: launchfetch.Fetcher, wallets: list[Wallet], clock: Callable[[], float],
                  limit: int | None = None, cache: Path | None = None) -> Fetched:
    """The frames and counts of the first `limit` wallets (all when None) of a window, each wallet's history kept in
    `cache` (when given) as it lands."""
    began = clock()
    requests, transactions = fetcher.client.requests, fetcher.transactions
    skipped: Counter = Counter()
    kept: list[dict] = []
    trades: list[dict] = []
    for entry in wallets[:limit]:
        rows, capped = cached_history(fetcher, entry, cache)
        kept.append({"wallet": entry.wallet, "launch_id": entry.launch_id, "first_buy_time": entry.time,
                     "history_from": history_from(rows, capped, entry.time), "capped": capped, "rows": len(rows)})
        trades += [{**trade, "entry_launch_id": entry.launch_id} for trade in own_trades(rows, entry.wallet, skipped)]
    counts = {"wallets_in_window": len(wallets), "limit_wallets": limit, "wallets": len(kept),
              "capped": sum(w["capped"] for w in kept), "rows": sum(w["rows"] for w in kept), "trades": len(trades),
              "skipped": dict(sorted(skipped.items())), "requests": fetcher.client.requests - requests,
              "transactions": fetcher.transactions - transactions, "seconds": round(clock() - began, 3)}
    frames = {"wallets": pl.DataFrame(kept, schema=WALLETS), "wallet_trades": pl.DataFrame(trades, schema=TRADES)}
    return Fetched(frames, counts)


def write_window(folder: Path, window: Fetched) -> None:
    """The two Parquet files and counts.json into `folder`, each written beside its target and moved into place."""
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


def is_stored(index: dict[int, dict[str, str]], day_index: int) -> bool:
    """All three files of the window are in the index."""
    return set(index.get(day_index, {})) >= set(FILES)


def is_done(folder: Path) -> bool:
    """The window's folder holds a whole run: counts.json is there and was not cut by `--limit-wallets`."""
    try:
        return json.loads((folder / "counts.json").read_text()).get("limit_wallets") is None
    except (OSError, ValueError):
        return False


def store_window(transport: r2store.Transport, account: str, folder: Path, day_index: int, index_path: Path) -> list[str]:
    """Uploads the three files by SHA-256 and then appends their lines to `index_path` in one write; an upload that
    fails raises R2Error with nothing appended. Returns the lines."""
    lines = []
    for name in FILES:
        digest, _ = r2store.put(transport, account, (folder / name).read_bytes())
        lines.append(f"{day_index}\t{name}\t{digest}")
    with index_path.open("a") as out:
        out.write("".join(line + "\n" for line in lines))
    return lines


def run(fetcher: launchfetch.Fetcher, table: pl.DataFrame, universe: Path, out: Path, clock: Callable[[], float],
        store: tuple[r2store.Transport, str] | None = None, limit_wallets: int | None = None) -> list[tuple[int, str]]:
    """Fetches the histories of every holder window of `table` (its `holder_window` rows), in order. A window
    already whole (in the index with a store, else counts.json without a cut) is skipped; a window whose universe
    folder is missing is HistoryError. Returns (day_index, "fetched" | "skipped") per window."""
    index_path = out / "index.tsv"
    done: list[tuple[int, str]] = []
    for day_index in table.filter(pl.col("holder_window"))["day_index"].to_list():
        folder = launchfetch.window_folder(out, day_index)
        whole = is_stored(launchfetch.read_index(index_path), day_index) if store is not None else is_done(folder)
        if whole:
            done.append((day_index, "skipped"))
            continue
        source = launchfetch.window_folder(universe, day_index)
        if not (source / "swaps.parquet").exists():
            raise HistoryError(f"window {day_index}: no swaps.parquet in {source}")
        cache = folder / WALLET_CACHE
        window = fetch_wallets(fetcher, sampled_wallets(source), clock, limit_wallets, cache)
        write_window(folder, window)
        if store is not None:
            try:
                store_window(store[0], store[1], folder, day_index, index_path)
            except r2store.R2Error as error:
                raise HistoryError(f"window {day_index}: the store failed: {error}") from error
        for kept in cache.glob("*.json"):
            kept.unlink()  # the window is whole: its wallets' kept rows are in its frames
        if cache.is_dir():
            cache.rmdir()
        done.append((day_index, "fetched"))
    return done
