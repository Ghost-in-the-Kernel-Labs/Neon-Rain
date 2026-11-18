"""The front end's logic (R-059, TODO "Later: the front end"): one token's view from the frames on disk, as plain data
the page draws. Pure but for reading parquet: no network, no clock, nothing written.

A view is cut at `as_of`: the trades at or before it are what was known then (the graph's solid line, the table, the
summary); the trades after it come back apart, as `after`, for the eye only. A check of a prediction against what
came after is a measurement through the frozen harness (HAR-09, R-051), never this page's arithmetic: the page has
no score. Before phase 15 there is no model, so `prediction` says so and gives no number.

Prices in USD (TODO's slice (ii)): a trade's USD price is its quote price times the last row of the quote's USD series
at or before its time, the rule the harness uses (`neonrain/chain/ends.py`, TKH-06), so a moment never reads a later
price. The series is the whole one when it is written, else its fetch's checkpoint so far (R-050's continuity check
applied, as the writer applies it); a trade whose last series row is older than `STALE` seconds has no USD price
(the series is not fetched there yet) and is counted, not drawn.

A launch fetched live (slice (iii), `frontlive`) is read from `<data>/live/<network>/<launch>/` only when the frames on
disk do not hold it, and is marked "live fetch, not in the universe" (and truncated when it is); `listing` gives the
live ones apart, after the frames'. A live launch whose record ends before create + 7 days is marked `window`:
"observed until <time>, window not complete" (R-059's fifth amendment (3)). This module and `frontlive` (with its
`frontlive_list` and `frontlive_refresh`) are the only readers of that folder (R-059 (3))."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import polars as pl

from scripts.checks import frontlive, quoteusd

STALE = 3_600  # seconds; a USD row older than this before a trade is no price for it (the series' grid is 300 s)
TRADES_SHOWN = 500  # the table's newest rows; the graph and summary read every trade


@dataclass(frozen=True)
class Network:
    """A network the page offers: its frames on disk (relative to the data folder) and the route that fetched them."""

    key: str
    name: str
    quote: str
    frames: str
    route: str
    series: str


NETWORKS: tuple[Network, ...] = (
    Network("solana", "Solana", "SOL", "universe", "public RPC and Helius (R-050)", "quote/solusd.parquet"),
    Network("avalanche", "Avalanche C-Chain", "AVAX", "avax/census", "Avalanche Data API and public RPC (R-056)",
            "avax/quote/avax_usd.parquet"),
)
LIVE_NOTE = "live fetch, not in the universe"
NO_MODEL = "No model yet: the network is phase 15 (R-009). The page shows the data; it predicts nothing."


class ViewError(Exception):
    """A request the page cannot answer: an unknown network, no frames, an unknown token; the message says which."""


class NotOnDisk(ViewError):
    """A token in neither the frames on disk nor the live cache: the page offers a count."""


def network(key: str) -> Network:
    """The network named `key`, else ViewError."""
    for found in NETWORKS:
        if found.key == key:
            return found
    raise ViewError(f"unknown network {key!r}; offered: {', '.join(n.key for n in NETWORKS)}")


def frame_files(data: Path, net: Network, name: str) -> list[Path]:
    """Every `<name>.parquet` one folder below the network's frames folder, in path order; ViewError when none."""
    found = sorted((data / net.frames).glob(f"*/{name}.parquet"))
    if not found:
        raise ViewError(f"no {name} frames under {data / net.frames}")
    return found


def live_files(data: Path, net: Network, name: str) -> list[Path]:
    """Every `<name>.parquet` of a whole live fetch (its RECORD written) of the network, in path order."""
    found = (data / frontlive.FOLDER / net.key).glob(f"*/{name}.parquet")
    return sorted(p for p in found if (p.parent / frontlive.RECORD).is_file())


def lookup(files: list[Path], net: Network, token: str) -> dict | None:
    """The launch whose id is `token` in the files (case ignored on Avalanche, whose ids are hex), else None."""
    wanted = token.strip()
    key = pl.col("launch_id").str.to_lowercase() if net.key == "avalanche" else pl.col("launch_id")
    wanted = wanted.lower() if net.key == "avalanche" else wanted
    rows = pl.scan_parquet(files).filter(key == wanted).collect() if files else pl.DataFrame()
    return rows.row(0, named=True) if rows.height else None


def find_token(data: Path, net: Network, token: str) -> tuple[dict, bool]:
    """(the launch whose id is `token`, whether it is a live fetch): the frames on disk first, then the live cache;
    NotOnDisk when neither holds it, ViewError when the network has neither."""
    live = live_files(data, net, "launches")
    try:
        found = lookup(frame_files(data, net, "launches"), net, token)
    except ViewError:
        if not live:
            raise
        found = None
    if found is not None:
        return found, False
    found = lookup(live, net, token)
    if found is None:
        raise NotOnDisk(f"no launch {token!r} on {net.name} in the frames on disk")
    return found, True


def token_swaps(data: Path, net: Network, launch_id: str, live: bool = False) -> pl.DataFrame:
    """The launch's swaps in place order (height, index), from the live cache when `live`."""
    files = live_files(data, net, "swaps") if live else frame_files(data, net, "swaps")
    return (pl.scan_parquet(files).filter(pl.col("launch_id") == launch_id).collect().sort("height", "index"))


def live_record(data: Path, net: Network, launch_id: str) -> dict:
    """A live launch's RECORD with the page's note."""
    folder = launch_id.lower() if net.key == "avalanche" else launch_id  # Solana's base58 is case-sensitive
    record = json.loads((data / frontlive.FOLDER / net.key / folder / frontlive.RECORD).read_text())
    return {**record, "note": LIVE_NOTE}


def priced(swaps: pl.DataFrame) -> pl.DataFrame:
    """The swaps that carry a price: both amounts positive; `price` is quote per token."""
    return (swaps.filter((pl.col("token_amount") > 0) & (pl.col("quote_amount") > 0))
            .with_columns((pl.col("quote_amount") / pl.col("token_amount")).alias("price")))


def summary(swaps: pl.DataFrame) -> dict:
    """Counts of the trades given: trades, buys, sells, distinct holders, quote volume, first and last time."""
    if swaps.height == 0:
        return {"trades": 0, "buys": 0, "sells": 0, "holders": 0, "volume": 0.0, "first": None, "last": None}
    return {
        "trades": swaps.height,
        "buys": swaps.filter(pl.col("side") == "buy").height,
        "sells": swaps.filter(pl.col("side") == "sell").height,
        "holders": swaps["holder_id"].n_unique(),
        "volume": float(swaps["quote_amount"].fill_null(0).sum()),
        "first": int(swaps["time"].min()),
        "last": int(swaps["time"].max()),
    }


def points(swaps: pl.DataFrame) -> list[list[float]]:
    """[time, price] of each priced swap, in place order."""
    return [[int(t), float(p)] for t, p in priced(swaps).select("time", "price").iter_rows()]


def usd_series(data: Path, net: Network) -> tuple[pl.DataFrame, str]:
    """(time, usd) of the network's quote series, ascending, and where it came from: "whole" (the written series),
    "checkpoint" (the fetch so far, continuity-checked) or "none" (an empty frame)."""
    whole = data / net.series
    if whole.is_file():
        return pl.read_parquet(whole).select("time", "usd").sort("time"), "whole"
    done = quoteusd.read_checkpoint(whole.with_name(whole.name + ".ckpt"))
    rows, _ = quoteusd.continuous(quoteusd.dedupe(row for row, _ in done.values() if row is not None))
    frame = pl.DataFrame({"time": [t for t, _ in rows], "usd": [u for _, u in rows]},
                         schema={"time": pl.Int64, "usd": pl.Float64})
    return frame, "checkpoint" if rows else "none"


def in_usd(swaps: pl.DataFrame, series: pl.DataFrame) -> pl.DataFrame:
    """The swaps, in their order, with `usd`: the last series row at or before each one's time, null when there is
    none or it is more than STALE seconds older."""
    order = swaps.with_row_index("_order")
    rows = series.rename({"time": "usd_time"}).sort("usd_time")
    joined = (order.sort("time").join_asof(rows, left_on="time", right_on="usd_time", strategy="backward")
              .sort("_order"))
    fresh = pl.col("time") - pl.col("usd_time") <= STALE
    return joined.with_columns(pl.when(fresh).then(pl.col("usd")).otherwise(None).alias("usd")).drop("_order", "usd_time")


def usd_points(swaps: pl.DataFrame) -> list[list[float]]:
    """[time, USD per token] of each priced swap with a USD price, in place order."""
    found = priced(swaps).filter(pl.col("usd").is_not_null())
    return [[int(t), float(p * u)] for t, p, u in found.select("time", "price", "usd").iter_rows()]


def usd_view(known: pl.DataFrame, later: pl.DataFrame, series: pl.DataFrame, source: str) -> dict:
    """The view's USD part: the two point lists, the known volume in USD, how many known trades have no USD price,
    and the series' source and span."""
    known, later = in_usd(known, series), in_usd(later, series)
    return {
        "known": usd_points(known),
        "after": usd_points(later),
        "volume": float((known["quote_amount"] * known["usd"]).fill_null(0).sum()),
        "uncovered": known.filter(pl.col("usd").is_null()).height,
        "series": {"source": source, "rows": series.height,
                   "first": int(series["time"].min()) if series.height else None,
                   "last": int(series["time"].max()) if series.height else None},
    }


def view(data: Path, key: str, token: str, as_of: int | None = None) -> dict:
    """The page's answer for one token: the launch, the graph's points and the table cut at `as_of` (None: every
    trade on disk), the points after it apart, the summary of what was known, and no prediction."""
    net = network(key)
    launch, live = find_token(data, net, token)
    swaps = token_swaps(data, net, launch["launch_id"], live)
    known = swaps if as_of is None else swaps.filter(pl.col("time") <= as_of)
    later = swaps.filter(pl.lit(False)) if as_of is None else swaps.filter(pl.col("time") > as_of)
    table = known.tail(TRADES_SHOWN).reverse().select("time", "side", "holder_id", "token_amount", "quote_amount")
    return {
        "network": {"key": net.key, "name": net.name, "quote": net.quote, "route": net.route},
        "launch": {k: launch[k] for k in ("launch_id", "created", "observed_until")},
        "as_of": as_of,
        "known": points(known),
        "after": points(later),
        "summary": summary(known),
        "after_trades": later.height,
        "trades": [list(row) for row in table.iter_rows()],
        "trades_shown": table.height,
        "usd": usd_view(known, later, *usd_series(data, net)),
        "prediction": {"available": False, "why": NO_MODEL},
        "live": live,
        "live_record": live_record(data, net, launch["launch_id"]) if live else None,
        "window": frontlive.window_note(int(launch["created"]), int(launch["observed_until"])) if live else None,
    }


def counted(launches: list[Path], swaps: list[Path], limit: int) -> list[dict]:
    """The launches with their trade counts, the most traded first, at most `limit`."""
    if not launches:
        return []
    counts = pl.scan_parquet(swaps).group_by("launch_id").agg(pl.len().alias("trades"))
    rows = (pl.scan_parquet(launches).select("launch_id", "created").join(counts, on="launch_id", how="left")
            .with_columns(pl.col("trades").fill_null(0))
            .sort(["trades", "launch_id"], descending=[True, False]).head(limit).collect())
    return rows.to_dicts()


def listing(data: Path, key: str, limit: int = 200) -> list[dict]:
    """The network's launches on disk with their trade counts, the most traded first, at most `limit`; then the live
    fetches apart (`live` true), at most `limit` more."""
    net = network(key)
    live = live_files(data, net, "launches")
    try:
        disk = counted(frame_files(data, net, "launches"), frame_files(data, net, "swaps"), limit)
    except ViewError:
        if not live:
            raise
        disk = []
    return [{**r, "live": False} for r in disk] + \
        [{**r, "live": True} for r in counted(live, live_files(data, net, "swaps"), limit)]
