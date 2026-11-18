"""The profit column (slice (ix), R-059's third amendment (3)): the holders' cost basis at one moment, a vertical bar
on the heatmap's log price axis (`frontheat.py`). The moment is the last priced trade at or before the view's end
(the as-of moment, else observed_until); every holder's state is `costbasis.position_at` that trade's second (TKH-01:
its last event with time <= it), so no later trade is read, and the price is that trade's.

Each bin is the share of the known-basis held supply whose holder's `avg_cost` falls in it (the heatmap's bins and
clipping: a cost beyond the axis is in the end bin), with the share of it held at a loss and its holders. A holder is
in profit when its average cost is at or below the price, underwater (at a loss) when above. Beside it: the shares
of known-basis supply in profit and underwater, the holders (addresses) of each, the unknown-basis share of held
supply and the holders with no known basis (never priced at zero, never in the bins), the supply-weighted median
cost over the price, and the profit bands (the price over the cost: 2x or more, 1x to 2x, 0.5x to 1x, under 0.5x).
Labelled addresses are not positions (costbasis). A description of past trades: it predicts nothing (R-059 (1)); a
holder's take-profit or stop-loss is a forecast, R-061's, and is not drawn. Pure: polars only, no clock, no I/O."""
from __future__ import annotations

import math

import polars as pl

from neonrain.actors import costbasis

FORECAST = ("Take-profit and stop-loss levels from each holder's past exits are a forecast: not on this page until a "
            "model is measured (R-061).")
BANDS: tuple[tuple[str, float, float], ...] = (  # (label, low, high): price / cost in [low, high)
    ("2x or more", 2.0, math.inf), ("1x to 2x", 1.0, 2.0), ("0.5x to 1x", 0.5, 1.0), ("under 0.5x", 0.0, 0.5))


def bin_index(cuts: list[float]) -> pl.Expr:
    """The bin of `avg_cost` on the log-spaced `cuts`, a cost beyond either end clipped into the end bin."""
    a, b, bins = math.log10(cuts[0]), math.log10(cuts[-1]), len(cuts) - 1
    return ((pl.col("avg_cost").log10() - a) / (b - a) * bins).floor().clip(0, bins - 1).cast(pl.Int64)


def moment(points: list[list[float]], end: int) -> tuple[int, float] | None:
    """(time, price) of the last priced trade at or before second `end` (points in trade order), None before the
    first."""
    found = None
    for when, price in points:
        if when > end:
            break
        found = (int(when), price)
    return found


def weighted_median(costs: list[float], weights: list[float]) -> float | None:
    """The smallest cost whose cumulative weight, costs ascending, reaches half the total; None with no weight."""
    total = sum(weights)
    if total <= 0:
        return None
    running = 0.0
    for cost, weight in sorted(zip(costs, weights, strict=True)):
        running += weight
        if running >= total / 2:
            return cost
    return None  # pragma: no cover (the loop reaches the total)


def bands(multiples: list[float], weights: list[float], supply: float) -> list[dict]:
    """The share of known-basis supply in each of BANDS by the price over its holder's cost."""
    return [{"label": label, "share": sum(w for m, w in zip(multiples, weights, strict=True) if low <= m < high)
             / supply if supply > 0 else None} for label, low, high in BANDS]


def per_bin(known: pl.DataFrame, cuts: list[float], price: float, supply: float) -> dict:
    """Per bin: the share of known-basis supply, the share of it held at a loss, and the holders."""
    bins = len(cuts) - 1
    rows = known.with_columns(bin_index(cuts).alias("bin"), (pl.col("avg_cost") > price).alias("loss")).group_by(
        "bin").agg(pl.col("known_qty").sum().alias("qty"), pl.col("known_qty").filter(pl.col("loss")).sum().alias(
            "lost"), pl.len().alias("holders"))
    found = {k: (q, lost, n) for k, q, lost, n in rows.iter_rows()}
    share = (lambda x: round(x / supply, 5)) if supply > 0 else (lambda x: 0.0)
    return {"cells": [share(found.get(k, (0.0, 0.0, 0))[0]) for k in range(bins)],
            "loss": [share(found.get(k, (0.0, 0.0, 0))[1]) for k in range(bins)],
            "holders": [found.get(k, (0.0, 0.0, 0))[2] for k in range(bins)]}


def column(held: pl.DataFrame, points: list[list[float]], cuts: list[float], end: int) -> dict | None:
    """The column at the last priced trade at or before `end` from the launch's positions (`costbasis.positions`);
    None with no priced trade by then."""
    found = moment(points, end)
    if found is None:
        return None
    t, price = found
    state = costbasis.position_at(held, t)
    known = state.filter(pl.col("avg_cost").is_not_null() & (pl.col("known_qty") > 0))
    supply = float(known["known_qty"].sum())
    lost = known.filter(pl.col("avg_cost") > price)
    under = float(lost["known_qty"].sum())
    unknown = costbasis.unknown_basis_share(state)
    costs, weights = known["avg_cost"].to_list(), known["known_qty"].to_list()
    median = weighted_median(costs, weights)
    return {"time": t, "price": price, **per_bin(known, cuts, price, supply), "known_supply": supply,
            "profit": (supply - under) / supply if supply > 0 else None,
            "underwater": under / supply if supply > 0 else None,
            "holders_profit": known.height - lost.height, "holders_underwater": lost.height,
            "holders_unknown_only": state.filter((pl.col("known_qty") <= 0) & (pl.col("unknown_qty") > 0)).height,
            "unknown": None if math.isnan(unknown) else unknown,
            "median_multiple": median / price if median is not None else None,
            "bands": bands([price / c for c in costs], weights, supply)}
