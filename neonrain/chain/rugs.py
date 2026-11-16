"""The rugs extract (R-049 (c) and (e)): collapses and insider dumps of a pump.fun launch, outside the TokenMarket frames.

Pure functions of the token harness's frames (docs/TOKENHARNESS.md, TKH-03, TKH-04, TKH-06): no clock, no network.
One row per kind per launch at most, the first fall in time order that is not recovered:

- `collapse`: a qualifying print at *r* at or below `COLLAPSE_RATIO` x the highest qualifying print in
  `[r - COLLAPSE_LOOKBACK, r]` (that print is the peak).
- `insider_dump`: within `DUMP_WINDOW` seconds of an insider sell at *w*, the insider set sells at least
  `DUMP_SUPPLY_SHARE` of the held supply Q just before *w* and the price falls to `DUMP_FALL_RATIO` of the last
  qualifying print before *w* (the peak) or lower. *r* is the first moment both hold.
- Not recovered: no qualifying print at or above `RECOVERY_RATIO` x the peak in `(r, min(r + h, observed_until)]`.

`rug_time` is the peak's time and `detected` is *r*. `insider` is true when the insider set sold at least
`INSIDER_SELL_SHARE` of the tokens sold between them (both ends included, every swap of any size or venue).
`insiders` is the insider set: the creator, the create transaction's buyers, and every wallet receiving the token by a
non-swap transfer from a member (a closure), labelled addresses excluded.
"""
from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from typing import NamedTuple

import polars as pl

from neonrain.chain.ends import H, LAUNCH, PLACE, Q_MIN, qualifying_swaps

# R-049 (e): the thresholds; a one-line edit each, once, from design-slice counts only (TKH-13)
COLLAPSE_LOOKBACK = 3600  # seconds before r in which the peak is looked for
COLLAPSE_RATIO = 0.10  # a collapse prints at or below this fraction of the peak
DUMP_WINDOW = 300  # seconds in which the insider set sells
DUMP_SUPPLY_SHARE = 0.20  # of the held supply Q at the window's start, at least
DUMP_FALL_RATIO = 0.50  # the price falls to this fraction of the start or lower (a fall of at least 50%)
RECOVERY_RATIO = 0.5  # a later print at or above this fraction of the peak is a recovery
INSIDER_SELL_SHARE = 0.5  # of the tokens sold between rug_time and detected, at least
Q_LAG = 1  # Q at a window's start is read at second w - Q_LAG: the supply the window's first sell sold from

SCHEMA = {"chain": pl.String, "launch_id": pl.String, "rug_time": pl.Int64, "detected": pl.Int64,
          "kind": pl.String, "insider": pl.Boolean}


class Fall(NamedTuple):
    """A fall found: the peak's time and price, and the moment it is detected."""

    rug_time: int
    detected: int
    peak: float


class Track(NamedTuple):
    """One launch as the rugs read it: qualifying prints in place order, every sell (time, holder, tokens), the held
    supply Q after each transfer, the insider set, the launch's own `observed_until` and the recovery span `h`."""

    times: list[int]
    prices: list[float]
    sells: list[tuple[int, str, float]]
    supply_times: list[int]
    supply: list[float]
    insiders: set[str]
    observed_until: int
    h: int


def insiders(launch_id: str, swaps: pl.DataFrame, transfers: pl.DataFrame, labels: pl.DataFrame, creator: str,
             create_buyers: Iterable[str]) -> set[str]:
    """R-049 (c)'s insider set of one launch: the creator, every wallet buying in the create transaction, and every
    wallet receiving the token by a non-swap transfer (one whose key no swap of the launch has) from a member,
    repeatedly; labelled addresses (any chain) are never members."""
    labelled = set(labels["address"].to_list())
    own_swaps = swaps.filter(pl.col("launch_id") == launch_id).select(*LAUNCH, *PLACE)
    plain = transfers.filter(pl.col("launch_id") == launch_id).join(own_swaps, on=[*LAUNCH, *PLACE], how="anti")
    sends: dict[str, list[str]] = {}
    for sender, receiver in plain.drop_nulls(["from_id", "to_id"]).select("from_id", "to_id").iter_rows():
        sends.setdefault(sender, []).append(receiver)
    members = ({creator} | set(create_buyers)) - labelled
    waiting = list(members)
    while waiting:
        for receiver in sends.get(waiting.pop(), []):
            if receiver not in members and receiver not in labelled:
                members.add(receiver)
                waiting.append(receiver)
    return members


def supply_path(transfers: pl.DataFrame, labelled: set[str]) -> tuple[list[int], list[float]]:
    """TKH-04's held supply Q after each transfer of one launch, in place order: the sum of the positive balances of
    addresses not in `labelled` (a negative balance is read as 0)."""
    balances: dict[str, float] = {}
    held = 0.0
    times, supply = [], []
    for time, sender, receiver, amount in transfers.sort("time", *PLACE).select(
            "time", "from_id", "to_id", "amount").iter_rows():
        for address, delta in ((sender, -amount), (receiver, amount)):
            if address is None or address in labelled:
                continue
            before = balances.get(address, 0.0)
            balances[address] = before + delta
            held += max(before + delta, 0.0) - max(before, 0.0)
        times.append(time)
        supply.append(held)
    return times, supply


def supply_at(track: Track, t: int) -> float:
    """Q at the cell (t, top): after the last transfer with time at or before t; 0 before the first."""
    position = bisect_right(track.supply_times, t) - 1
    return track.supply[position] if position >= 0 else 0.0


def price_at(track: Track, t: int) -> float | None:
    """The last qualifying print at or before t, or None."""
    position = bisect_right(track.times, t) - 1
    return track.prices[position] if position >= 0 else None


def recovered(track: Track, r: int, peak: float) -> bool:
    """A qualifying print at or above half the peak in (r, min(r + h, observed_until)]: the span is closed at its end."""
    upper = min(r + track.h, track.observed_until)
    window = track.prices[bisect_right(track.times, r):bisect_right(track.times, upper)]
    return any(price >= RECOVERY_RATIO * peak for price in window)


def first_collapse(track: Track) -> Fall | None:
    """The first print that is at or below `COLLAPSE_RATIO` x the highest print of the hour up to it, and whose
    fall is not recovered; the peak is the earliest print of that height."""
    for position, r in enumerate(track.times):
        first = bisect_left(track.times, r - COLLAPSE_LOOKBACK)
        window = track.prices[first:position + 1]
        peak = max(window)
        if track.prices[position] <= COLLAPSE_RATIO * peak and not recovered(track, r, peak):
            return Fall(track.times[first + window.index(peak)], r, peak)
    return None


def start_print(track: Track, w: int) -> tuple[int, float] | None:
    """The price a window opening at w starts from: the last qualifying print before w, else the first one at or
    after it, else None."""
    position = bisect_left(track.times, w)
    position = position - 1 if position > 0 else position
    if position >= len(track.times):
        return None
    return track.times[position], track.prices[position]


def dump_from(track: Track, w: int, mine: list[tuple[int, float]]) -> Fall | None:
    """The insider dump whose window opens at the insider sell at w, if any: the first moment of [w, w + window] at
    which the insider set has sold `DUMP_SUPPLY_SHARE` of Q and the price is down to `DUMP_FALL_RATIO` of the start,
    unless recovered."""
    held, start = supply_at(track, w - Q_LAG), start_print(track, w)
    if held <= 0 or start is None:
        return None
    start_time, start_price = start
    sells = [(time, amount) for time, amount in mine if w <= time <= w + DUMP_WINDOW]
    moments = sorted({time for time, _ in sells} | {time for time in track.times if w <= time <= w + DUMP_WINDOW})
    for moment in moments:
        sold = sum(amount for time, amount in sells if time <= moment)
        price = price_at(track, moment)
        if sold >= DUMP_SUPPLY_SHARE * held and price is not None and price <= DUMP_FALL_RATIO * start_price:
            return None if recovered(track, moment, start_price) else Fall(start_time, moment, start_price)
    return None


def first_insider_dump(track: Track) -> Fall | None:
    """The first insider dump in time order over the windows opening at each distinct insider sell."""
    mine = [(time, amount) for time, holder, amount in track.sells if holder in track.insiders]
    for w in sorted({time for time, _ in mine}):
        found = dump_from(track, w, mine)
        if found is not None:
            return found
    return None


def insider_sold_half(track: Track, fall: Fall) -> bool:
    """Whether the insider set sold at least `INSIDER_SELL_SHARE` of the tokens sold in [rug_time, detected]."""
    between = [(holder, amount) for time, holder, amount in track.sells if fall.rug_time <= time <= fall.detected]
    total = sum(amount for _, amount in between)
    theirs = sum(amount for holder, amount in between if holder in track.insiders)
    return total > 0 and theirs >= INSIDER_SELL_SHARE * total


def in_place_order(row: dict, times: list[int]) -> list[int]:
    """The prints' times, read in place order (height, index), refused unless non-decreasing (equal times pass).

    TKH-02 lets a chain's raw time step back, and the chain frames do not apply `running_time`; every lookup here
    bisects `Track.times`, so a step-back would make them silently wrong. It stops the run instead, naming the launch.
    # Decision: J-132 (the guard stands in for the ruling tier's question until the labelling pass reads every window)
    """
    for position in range(1, len(times)):
        if times[position] < times[position - 1]:
            raise ValueError(f"rugs: launch {row['chain']}/{row['launch_id']}: a qualifying print at {times[position]} "
                             f"follows one at {times[position - 1]} in (height, index) order: the raw time steps back "
                             "(TKH-02), so Track.times is unsorted (J-132)")
    return times


def track_of(row: dict, priced: pl.DataFrame, transfers: pl.DataFrame, labelled: set[str], members: set[str],
             h: int) -> Track:
    """One launch's track from its launches row, its priced swaps (`qualifying_swaps`) and its own transfers."""
    prints = priced.filter(pl.col("qualifies"))
    sells = priced.filter(pl.col("side") == "sell").select("time", "holder_id", "token_amount").rows()
    times, supply = supply_path(transfers, labelled)
    return Track(in_place_order(row, prints["time"].to_list()), prints["price"].to_list(), sells, times, supply,
                 members, row["observed_until"], h)


def launch_rows(row: dict, track: Track) -> list[dict]:
    """The rugs rows of one launch: its first collapse and its first insider dump, each when it exists."""
    found = [("collapse", first_collapse(track)), ("insider_dump", first_insider_dump(track))]
    return [{"chain": row["chain"], "launch_id": row["launch_id"], "rug_time": fall.rug_time,
             "detected": fall.detected, "kind": kind, "insider": insider_sold_half(track, fall)}
            for kind, fall in found if fall is not None]


def labelled_by_chain(labels: pl.DataFrame) -> dict[str, set[str]]:
    """The labelled addresses of each chain."""
    out: dict[str, set[str]] = {}
    for chain, address in labels.select("chain", "address").iter_rows():
        out.setdefault(chain, set()).add(address)
    return out


# R-049 (c): the rugs extract, its own frame outside the TokenMarket
def rugs(launches: pl.DataFrame, venues: pl.DataFrame, swaps: pl.DataFrame, transfers: pl.DataFrame,
         labels: pl.DataFrame, quote_usd: pl.DataFrame, insiders_by_launch: dict[str, set[str]],
         q_min: float = Q_MIN, h: int = H) -> pl.DataFrame:
    """The rugs frame: `chain`, `launch_id`, `rug_time`, `detected`, `kind` in {collapse, insider_dump}, `insider`,
    sorted by launch, detection and kind. `insiders_by_launch` maps a launch_id to its insider set (`insiders`);
    a launch missing from it has none."""
    every = qualifying_swaps(swaps, venues, quote_usd, q_min)
    priced, no_swaps, no_transfers = every.partition_by(LAUNCH, as_dict=True), every.clear(), transfers.clear()
    own_transfers = transfers.partition_by(LAUNCH, as_dict=True)
    labelled = labelled_by_chain(labels)
    rows: list[dict] = []
    for row in launches.iter_rows(named=True):
        key = (row["chain"], row["launch_id"])
        track = track_of(row, priced.get(key, no_swaps), own_transfers.get(key, no_transfers),
                         labelled.get(row["chain"], set()), insiders_by_launch.get(row["launch_id"], set()), h)
        rows += launch_rows(row, track)
    return pl.DataFrame(rows, schema=SCHEMA).sort("chain", "launch_id", "detected", "kind")
