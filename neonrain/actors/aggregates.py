"""The aggregate features of a launch at a grid cell (TODO 10.5, T-07): supply in profit, cost distance, holder
concentration, new money, and the unknown-basis share beside them. One file for the family.

Read from the cost basis of `neonrain.actors.costbasis` (`positions`, `position_at`, `unknown_basis_share`), the
token harness's swaps and labels (TKH-03), and a **cells** frame the caller builds from the token harness's price path:
one row per grid cell, the columns of CELLS: `chain`, `launch_id`, `t`; `created`, the launch's creation (TKH-03,
before every cell); `price`, the cell's `P_t` in USD (TKH-06, the
death price included; null when undefined) and its stamp `price_stamp_time`, `price_stamp_height`,
`price_stamp_index` (the place of the print, or the end's time with a null key for a death price); `usd`, the USD
price of the launch's quote asset at `t` (R-052 (B) 6: the last TKH-03 `quote_usd` row at or before `t`, of the active
venue's quote asset; null when there is none) and `usd_stamp_time`, that row's time (another chain's data: no key,
TKH-05). This module may import only `chain` of the token code (docs/modules.json), so the price path is handed in.
Pure functions of their arguments: no clock (MOD-05), no network.

**The features** (docs/GLOSSARY.md has each term), over the holders of the launch at the cell, as `position_at(t)`
gives them (unlabelled addresses, their state after their last event with time ≤ t; TKH-01, TKH-04):

- `supply_in_profit`: of the known-basis tokens held, the share whose holder's multiple `P_t / (usd(t) × avg_cost)`
  (R-052 (B) 6) is above 1. Unknown-basis tokens have no cost, so they are in neither part: their share is the
  fifth input, never dropped and never priced. Null with no known-basis tokens, no price or no `usd`.
- `cost_distance`: `P_t / (usd(t) × C / K) − 1`, `C / K` the holders' known cost over their known tokens (the
  supply-weighted average cost of the known part): above 0 the price is over holders' cost, −1 at a rug's 0. Null as
  supply in profit is.
- `holder_concentration`: the Herfindahl index `Σ (b_h / Q)²` of the holders' tokens `b_h` (known and unknown) over
  their sum `Q`; 1 for one holder, 1/n for n equal ones. Null when nothing is held. It reads the cost basis's
  balances (`known_qty + unknown_qty`), which equal TKH-04's when the transfers are complete (R-054 (3) 2).
- `new_money`: the USD a hour put in by new holders: the quote amount of every buy in `(t − W, t]` by an unlabelled
  address whose first buy in this launch is in that window, times `usd(t)`, times `3600 / min(W, t − created)`, so a
  launch younger than W is not diluted by the seconds before it existed (R-054 (3) 3). 0 with no such buy; null with
  no `usd`. *W*, the window in seconds, is the caller's (T-07's: 3600, R-054 (2) 4). A fresh address is not proven
  new money until phase 12's actors: one wallet's second address looks new here.
- `unknown_basis_share`: `costbasis.unknown_basis_share` of the cell's holders. Null when nothing is held.

**Stamps** (TKH-05): each feature carries `_stamp_time`, `_stamp_height`, `_stamp_index`, the place of the latest
input it read, and `_stamp_from`, null (no resolved position is read; TKH-15). The cost-based features read the
launch's position rows with time ≤ t, the price and `usd`; holder concentration and the unknown-basis share read the
position rows; new money reads every swap of the launch with time ≤ t (to know who bought before the window) and
`usd`. Of two places the later is taken by time, and at one second a place with a key is taken over one without (a
grid cell admits both). A value is never computed from an event after t, so a later event cannot move it.
"""
from bisect import bisect_right

import polars as pl

from neonrain.actors import costbasis

FEATURES = ("supply_in_profit", "cost_distance", "holder_concentration", "new_money", "unknown_basis_share")
STAMPS = ("_stamp_time", "_stamp_height", "_stamp_index", "_stamp_from")  # the token harness's (TKH-05)
CELLS = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, "created": pl.Int64, "price": pl.Float64,
         "price_stamp_time": pl.Int64, "price_stamp_height": pl.Int64, "price_stamp_index": pl.Int64,
         "usd": pl.Float64, "usd_stamp_time": pl.Int64}
HOUR = 3600

Place = tuple[int, int | None, int | None]


def columns() -> dict[str, type[pl.DataType]]:
    """The output's columns in order: the keys, then each feature and its four stamps."""
    out: dict[str, type[pl.DataType]] = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64}
    for name in FEATURES:
        out[name] = pl.Float64
        out.update({name + suffix: pl.Int64 for suffix in STAMPS})
    return out


def latest(places: list[Place | None]) -> Place | None:
    """The latest of some places: by time, then a keyed place over an unkeyed one, then height and index."""
    kept = [p for p in places if p is not None]
    if not kept:
        return None
    return max(kept, key=lambda p: (p[0], p[1] is not None, p[1] or 0, p[2] or 0))


# Decision: R-052 (B) 6 (the multiple is P_t over usd(t) times avg_cost, avg_cost of the known part)
def multiple(price: float | None, usd: float | None, avg_cost: float | None) -> float | None:
    """A holder's multiple of cost at the cell, or None when any part is missing or zero."""
    return price / (usd * avg_cost) if price is not None and usd and avg_cost else None


def supply_in_profit(state: pl.DataFrame, price: float | None, usd: float | None) -> float | None:
    """Known-basis tokens whose holder's multiple is above 1, over all known-basis tokens held; None when undefined."""
    known = float(state["known_qty"].sum())
    if known <= 0 or price is None or not usd:
        return None
    above = sum(qty for qty, avg in state.select("known_qty", "avg_cost").iter_rows()
                if (m := multiple(price, usd, avg)) is not None and m > 1)
    return above / known


def cost_distance(state: pl.DataFrame, price: float | None, usd: float | None) -> float | None:
    """The price over the holders' average known cost, minus 1; None when undefined."""
    known, cost = float(state["known_qty"].sum()), float(state["known_cost"].sum())
    if known <= 0 or cost <= 0 or price is None or not usd:
        return None
    return price / (usd * cost / known) - 1.0


def holder_concentration(state: pl.DataFrame) -> float | None:
    """Σ (b_h / Q)² over the holders' tokens, known and unknown; None when nothing is held."""
    held = [k + u for k, u in state.select("known_qty", "unknown_qty").iter_rows()]  # a 0 adds nothing to either sum
    total = sum(held)
    return sum((b / total) ** 2 for b in held) if total > 0 else None


# Decision: R-054 (3) 3 (new money a hour over min(W, t − created), not W)
def new_money(buys: list[tuple[int, str, float]], first: dict[str, int], t: int, window: int, created: int,
              usd: float | None) -> float | None:
    """USD a hour bought in (t − window, t] by holders whose first buy is in that window, over min(window,
    t − created) seconds. `buys` are (time, holder, quote) in place order, `first` each holder's first buy time; None
    with no usd. A cell at or before its launch's creation is refused."""
    if t <= created:
        raise ValueError(f"a cell at {t} is not after its launch's creation at {created}")
    if usd is None:
        return None
    times = [b[0] for b in buys]
    start, end = bisect_right(times, t - window), bisect_right(times, t)
    quote = sum(q for _, who, q in buys[start:end] if first[who] > t - window)
    return quote * usd * HOUR / min(window, t - created)


def last_place(rows: list[tuple[int, int, int]], t: int) -> Place | None:
    """The place of the last of `rows` (places in order) with time ≤ t, or None."""
    found = bisect_right(rows, t, key=lambda p: p[0])
    return rows[found - 1] if found else None


def stamped(value: float | None, place: Place | None) -> list:
    """A value and its four stamps; a null value keeps null stamps."""
    if value is None or place is None:
        return [None, None, None, None, None]
    return [value, place[0], place[1], place[2], None]


def launch_rows(cells: pl.DataFrame, held: pl.DataFrame, buys: pl.DataFrame, window: int) -> list[list]:
    """The output rows of one launch's cells, from its position rows and its unlabelled buys."""
    held = held.sort(costbasis.PLACE)
    events = list(held.select(costbasis.PLACE).iter_rows())
    trades = buys.sort(costbasis.PLACE)
    swaps = list(trades.select(costbasis.PLACE).iter_rows())
    bought = list(trades.filter(pl.col("side") == "buy").select("time", "holder_id", "quote_amount").iter_rows())
    first: dict[str, int] = {}
    for time, who, _ in bought:
        first.setdefault(who, time)
    out = []
    for row in cells.sort("t").iter_rows(named=True):
        t, price, usd = row["t"], row["price"], row["usd"]
        state = costbasis.position_at(held, t)
        position = last_place(events, t)
        price_place = None if row["price_stamp_time"] is None else (
            row["price_stamp_time"], row["price_stamp_height"], row["price_stamp_index"])
        usd_place = None if row["usd_stamp_time"] is None else (row["usd_stamp_time"], None, None)
        valued = latest([position, price_place, usd_place])
        share = costbasis.unknown_basis_share(state) if state.height else float("nan")
        out.append([row["chain"], row["launch_id"], t,
                    *stamped(supply_in_profit(state, price, usd), valued),
                    *stamped(cost_distance(state, price, usd), valued),
                    *stamped(holder_concentration(state), position),
                    *stamped(new_money(bought, first, t, window, row["created"], usd), latest([last_place(swaps, t), usd_place])),
                    *stamped(None if share != share else share, position)])
    return out


def aggregates(positions: pl.DataFrame, swaps: pl.DataFrame, labels: pl.DataFrame, cells: pl.DataFrame,
               window: int) -> pl.DataFrame:
    """The family at every cell: the columns of `columns()`, sorted by (chain, launch_id, t). `positions` is
    `costbasis.positions` of the same swaps, transfers and labels; `cells` has the columns of CELLS; `window` is new
    money's W in seconds (> 0)."""
    if window <= 0:
        raise ValueError(f"new money's window must be above 0 seconds, not {window}")
    mine = swaps.join(labels.select("chain", pl.col("address").alias("holder_id")), on=["chain", "holder_id"],
                      how="anti")
    held, trades = by_launch(positions), by_launch(mine)
    rows = []
    for (chain, launch), own in sorted(cells.partition_by(["chain", "launch_id"], as_dict=True).items()):
        rows += launch_rows(own, held.get((chain, launch), positions.clear()),
                            trades.get((chain, launch), swaps.clear()), window)
    return pl.DataFrame(rows, schema=columns(), orient="row").sort("chain", "launch_id", "t")


def by_launch(frame: pl.DataFrame) -> dict[tuple[str, str], pl.DataFrame]:
    """A frame's rows by (chain, launch_id)."""
    return frame.partition_by(["chain", "launch_id"], as_dict=True)  # type: ignore[return-value]
