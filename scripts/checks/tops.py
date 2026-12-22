"""What a top looked like (ROADMAP 10.6): around the realized top and bottom of each launch, how much of the held supply
was sold, by whom (above or below its average cost) and how fast. A measurement on the design slice only (TKH-13), no
trial and no score; from it Ghost fixes what "overwhelming" means. `scripts/probe/tops.py` is the CLI.

The definitions, fixed before the first number:
- A launch is read when its first H seconds lie whole inside the design slice and hold at least MIN_PRINTS qualifying
  prints (TKH-06). Nothing after them is read.
- **The top** is its highest qualifying print in those H seconds (the first of equals); **the bottom** the lowest
  qualifying print after the top (the first of equals), none when the top is the last print. The **controls** are
  CONTROLS prints at even steps through the launch's prints, less the top's and the bottom's own.
- **Held supply** Q is what the unlabelled holders hold just after the moment's print (known and unknown basis).
- **Sold after**, within W seconds: the sales of the moment's holders, each counted at most to what it held at the
  moment (TKH-10's rule), over Q. Split by the sale's own price against the seller's average cost just before it, in
  the quote asset: in profit (above), at a loss (at or below), unknown basis (pro rata, R-052 A).
- **Sold before** and **bought before**, within the W seconds to the moment, its own print included: every sale and
  every buy of an unlabelled holder, over the same Q; these are not capped, so fast resale can pass 1.
- **How fast**: the seconds from the moment until its holders have sold half of Q; none if they do not in the H seconds.
By construction a top is a price followed by lower ones, and on a bonding curve a sale is what lowers the price: more
selling after a top than at another print is partly the definition, not a discovery.
"""
from collections import defaultdict
from statistics import median
from typing import NamedTuple

import numpy as np
import polars as pl

from neonrain.actors import costbasis
from neonrain.tokenharness import price as px
from neonrain.tokenharness import split
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket

WINDOWS = (60, 300, 3_600)
MIN_PRINTS = 20
CONTROLS = 10
LEVELS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
Place = tuple[int, int, int]


class Move(NamedTuple):
    """One swap of an unlabelled holder: a sale's tokens split by basis (profit, loss, unknown), or a buy's tokens."""

    place: Place
    holder: str
    side: str
    tokens: float
    profit: float
    loss: float
    unknown: float


def moves(swaps: pl.DataFrame, held: pl.DataFrame) -> list[Move]:
    """One launch's swaps by unlabelled holders in place order, each sale split by the seller's state just before it;
    tokens sold beyond what it held are unknown basis."""
    before: dict[str, tuple[float, float, float | None]] = {}
    rows = {(t, h, i, who): (k, u, a) for t, h, i, who, k, u, a in held.select(
        *costbasis.PLACE, "holder_id", "known_qty", "unknown_qty", "avg_cost").iter_rows()}
    trades = {(t, h, i, who): rest for t, h, i, who, *rest in swaps.select(
        *costbasis.PLACE, "holder_id", "side", "token_amount", "quote_amount").iter_rows()}
    out = []
    for key in sorted(rows):
        if key in trades:
            side, tokens, quote = trades[key]
            known, unknown, cost = before.get(key[3], (0.0, 0.0, None))
            part = min(tokens, known + unknown) * known / (known + unknown) if side == "sell" and known > 0 else 0.0
            above = cost is not None and quote / tokens > cost
            out.append(Move(key[:3], key[3], side, tokens, part if above else 0.0, 0.0 if above else part,
                            max(0.0, tokens - part) if side == "sell" else 0.0))
        before[key[3]] = rows[key]
    return out


def balances(held: pl.DataFrame, place: Place) -> dict[str, float]:
    """Each unlabelled holder's tokens just after `place`, those above 0."""
    found: dict[str, float] = {}
    for t, h, i, who, known, unknown in held.sort(costbasis.PLACE).select(
            *costbasis.PLACE, "holder_id", "known_qty", "unknown_qty").iter_rows():
        if (t, h, i) > place:
            break
        found[who] = known + unknown
    return {who: qty for who, qty in found.items() if qty > 0}


def after(found: list[Move], place: Place, own: dict[str, float], until: int) -> list[tuple[int, float, float, float]]:
    """The counted sales of the moment's holders later than `place`, to second `until`: (seconds since the moment,
    profit, loss, unknown tokens), each holder counted at most to what it held (TKH-10)."""
    left, out = dict(own), []
    for m in found:
        if m.side != "sell" or m.place <= place or m.place[0] > until:
            continue
        counted = min(m.tokens, left.get(m.holder, 0.0))
        if counted > 0:
            left[m.holder] -= counted
            share = counted / m.tokens
            out.append((m.place[0] - place[0], m.profit * share, m.loss * share, m.unknown * share))
    return out


def moment(found: list[Move], held: pl.DataFrame, place: Place, until: int) -> dict[str, float | None] | None:
    """The module docstring's numbers at one moment, or None when nothing is held there."""
    own = balances(held, place)
    supply = sum(own.values())
    if supply <= 0:
        return None
    sales, out = after(found, place, own, until), {}
    for w in WINDOWS:
        parts = [sum(s[k] for s in sales if s[0] <= w) / supply for k in (1, 2, 3)]
        out |= {f"after_{w}": sum(parts), f"profit_{w}": parts[0], f"loss_{w}": parts[1], f"unknown_{w}": parts[2]}
        near = [m for m in found if m.place <= place and m.place[0] > place[0] - w]
        for side, name in (("sell", "sold_before"), ("buy", "bought_before")):
            out[f"{name}_{w}"] = sum(m.tokens for m in near if m.side == side) / supply
    total, half = 0.0, None
    for seconds, *parts in sales:
        total += sum(parts)
        if half is None and total >= supply / 2:
            half = float(seconds)
    return {**out, "half": half, "holders": float(len(own))}


def picks(prints: list[px.Trade]) -> dict[str, list[int]]:
    """The positions in `prints` of the top, the bottom (none when the top is last) and the controls."""
    prices = [p.price for p in prints]
    top = prices.index(max(prices))  # type: ignore[type-var]
    rest = prices[top + 1:]
    bottom = [top + 1 + rest.index(min(rest))] if rest else []  # type: ignore[type-var]
    steps = [k * (len(prints) - 1) // (CONTROLS + 1) for k in range(1, CONTROLS + 1)]
    return {"top": [top], "bottom": bottom, "control": [s for s in steps if s != top and s not in bottom]}


def launch_moments(launch: px.Launch, swaps: pl.DataFrame, held: pl.DataFrame, horizon: int) -> list[dict]:
    """Every moment of one launch: its kind, its seconds since creation and `moment`'s numbers; none for a launch
    under MIN_PRINTS."""
    until = launch.created + horizon
    prints = [t for t in launch.trades if t.qualifies and t.time <= until]
    if len(prints) < MIN_PRINTS:
        return []
    found, out = moves(swaps.filter(pl.col("time") <= until), held), []
    for kind, places in picks(prints).items():
        for at in places:
            p = prints[at]
            numbers = moment(found, held, (p.time, p.height, p.index), until)
            if numbers is not None:
                out.append({"launch_id": launch.launch_id, "kind": kind, "age": float(p.time - launch.created), **numbers})
    return out


def measure(market: TokenMarket, horizon: int = tg.TargetConfig().H, design: int = split.DESIGN) -> tuple[list[dict], int]:
    """Every moment of every launch whose first `horizon` seconds are inside the design slice, and the count of such
    launches."""
    end = split.first_created(market.launches) + design
    launches = market.launches.filter(pl.col("created") + horizon < end)
    keys = launches.select("chain", "launch_id")
    venues, swaps, transfers = (f.join(keys, on=["chain", "launch_id"], how="semi") for f in market[1:4])
    cut = [f.filter(pl.col("time") < end) for f in (swaps, transfers)]
    held = px.by_launch(costbasis.positions(cut[0], cut[1], market.labels))
    own, empty = px.by_launch(cut[0]), swaps.clear()
    out: list[dict] = []
    for launch in px.launches(market._replace(launches=launches, venues=venues, swaps=cut[0], transfers=cut[1])):
        key = (launch.chain, launch.launch_id)
        if key in held:
            until = launch.created + horizon
            out += launch_moments(launch, own.get(key, empty), held[key].filter(pl.col("time") <= until), horizon)
    return out, launches.height


def per_launch(rows: list[dict], kind: str, name: str) -> list[float]:
    """One number a launch: the median over its moments of `kind` (one for a top or a bottom), nulls left out."""
    by: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if r["kind"] == kind and r[name] is not None:
            by[r["launch_id"]].append(r[name])
    return [float(median(v)) for v in by.values()]


def quartiles(values: list[float]) -> list[float] | None:
    return [round(float(q), 4) for q in np.quantile(values, (0.25, 0.5, 0.75))] if values else None


def summary(rows: list[dict], eligible: int) -> dict:
    """The quartiles over launches of every number by kind, the share of launches whose holders sold half of Q, and
    at each LEVELS the share of launches with at least that much sold after, tops against controls."""
    out: dict = {"eligible": eligible, "read": len({r["launch_id"] for r in rows})}
    for kind in ("top", "bottom", "control"):
        mine = [r for r in rows if r["kind"] == kind]
        names = [n for n in (mine[0] if mine else {}) if n not in ("launch_id", "kind")]
        out[kind] = {"moments": len(mine), **{n: quartiles(per_launch(rows, kind, n)) for n in names},
                     "half_reached": round(sum(r["half"] is not None for r in mine) / len(mine), 4) if mine else None}
    out["levels"] = {w: {level: [round(sum(v >= level for v in vs) / len(vs), 4) if vs else None for vs in
                                 (per_launch(rows, k, f"after_{w}") for k in ("top", "control"))] for level in LEVELS}
                     for w in WINDOWS}
    return out
