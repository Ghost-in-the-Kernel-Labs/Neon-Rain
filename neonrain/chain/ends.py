"""A pump.fun launch's end (R-049 (a) and (b)): dead or alive at its fixed age, never rugged.

Pure functions of the token harness's frames (docs/TOKENHARNESS.md, TKH-03): no clock, no network. `qualifying_swaps`
applies TKH-06's rule (a swap's USD price; it qualifies on the venue active at its time and at worth at least `q_min`
USD). This module is self-contained on purpose: `chain` may import nothing of ours (docs/modules.json), so the rule is
written again here and `test/test_chain_ends.py` holds that it gives the same swaps as `neonrain.tokenharness.price`.
"""
import polars as pl

Q_MIN = 20.0  # USD; R-049 (b) and TKH-06: a swap worth less is dust and keeps nothing alive
H = 86_400  # seconds; R-049 (b): the last stretch before `observed_until` in which a launch must still trade
RUGGED_BY_CONSTRUCTION = 0  # R-049 (a): the curve has no liquidity provider, so no pump.fun launch is rugged
LAUNCH = ["chain", "launch_id"]
PLACE = ["height", "index"]


def qualifying_swaps(swaps: pl.DataFrame, venues: pl.DataFrame, quote_usd: pl.DataFrame, q_min: float) -> pl.DataFrame:
    """Every swap with `price` (USD per token, null without a USD quote then) and `qualifies` (TKH-06), sorted by
    launch and place (height, index). A swap's quote asset is its venue's; its USD price is the last `quote_usd` row
    at or before its time; the venue active at its time is the last one whose `start` is at or before it."""
    own = venues.select(*LAUNCH, "venue_id", "quote_asset")
    active = venues.select(*LAUNCH, pl.col("start").alias("time"), pl.col("venue_id").alias("active_venue")).sort("time")
    usd = quote_usd.select("quote_asset", "time", "usd").sort("time")
    joined = swaps.join(own, on=[*LAUNCH, "venue_id"], how="left").sort("time")
    joined = joined.join_asof(usd, on="time", by="quote_asset", check_sortedness=False).join_asof(active, on="time", by=LAUNCH, check_sortedness=False)
    worth = pl.col("quote_amount") * pl.col("usd")
    return joined.with_columns(
        price=pl.col("quote_amount") / pl.col("token_amount") * pl.col("usd"),
        qualifies=(pl.col("usd").is_not_null() & (pl.col("active_venue") == pl.col("venue_id")) & (worth >= q_min)).fill_null(False),
    ).sort(*LAUNCH, *PLACE)


def last_times(launches: pl.DataFrame, priced: pl.DataFrame) -> pl.DataFrame:
    """Per launch: `last_any`, the time of its last swap, and `last_qual`, that of its last qualifying swap at or
    before its own `observed_until` (null when it has none)."""
    seen = priced.join(launches.select(*LAUNCH, "observed_until"), on=LAUNCH)
    inside = pl.col("qualifies") & (pl.col("time") <= pl.col("observed_until"))
    return seen.group_by(LAUNCH).agg(last_any=pl.col("time").max(), last_qual=pl.col("time").filter(inside).max())


# R-049 (b): dead = no qualifying swap in (observed_until - h, observed_until], or none ever; else alive
def ends(launches: pl.DataFrame, venues: pl.DataFrame, swaps: pl.DataFrame, quote_usd: pl.DataFrame,
         q_min: float = Q_MIN, h: int = H) -> pl.DataFrame:
    """`launches` with `end` and `end_kind` set. Dead: no qualifying swap in the last `h` seconds before the launch's
    `observed_until` (a swap exactly `h` before it is outside), or none ever; its `end` is the time of its last swap
    of any size or venue (`created` when it has none). Alive: `end` null. Never `rugged` (R-049 (a))."""
    priced = qualifying_swaps(swaps, venues, quote_usd, q_min)
    joined = launches.join(last_times(launches, priced), on=LAUNCH, how="left")  # with_columns below replaces any end
    dead = pl.col("last_qual").is_null() | (pl.col("last_qual") <= pl.col("observed_until") - h)
    labelled = joined.with_columns(
        end=pl.when(dead).then(pl.coalesce("last_any", "created")).cast(pl.Int64),
        end_kind=pl.when(dead).then(pl.lit("dead")).otherwise(pl.lit("alive")),
    )
    columns = [*launches.columns, *[name for name in ("end", "end_kind") if name not in launches.columns]]
    return labelled.select(columns)


def end_counts(labelled: pl.DataFrame) -> dict[str, int]:
    """How many launches are alive, dead and rugged; rugged is 0 by construction on pump.fun (R-049 (a))."""
    kinds = labelled["end_kind"]
    return {"alive": int((kinds == "alive").sum()), "dead": int((kinds == "dead").sum()),
            "rugged": RUGGED_BY_CONSTRUCTION}
