"""The token targets (docs/TOKENHARNESS.md, TKH-07 to TKH-12): the grid, top and bottom now, the level bins, the
selling target, the holder event, episodes and the dropped counts.

`labels(market, config)` gives two frames (precision 7) and the counts: a cell frame, one row per kept grid cell,
and a holder frame, one row per holder cell. Every sum runs in place order or address order, so a frame's row order
changes no number (TKH-24). Pure functions of their arguments.
"""
import math
from bisect import bisect_right
from typing import NamedTuple

import polars as pl

from neonrain.tokenharness import price as px
from neonrain.tokenharness.market import Holdings, Ledger, TokenMarket, chain_labels, transfer_rows

COUNTS = ("dropped_no_price", "dropped_no_quote", "dropped_no_holders", "dropped_dust_holders", "died_in_window",
          "rugged_in_window", "sales_unpriced")
SELLING = pl.List(pl.Float64)
CELL_SCHEMA = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, "created": pl.Int64, "y_top": pl.Int64,
               "y_bot": pl.Int64, "j_star": pl.Int64, "k_star": pl.Int64, "S_top": SELLING, "S_bot": SELLING,
               "rugged_in_window": pl.Boolean}
HOLDER_SCHEMA = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, "holder_id": pl.String, "y_h": pl.Int64,
                 "rugged_in_window": pl.Boolean}


class TargetConfig(NamedTuple):
    """The target's parameters, each in the config hash (TKH-22), at the document's defaults."""

    H: int = 86_400  # the horizon, seconds (TKH-08)
    epsilon: float = 0.05  # top now / bottom now tolerance; the synthetic default (TKH-08)
    w: float = 0.01  # bin width, a fraction of P_t (TKH-09)
    M: float = 100.0  # the bins' cap, each way (TKH-09)
    q_min: float = px.Q_MIN  # USD; the dust floor (TKH-06)
    grid_early: tuple[int, ...] = (60, 300, 900, 1800)  # seconds after creation (TKH-07)
    grid_step: int = 3_600  # g (TKH-07)
    m_h: float = 1e-5  # a holder below m_h × Q(t) is dust (TKH-11)
    delta: float = 0.01  # a sale of at least δ × balance is the holder event (TKH-11)


DEFAULTS = TargetConfig()


class Labels(NamedTuple):
    """What TKH-08 to TKH-11 produce: the cell frame, the holder frame, and the counts of COUNTS."""

    cells: pl.DataFrame
    holders: pl.DataFrame
    counts: dict[str, int]


# Decision: TKH-07 (the grid is a set of offsets from creation; a cell is alive at t and its window observed)
def grid(created: int, end: int | None, observed_until: int, config: TargetConfig) -> list[int]:
    """The cell times of a launch, ascending: created + a for each offset a of the early offsets and the multiples of
    g, with t < end (when the launch has one) and t + H ≤ the launch's own observed_until."""
    last = observed_until - config.H if end is None else min(observed_until - config.H, end - 1)
    reach = last - created
    if reach < 0:
        return []
    offsets = {a for a in config.grid_early if a <= reach} | set(range(config.grid_step, reach + 1, config.grid_step))
    return [created + a for a in sorted(offsets)]


# Decision: TKH-09 (J = ⌈ln(M) / u⌉, u = log1p(w); 463 at the defaults)
def last_bin(config: TargetConfig) -> int:
    """J, the open last bin's index."""
    return math.ceil(math.log(config.M) / math.log1p(config.w))


# Decision: TKH-09 (bins computed exactly as written, in IEEE double, the same in the code and the mirror)
def top_bin(ratio: float, config: TargetConfig, cap: int) -> int:
    """min(⌊ln(ratio) / u⌋, cap) for a ratio ≥ 1: U / P_t for j*, p / P_t for a sale's above-side bin."""
    return min(math.floor(math.log(ratio) / math.log1p(config.w)), cap)


def bottom_bin(price: float, low: float, config: TargetConfig, cap: int) -> int:
    """min(⌊ln(price / low) / u⌋, cap); a low of 0 (a rug's bottom) gives the cap."""
    return cap if low == 0 else min(math.floor(math.log(price / low) / math.log1p(config.w)), cap)


# Decision: TKH-08 (the extremes read P_t, every qualifying print in (t, t + H], and the death price in the window)
def extremes(launch: px.Launch, times: list[int], prices: list[float], t: int, p_t: float, horizon: int
             ) -> tuple[float, float]:
    """(U, D) of the cell at t: the max and min of P_t, every qualifying trade's price with time in (t, t + H]
    (several in a second included), and the death price when t < end ≤ t + H."""
    seen = [p_t, *prices[bisect_right(times, t):bisect_right(times, t + horizon)]]
    if launch.end is not None and t < launch.end <= t + horizon:
        seen.append(px.death_price(launch, times, prices))  # type: ignore[arg-type]
    return max(seen), min(seen)


class Cell(NamedTuple):
    """One kept cell's price labels (TKH-08, TKH-09)."""

    t: int
    p_t: float
    y_top: int
    y_bot: int
    j_star: int
    k_star: int


def price_labels(launch: px.Launch, times: list[int], prices: list[float], t: int, config: TargetConfig) -> Cell:
    """Top now, bottom now and the two level bins of the cell at t, whose P_t is defined."""
    cap = last_bin(config)
    p_t = px.last_print(times, prices, t)
    assert p_t is not None  # the caller drops a cell without a price first
    top, bottom = extremes(launch, times, prices, t, p_t, config.H)
    y_top = int(top <= p_t * (1 + config.epsilon))
    y_bot = int(bottom >= p_t / (1 + config.epsilon))
    return Cell(t, p_t, y_top, y_bot, top_bin(top / p_t, config, cap), bottom_bin(p_t, bottom, config, cap))


class Selling(NamedTuple):
    """One cell's selling (TKH-10): the counted amounts per above-side and below-side bin, and each holder's total."""

    above: list[float]
    below: list[float]
    sold: dict[str, float]
    unpriced: int


# Decision: TKH-10 (a holder's sales count at most what it held at t, in place order, binned by the sale's own price)
def selling(sells: list[px.Trade], holding: Holdings, cell: Cell, config: TargetConfig) -> Selling:
    """The counted sales of the holders at t over the window's sells (in place order): c = min(token_amount,
    remaining); a sale that counts nothing is in no count; a sale with no price is counted in `unpriced` only."""
    cap = last_bin(config)
    remaining = dict(holding.balances)
    above, below = [0.0] * (cap + 1), [0.0] * (cap + 1)
    sold: dict[str, float] = {}
    unpriced = 0
    for sale in sells:
        counted = min(sale.token_amount, remaining.get(sale.holder_id, 0.0))
        if counted <= 0:
            continue
        remaining[sale.holder_id] -= counted
        sold[sale.holder_id] = sold.get(sale.holder_id, 0.0) + counted
        if sale.price is None:
            unpriced += 1
        elif sale.price >= cell.p_t:
            above[top_bin(sale.price / cell.p_t, config, min(cap, cell.j_star))] += counted
        else:
            below[bottom_bin(cell.p_t, sale.price, config, min(cap, cell.k_star))] += counted
    return Selling(above, below, sold, unpriced)


def shares(amounts: list[float], reached: int, held: float) -> list[float | None]:
    """S[j] = amount in bin j / Q(t) for the bins the price reached (j ≤ reached); None (censored) beyond (TKH-10)."""
    return [amount / held if j <= reached else None for j, amount in enumerate(amounts)]


# Decision: TKH-11 (the holder event: a holder of at least m_h × Q sold at least δ of its balance in the window)
def holder_events(holding: Holdings, sold: dict[str, float], config: TargetConfig) -> tuple[list[tuple[str, int]], int]:
    """(holder_id, y_h) for each holder of at least m_h × Q(t), in address order, and the count of the smaller."""
    rows, dust = [], 0
    for holder in sorted(holding.balances):
        balance = holding.balances[holder]
        if balance < config.m_h * holding.held:
            dust += 1
            continue
        rows.append((holder, int(sold.get(holder, 0.0) >= config.delta * balance)))
    return rows, dust


class LaunchLabels(NamedTuple):
    """One launch's cell rows, holder rows and counts."""

    cells: list[tuple]
    holders: list[tuple]
    counts: dict[str, int]


def kept_cell(launch: px.Launch, cell: Cell, holding: Holdings, sells: list[px.Trade], config: TargetConfig,
              out: LaunchLabels) -> None:
    """Append one kept cell's row, its holder rows and its counts (TKH-04, TKH-07, TKH-10, TKH-11) to `out`."""
    t, counts = cell.t, out.counts
    ends_inside = launch.end is not None and t < launch.end <= t + config.H
    rugged = ends_inside and launch.end_kind == "rugged"
    counts["died_in_window"] += ends_inside
    counts["rugged_in_window"] += rugged
    top: list[float | None] | None = None
    bottom: list[float | None] | None = None
    if holding.balances:
        times = [sale.time for sale in sells]
        window = sells[bisect_right(times, t):bisect_right(times, t + config.H)]
        sold = selling(window, holding, cell, config)
        counts["sales_unpriced"] += sold.unpriced
        top, bottom = shares(sold.above, cell.j_star, holding.held), shares(sold.below, cell.k_star, holding.held)
        events, dust = holder_events(holding, sold.sold, config)
        counts["dropped_dust_holders"] += dust
        out.holders.extend((launch.chain, launch.launch_id, t, holder, y, rugged) for holder, y in events)
    else:
        counts["dropped_no_holders"] += 1  # Q(t) = 0: no selling or holder label (TKH-04)
    out.cells.append((launch.chain, launch.launch_id, t, launch.created, cell.y_top, cell.y_bot, cell.j_star,
                      cell.k_star, top, bottom, rugged))


# Decision: TKH-07 (a cell without P_t, or without its active venue's quote in USD, is dropped and counted once)
def launch_labels(launch: px.Launch, transfers: pl.DataFrame, labels: dict[str, str], series: px.UsdSeries,
                  config: TargetConfig) -> LaunchLabels:
    """Every grid cell of one launch: dropped and counted, or kept with its labels."""
    out = LaunchLabels([], [], dict.fromkeys(COUNTS, 0))
    times, prices = px.qualifying(launch)
    sells = [trade for trade in launch.trades if trade.side == "sell"]
    ledger = Ledger(transfer_rows(transfers))
    for t in grid(launch.created, launch.end, launch.observed_until, config):
        if px.last_print(times, prices, t) is None:
            out.counts["dropped_no_price"] += 1
        elif px.active_usd(launch, series, t) is None:
            out.counts["dropped_no_quote"] += 1
        else:
            holding = ledger.at(t, labels, f"{launch.chain}:{launch.launch_id}")
            kept_cell(launch, price_labels(launch, times, prices, t, config), holding, sells, config, out)
    return out


def labels(market: TokenMarket, config: TargetConfig = DEFAULTS) -> Labels:
    """The labels of every launch of a checked market (TKH-07 to TKH-11): the cell frame sorted by (chain,
    launch_id, t), the holder frame by (chain, launch_id, t, holder_id), and the counts summed over launches."""
    series = px.usd_series(market.quote_usd)
    transfers = px.by_launch(market.transfers)
    empty = market.transfers.clear()
    cells: list[tuple] = []
    holders: list[tuple] = []
    counts = dict.fromkeys(COUNTS, 0)
    for launch in px.launches(market, config.q_min):
        own = launch_labels(launch, transfers.get((launch.chain, launch.launch_id), empty),
                            chain_labels(market.labels, launch.chain), series, config)
        cells += own.cells
        holders += own.holders
        counts = {name: counts[name] + own.counts[name] for name in COUNTS}
    return Labels(pl.DataFrame(cells, schema=CELL_SCHEMA, orient="row"),
                  pl.DataFrame(holders, schema=HOLDER_SCHEMA, orient="row"), counts)


# Decision: TKH-12 (a cell's episode is (launch key, ⌊(t − created) / H⌋); the effective sample is launches and episodes)
def sample(cells: pl.DataFrame, holders: pl.DataFrame, horizon: int) -> dict[str, int]:
    """The counts every result reports beside its numbers: launches, episodes, cells and holders (holder cells)."""
    episode = (pl.col("t") - pl.col("created")) // horizon
    return {"launches": cells.select("chain", "launch_id").unique().height,
            "episodes": cells.select("chain", "launch_id", episode.alias("episode")).unique().height,
            "cells": cells.height, "holders": holders.height}
