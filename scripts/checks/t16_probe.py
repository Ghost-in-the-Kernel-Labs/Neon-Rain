"""T-16's power, measured on the old sample before any new launch is fetched (docs/RESULTS.md's "T-16", R-067): both
models frozen on the old sample's first CUT days, then read by T-16's own code on later launches drawn with
replacement, five creation weeks of them. The holder inputs are T-15's stand-ins (`t15_probe.stand_ins`: seeded noise,
supply in profit carrying the label plus noise of sd `sd`); no real holder feature is read here.
"""
import numpy as np
import polars as pl

from scripts.checks import t15_probe, t16

DAY = 86400
CUT = 148 * DAY  # from the first creation: the last 35 days of the old sample's 183 are the new launches' stand-in
SEEDS = tuple(range(40))
SDS = (None, 2.0, 1.75, 1.5)  # None: no signal
SIZES = (700, 1400)
PLANTED = "BSS_turn_top"  # t15_probe's arm for the turn top


def drawn(rows: pl.DataFrame, launches: pl.DataFrame, since: int, size: int, seed: int) -> tuple[pl.DataFrame, pl.DataFrame]:
    """`size` launches drawn with replacement from those created at or after `since` that have a row: their rows and
    launches, each draw under a name of its own, in name order: the stand-ins' seeded noise falls by row."""
    pool = launches.filter(pl.col("created") >= since).join(rows, on=["chain", "launch_id"], how="semi").sort(
        ["chain", "launch_id"])
    picks = np.random.default_rng([seed, size]).integers(0, pool.height, size)
    copies = pool[picks].with_columns(copy=pl.format("{}#{}", "launch_id", pl.int_range(pl.len())))
    held = copies.select("chain", "launch_id", "copy").join(rows, on=["chain", "launch_id"]).sort(["copy", "t"])
    return tuple(f.drop("launch_id").rename({"copy": "launch_id"}) for f in (held, copies))  # type: ignore[return-value]


def one(rows: pl.DataFrame, launches: pl.DataFrame, horizon: int, sd: float | None, size: int, seed: int) -> dict:
    """One seed: the draw, the stand-ins over the old rows and the drawn ones, the frozen fit, S and the reading."""
    first = int(launches["created"].min())  # type: ignore[arg-type]
    until = first + CUT
    test, made = drawn(rows, launches, until, size, seed)
    old = rows.filter(pl.col("t") + horizon < until)
    both = pl.concat([old, test.select(old.columns)])
    both = t15_probe.stand_ins(both, "absent" if sd is None else PLANTED, seed, sd or 0.0)
    frozen = t16.freeze(both.head(old.height), first, horizon, until)
    new = both.tail(test.height).with_columns(of_high=pl.lit(1.0))
    n = t16.numbers(t16.run(frozen, new, made, until)[t16.METRICS[0]], t16.METRICS[0])
    return {**n._asdict(), "reading": t16.reading(n)}


def probe(rows: pl.DataFrame, launches: pl.DataFrame, horizon: int, seeds: tuple[int, ...] = SEEDS) -> list[dict]:
    """Each size and sd over the seeds: the mean S and how many seeds give each reading."""
    out = []
    for size in SIZES:
        for sd in SDS:
            found = [one(rows, launches, horizon, sd, size, seed) for seed in seeds]
            read = [f["reading"] for f in found]
            out.append({"size": size, "sd": sd, "mean_s": t15_probe.mean_of([f["s"] for f in found]),
                        **{r: read.count(r) for r in t16.READINGS}})
    return out
