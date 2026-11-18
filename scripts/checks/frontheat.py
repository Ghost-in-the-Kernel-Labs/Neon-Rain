"""The front end's holders' cost-basis heatmap (slice (vii), R-059): for one launch, time across, price per token down on
log-spaced bins, each cell the share of the known-basis held supply whose holder's average cost (`avg_cost`,
`neonrain/actors/costbasis.py`) falls in that bin at that time; the price line over it; per column the unknown-basis
share, which the picture cannot price. A picture of the data: it predicts nothing (R-059; no model before phase 15).

Time runs from the launch's create to its observed_until, or to `as_of` when that is earlier. Column j shows every
holder's state at its end second (TKH-01: the holder's last event with time <= it), so no column reads a later trade;
the positions are worked out once over the whole launch (a row is the state just after its event and reads no later
one), and the price axis spans the priced trades up to the last column only, so it never shows a later high or low.
Labelled addresses (pools, the launchpad) are not positions (costbasis). Quote units, or USD: every amount priced by
the quote's USD series at its own time (`frontend.in_usd`, the chart's rule), which needs a USD price for every buy
up to the end; else USD is refused and the count of unpriced buys said. Pure but for reading parquet: no network,
no clock, nothing written; the positions of a launch are kept in memory only (`CACHE`). Beside the map, `column` is the
profit column at the last trade by the end (`frontcolumn.py`, slice (ix)), from the same cached positions and axis;
`exits` the past exits of that moment's known-basis holders, read from the exit index only (`frontexits.py`, slice (x)).
"""
from __future__ import annotations

import math
from pathlib import Path

import polars as pl

from neonrain.actors import costbasis
from scripts.checks import frontcolumn, frontend, frontexits

COLUMNS = 120  # time columns; measured (J-149): the most traded census launch in about 0.2 s
BINS = 60  # log-spaced price bins
SINGLE_PRICE_SPAN = 2.0  # one price only: the axis is that price / 2 to x 2
CACHE_MAX = 32  # launches whose positions are kept in memory
CACHE: dict[tuple, pl.DataFrame] = {}
NOTE = ("A picture of the data on disk: where holders' average entry prices sit against the price. It describes "
        "past trades, is not a score and predicts nothing (R-059: no model before phase 15).")
WINDOW = ("The window is the launch's first 7 days as fetched (its create to observed_until, or to the moment chosen): "
          "the holders shown are those of that window, not today's holders.")
CONVENTION = ("Cost is the average-cost method (neonrain/actors/costbasis.py): a holder's avg_cost is what its decoded "
              "buys cost over the tokens they bought, less what it sold at that average. Tokens that reached a holder "
              "other than by a decoded swap (a transfer in, a mint) are unknown basis: never priced at zero, never "
              "spread over the cells; their share of held supply is the strip above the map. Pool, router and "
              "launchpad addresses (labelled) are not holders and are listed apart.")


def launch_frame(files: list[Path], launch_id: str) -> pl.DataFrame:
    """The rows of one launch in the files."""
    return pl.scan_parquet(files).filter(pl.col("launch_id") == launch_id).collect()


def frames(data: Path, net: frontend.Network, launch_id: str, live: bool) -> tuple[pl.DataFrame, ...]:
    """(swaps, transfers, labels) of the launch: from the live cache when `live`; the labels are every labelled
    address of the network on disk (the launchpad is shared across launches), the live folders' too."""
    pick = (lambda name: frontend.live_files(data, net, name)) if live else \
        (lambda name: frontend.frame_files(data, net, name))
    labels = [*sorted((data / net.frames).glob("*/labels.parquet")), *frontend.live_files(data, net, "labels")]
    known_labels = pl.read_parquet(labels).select("chain", "address", "class").unique() if labels else \
        pl.DataFrame(schema={"chain": pl.String, "address": pl.String, "class": pl.String})
    return launch_frame(pick("swaps"), launch_id), launch_frame(pick("transfers"), launch_id), known_labels


def cached_positions(key: tuple, swaps: pl.DataFrame, transfers: pl.DataFrame, labels: pl.DataFrame) -> pl.DataFrame:
    """costbasis.positions, kept in memory under `key` (the oldest dropped past CACHE_MAX); never on disk."""
    if key not in CACHE:
        if len(CACHE) >= CACHE_MAX:
            CACHE.pop(next(iter(CACHE)))
        CACHE[key] = costbasis.positions(swaps, transfers, labels)
    return CACHE[key]


def column_times(start: int, end: int, columns: int) -> list[int]:
    """The end second of each column, ascending, the last `end`; fewer columns when the span has fewer seconds."""
    count = max(1, min(columns, end - start))
    return [start + ((j + 1) * (end - start)) // count for j in range(count)]


def edges(prices: list[float], bins: int) -> list[float]:
    """`bins + 1` log-spaced bin edges over the prices' range (a single price: SINGLE_PRICE_SPAN either side)."""
    low, high = min(prices), max(prices)
    if high <= low:
        low, high = low / SINGLE_PRICE_SPAN, high * SINGLE_PRICE_SPAN
    a, b = math.log10(low), math.log10(high)
    return [10 ** (a + (b - a) * i / bins) for i in range(bins + 1)]


def states(held: pl.DataFrame, times: list[int]) -> pl.DataFrame:
    """`costbasis.position_at(held, t)` for every column end t at once, as one frame with the column's number `col`:
    each holder's row after its last event with time <= t (TKH-01); a holder with no event by t is absent."""
    last = held.sort([*costbasis.HOLDER, *costbasis.PLACE]).group_by(
        [*costbasis.HOLDER, "time"], maintain_order=True).last()
    grid = pl.DataFrame({"col": range(len(times)), "t": times}, schema={"col": pl.Int64, "t": pl.Int64})
    pairs = last.select(costbasis.HOLDER).unique().join(grid, how="cross").sort("t")
    joined = pairs.join_asof(last.sort("time"), left_on="t", right_on="time", by=costbasis.HOLDER,
                             strategy="backward", check_sortedness=False)
    return joined.filter(pl.col("time").is_not_null()).drop("t")


def grid(state: pl.DataFrame, cuts: list[float], prices: list[float | None]) -> list[dict]:
    """The columns from the holders' states (`states`): per column the bin shares of the known-basis supply, that
    supply, the unknown-basis share (`costbasis.unknown_basis_share`, null when nothing is held), and the known share
    bought above the column's last price (underwater, null with no price or no known supply)."""
    bins = len(cuts) - 1
    based = state.filter(pl.col("avg_cost").is_not_null() & (pl.col("known_qty") > 0)).with_columns(
        frontcolumn.bin_index(cuts).alias("bin"))
    cells = {(c, k): q for c, k, q in based.group_by("col", "bin").agg(pl.col("known_qty").sum()).iter_rows()}
    parts = state.partition_by("col", as_dict=True)
    found = []
    for col, price in enumerate(prices):
        part = parts.get((col,), state.clear())
        mine = part.filter(pl.col("avg_cost").is_not_null() & (pl.col("known_qty") > 0))
        supply = float(mine["known_qty"].sum())
        above = float(mine.filter(pl.col("avg_cost") > price)["known_qty"].sum()) if price is not None else 0.0
        unknown = costbasis.unknown_basis_share(part)
        found.append({"cells": [round(cells.get((col, k), 0.0) / supply, 5) if supply > 0 else 0.0
                                for k in range(bins)],
                      "known_supply": supply, "unknown": None if math.isnan(unknown) else unknown,
                      "underwater": above / supply if supply > 0 and price is not None else None})
    return found


def last_price(points: list[list[float]], t: int) -> float | None:
    """The price of the last priced trade at or before second t, None before the first."""
    found = None
    for when, price in points:
        if when > t:
            break
        found = price
    return found


def in_units(swaps: pl.DataFrame, data: Path, net: frontend.Network, usd: bool, end: int) -> tuple[pl.DataFrame, int]:
    """(the swaps with `quote_amount` in the chosen units, the count of buys at or before `end` with no USD price);
    in quote units the swaps as they are. In USD a sell with no price keeps 0 proceeds: they never enter avg_cost."""
    if not usd:
        return swaps, 0
    priced = frontend.in_usd(swaps, frontend.usd_series(data, net)[0])
    missing = priced.filter(pl.col("usd").is_null() & (pl.col("side") == "buy") & (pl.col("time") <= end)).height
    value = (pl.col("quote_amount") * pl.col("usd")).fill_null(0.0)
    return priced.with_columns(value.alias("quote_amount")).drop("usd"), missing


def marked(swaps: pl.DataFrame, transfers: pl.DataFrame, labels: pl.DataFrame, end: int) -> list[dict]:
    """The labelled addresses (pools, the launchpad, routers) that traded or moved this launch's tokens up to `end`,
    with their class, sorted by address: shown apart, never as holders."""
    seen = {*swaps.filter(pl.col("time") <= end)["holder_id"].to_list()}
    for src, dst in transfers.filter(pl.col("time") <= end).select("from_id", "to_id").iter_rows():
        seen.update((src, dst))
    classes = dict(labels.select("address", "class").iter_rows())
    return [{"address": a, "class": classes[a]} for a in sorted(x for x in seen if x in classes)]


def header(net: frontend.Network, launch: dict, as_of: int | None, usd: bool, live: bool) -> dict:
    """The answer's fixed part: what is drawn and how to read it."""
    return {"network": {"key": net.key, "name": net.name, "quote": net.quote},
            "launch": {k: launch[k] for k in ("launch_id", "created", "observed_until")}, "as_of": as_of,
            "units": "USD" if usd else net.quote, "live": live, "note": NOTE, "window": WINDOW,
            "convention": CONVENTION, "prediction": frontend.NO_MODEL, "empty": None, "times": [], "edges": [],
            "price": [], "columns": [], "labelled": [], "column": None,
            "forecast": frontcolumn.FORECAST, "exits": None}


def heatmap(data: Path, key: str, token: str, as_of: int | None = None, usd: bool = False) -> dict:
    """The heatmap of one launch cut at `as_of` (None: to observed_until); `empty` says why nothing is drawn."""
    net = frontend.network(key)
    launch, live = frontend.find_token(data, net, token)
    out = header(net, launch, as_of, usd, live)
    start, end = int(launch["created"]), int(launch["observed_until"])
    end = end if as_of is None else min(end, as_of)
    if end < start:
        return {**out, "empty": "the moment is before the launch's create"}
    swaps, transfers, labels = frames(data, net, launch["launch_id"], live)
    swaps, missing = in_units(swaps, data, net, usd, end)
    if missing:
        return {**out, "empty": f"{missing} buy(s) up to the end have no USD price yet: USD is refused, use {net.quote}"}
    points = frontend.points(swaps.filter(pl.col("time") <= end).sort("time", "height", "index"))
    if not points:
        return {**out, "empty": "no priced trade up to the end"}
    cache_key = (str(data), net.key, launch["launch_id"], live, usd, swaps.height, transfers.height)
    held = cached_positions(cache_key, swaps, transfers, labels)  # causal: a row reads no later event (costbasis)
    cuts, times = edges([p for _, p in points], BINS), column_times(start, end, COLUMNS)
    found = grid(states(held, times), cuts, [last_price(points, t) for t in times])
    return {**out, "times": times, "edges": cuts, "price": points, "columns": found,
            "column": frontcolumn.column(held, points, cuts, end), "labelled": marked(swaps, transfers, labels, end),
            "exits": frontexits.panel(data, net.key, launch["launch_id"], live, held, points, end)}
