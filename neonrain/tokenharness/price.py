"""The price path of a launch (docs/TOKENHARNESS.md, TKH-06): per venue, from qualifying swaps, in USD.

A swap's price is its execution price (quote over token amount) times its venue's quote asset in USD at the swap's
second; it qualifies when its venue is the one active then and its USD value is at least `q_min`. The path `P(s)` is
the last qualifying price at or before second s (the last by key within its second), and from a launch's end the
death price: 0 for a rug, the last price for a dead launch. Pure functions of their arguments.
"""
from bisect import bisect_right
from typing import NamedTuple

import polars as pl

from neonrain.tokenharness.market import TokenMarket

Q_MIN = 20.0  # USD; a swap worth less is dust and makes no price (TKH-06, in the config hash)


class Venue(NamedTuple):
    """One venue of a launch, in order: its start, id and quote asset."""

    start: int
    venue_id: str
    quote_asset: str


class Trade(NamedTuple):
    """One swap of a launch with its USD price (None when its quote asset has no USD price then) and whether it
    qualifies to make the price (TKH-06)."""

    time: int
    height: int
    index: int
    holder_id: str
    side: str
    token_amount: float
    quote_amount: float
    venue_id: str
    price: float | None
    qualifies: bool


class Launch(NamedTuple):
    """One launch as the targets read it: its row, its venues in order, its swaps in place order with their prices."""

    chain: str
    launch_id: str
    created: int
    end: int | None
    end_kind: str
    observed_until: int
    venues: list[Venue]
    trades: list[Trade]


class UsdSeries(NamedTuple):
    """Each quote asset's USD rows: times strictly ascending and their prices."""

    times: dict[str, list[int]]
    usd: dict[str, list[float]]


def usd_series(quote_usd: pl.DataFrame) -> UsdSeries:
    """The quote_usd frame by asset, each sorted by time (the frame is sorted by time alone: rows are filed by asset)."""
    times: dict[str, list[int]] = {}
    usd: dict[str, list[float]] = {}
    for asset, time, value in quote_usd.sort("time").iter_rows():
        times.setdefault(asset, []).append(time)
        usd.setdefault(asset, []).append(value)
    return UsdSeries(times, usd)


# Decision: TKH-03 (an asset's USD price at second s is its last row with time ≤ s, undefined before the first)
def usd_at(series: UsdSeries, asset: str, s: int) -> float | None:
    """The USD price of `asset` at second s, or None."""
    position = bisect_right(series.times.get(asset, []), s) - 1
    return series.usd[asset][position] if position >= 0 else None


def active(venues: list[Venue], s: int) -> Venue | None:
    """The venue active at second s: venue n from its start to the next one's start, exclusive (TKH-06)."""
    position = bisect_right([venue.start for venue in venues], s) - 1
    return venues[position] if position >= 0 else None


def active_usd(launch: Launch, series: UsdSeries, s: int) -> float | None:
    """The USD price at second s of the active venue's quote asset (TKH-07's `dropped_no_quote`), or None."""
    venue = active(launch.venues, s)
    return None if venue is None else usd_at(series, venue.quote_asset, s)


# Decision: TKH-06 (price = quote/token × USD at the swap's time; qualifying = on the active venue and ≥ q_min USD)
def trade(row: tuple, venues: list[Venue], series: UsdSeries, q_min: float) -> Trade:
    """One swap row (time, height, index, holder_id, side, token_amount, quote_amount, venue_id) priced."""
    time, _, _, _, _, token_amount, quote_amount, venue_id = row
    own = next(venue for venue in venues if venue.venue_id == venue_id)
    usd = usd_at(series, own.quote_asset, time)
    price = None if usd is None else quote_amount / token_amount * usd
    now = active(venues, time)
    qualifies = usd is not None and now is not None and now.venue_id == venue_id and quote_amount * usd >= q_min
    return Trade(*row, price, qualifies)


def launch_of(row: dict, venues: pl.DataFrame, swaps: pl.DataFrame, series: UsdSeries, q_min: float) -> Launch:
    """One launch from its launches row and its own venues and swaps, in place order (height, index: a checked
    market's time never decreases along it, TKH-03)."""
    own = [Venue(*v) for v in venues.sort("order").select("start", "venue_id", "quote_asset").iter_rows()]
    columns = ["time", "height", "index", "holder_id", "side", "token_amount", "quote_amount", "venue_id"]
    ordered = swaps.sort("height", "index").select(columns).iter_rows()
    trades = [trade(swap, own, series, q_min) for swap in ordered]
    return Launch(row["chain"], row["launch_id"], row["created"], row["end"], row["end_kind"], row["observed_until"],
                  own, trades)


def by_launch(frame: pl.DataFrame) -> dict[tuple[str, str], pl.DataFrame]:
    """A frame's rows by (chain, launch_id)."""
    return frame.partition_by(["chain", "launch_id"], as_dict=True)  # type: ignore[return-value]


def launches(market: TokenMarket, q_min: float = Q_MIN) -> list[Launch]:
    """Every launch of a checked market, sorted by (chain, launch_id), with its venues and priced swaps."""
    series = usd_series(market.quote_usd)
    venues, swaps = by_launch(market.venues), by_launch(market.swaps)
    empty = market.swaps.clear()
    out = []
    for row in market.launches.sort("chain", "launch_id").iter_rows(named=True):
        key = (row["chain"], row["launch_id"])
        out.append(launch_of(row, venues[key], swaps.get(key, empty), series, q_min))
    return out


def qualifying(launch: Launch) -> tuple[list[int], list[float]]:
    """The qualifying trades' times and prices, in place order."""
    kept = [trade for trade in launch.trades if trade.qualifies]
    return [trade.time for trade in kept], [trade.price for trade in kept]  # type: ignore[misc]


def last_print(times: list[int], prices: list[float], s: int) -> float | None:
    """The price of the last qualifying trade with time ≤ s (the last by key within its second), or None."""
    position = bisect_right(times, s) - 1
    return prices[position] if position >= 0 else None


# Decision: TKH-06 (death: 0 for a rug, P(e) for a dead launch)
def death_price(launch: Launch, times: list[int], prices: list[float]) -> float | None:
    """The price from the launch's end on: 0.0 when rugged, P(end) when dead; None for a launch with no end."""
    if launch.end is None:
        return None
    return 0.0 if launch.end_kind == "rugged" else last_print(times, prices, launch.end)


# Decision: TKH-06 (the path is a step function of qualifying prints; no jump at a migration)
def price_at(launch: Launch, s: int) -> float | None:
    """P(s) of the launch: the death price from its end on, else the last qualifying print at or before s; None
    when undefined (before the first qualifying print)."""
    times, prices = qualifying(launch)
    if launch.end is not None and s >= launch.end:
        return death_price(launch, times, prices)
    return last_print(times, prices, s)
