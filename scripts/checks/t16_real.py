"""T-16 on the real data (docs/RESULTS.md's "T-16", R-067): `prepare` labels the new windows and joins the two USD
series; `old_rows` and `new_rows` are the live cells with every input; `assemble` checks the new ones and counts them,
with no fit and no rate of the target; `run_once` freezes the models on the old rows, reads the new ones and writes
Precision 16's two lines. The reading, the labels and the inputs are T-15's code. No clock, no network.
"""
from datetime import date
from pathlib import Path

import polars as pl

from neonrain.tokenharness import price as px
from neonrain.tokenharness import scoring, split, trials
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket
from scripts.checks import labelpass, t07, t07_real, t08_real, t15, t15_real, t16, t16_fetch

HORIZON = tg.TargetConfig().H


def joined(old: pl.DataFrame, new: pl.DataFrame) -> pl.DataFrame:
    """The old USD series and the new one that follows it, a time in both taken from the old."""
    return pl.concat([old, new.filter(pl.col("time") > old["time"].max())]).sort("time")


def prepare(windows_dir: Path, old_quote: Path, new_quote: Path, out: Path) -> dict:
    """Labels the new windows (R-049, `labelpass.label`) on the joined series and writes `launches_labelled.parquet`
    and `quote.parquet` into `out`; NotReady when a window is missing or the series does not cover the launches."""
    done = labelpass.finished_days(windows_dir)
    if done != t16_fetch.table()["day_index"].to_list():
        raise t08_real.NotReady(f"T-16: {len(done)} of {t16_fetch.table().height} windows are fetched")
    frames = labelpass.read_windows(windows_dir)
    quote = joined(labelpass.read_quote(old_quote), labelpass.read_quote(new_quote))
    short = t08_real.short_series(frames.launches, quote)
    if short:
        raise t08_real.NotReady(f"T-16: {short}")
    labelled = labelpass.label(frames, quote).launches
    out.mkdir(parents=True, exist_ok=True)
    labelled.write_parquet(out / "launches_labelled.parquet")
    quote.write_parquet(out / "quote.parquet")
    return {"windows": len(done), "launches": labelled.height,
            "priced": labelled.filter(pl.col("price_state") == "ok").height}


def of_high(market: TokenMarket, cells: pl.DataFrame) -> pl.DataFrame:
    """At each live cell among `cells`, the price over the launch's highest qualifying print up to t."""
    wanted: dict[tuple, list[int]] = {}
    for c, ln, t in cells.select(scoring.CELL_KEY).iter_rows():
        wanted.setdefault((c, ln), []).append(t)
    rows = []
    for launch in px.launches(market):
        times, prices = px.qualifying(launch)
        for t in wanted.get((launch.chain, launch.launch_id), []):
            seen = [p for s, p in zip(times, prices) if s <= t]
            rows.append((launch.chain, launch.launch_id, t, seen[-1] / max(seen)))
    schema = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, "of_high": pl.Float64}
    return pl.DataFrame(rows, schema=schema, orient="row")


def with_holders(given: t15_real.Base) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The live cells with every input of (b), and those inputs alone as built."""
    held = t15_real.inputs_of(given.market, given.rows)
    return given.rows.join(held.drop(t15.ACTIVITY), on=scoring.CELL_KEY, how="left").sort(scoring.CELL_KEY), held


def seen(old: pl.DataFrame, new: pl.DataFrame) -> list[str]:
    """Why the new launches are not new: one is in the old sample, or was created outside the 35 days."""
    end = t16.FIRST_NEW + t16_fetch.DAYS * 86400
    both = new.join(old, on=["chain", "launch_id"]).height
    out = new.filter((pl.col("created") < t16.FIRST_NEW) | (pl.col("created") >= end)).height
    return ([f"T-16: {both} launches are in the old sample"] if both else []) + (
        [f"T-16: {out} launches were created outside the new days"] if out else [])


def counts(rows: pl.DataFrame, launches: pl.DataFrame, groups: int = split.GROUPS) -> dict:
    """What the run would read, with no fit and no rate of the target."""
    grid = t16.placed(rows, launches, t16.FIRST_NEW, groups).group_by(["week", "group"]).agg(
        pl.col("launch_id").n_unique())
    return {"live_cells": rows.height, "launches": scoring.launches_in(rows), "grid_cells": grid.height,
            "grid_cells_under_floor": grid.filter(pl.col("launch_id") < t07.MIN_CELL_LAUNCHES).height,
            "nulls": {n: rows[n].null_count() for n in t15.INPUTS["holders"]},
            "high_cells": rows.filter(pl.col("of_high") >= t16.HIGH).height,
            "undecided_by_count": scoring.launches_in(rows) < t16.MIN_LAUNCHES}


def assemble(old: t15_real.Base, new: t15_real.Base) -> tuple[dict, pl.DataFrame | None]:
    """The dry report, and the new live cells with every input and `of_high` when nothing is refused."""
    rows, held = with_holders(new)
    rows = rows.join(of_high(new.market, rows), on=scoring.CELL_KEY, how="left").sort(scoring.CELL_KEY)
    refused = seen(old.market.launches, new.market.launches) + t15_real.leaks(new.market, held)
    report = {**counts(rows, new.market.launches), "incomplete_transfers": new.incomplete, "refused": refused}
    return report, None if refused else rows


# Decision: R-067, Precision 16 (each line's note, in Precision 15's order)
def lines(found: dict[str, t15.Run], incomplete: int) -> list[tuple]:
    """The two trials lines: (metric, week-axis mean, dispersion, note)."""
    out: list[tuple] = []
    for metric, one in found.items():
        own = t15.spread(one, metric, "skill_a").folds
        skill = "undefined" if own is None else f"{own.mean:.4f}"
        nulls = sum(c.null_holders for c in one.grid[metric].values())
        note = (f"folds={one.folds}; live_cells={one.scored.height}; launches={scoring.launches_in(one.scored)}; "
                f"positive_launches={t16.positives(one)}; "
                f"largest_launch_share={t15_real.largest_share(one.scored):.4f}; skill_a={skill}; "
                f"null_holders={nulls}; equal_labels=0; incomplete_transfers={incomplete}")
        s = t15.spread(one, metric)
        out.append((metric, s.folds.mean, s, note) if s.folds else
                   (metric, None, None, f"{note}; undefined: no (week, group) cell defined (Precision 16)"))
    return out


def config_hash(manifest: dict[str, str]) -> str:
    """The run's config hash (TKH-22): every constant of the frozen fit and of the new sample is in it."""
    common = {"live": t15.LIVE, "lookback": t07.LOOKBACK, "window": t07.WINDOW, "penalty": t07.PENALTY,
              "iterations": t07.ITERATIONS, "tolerance": t07.TOLERANCE, "quantiles": list(t07.QUANTILES),
              "age_quantiles": list(t16.AGE_QUANTILES), "min_edge_cells": t07.MIN_EDGE_CELLS,
              "min_cell_launches": t07.MIN_CELL_LAUNCHES, "high": t16.HIGH, "target": t16.TARGET,
              "against": list(t15.ACTIVITY)}
    layout = {"groups": split.GROUPS, "design": split.DESIGN, "train_until": t16.FIRST_NEW, "week": t16.WEEK,
              "seeds": list(t16_fetch.SEEDS), "first_day": t16_fetch.FIRST_DAY, "days": t16_fetch.DAYS}
    return trials.config_hash(inputs=t15.INPUTS["holders"], target=tg.TargetConfig()._asdict(), split=layout,
                              model_name="holders_frozen", hyperparameters=common, data_manifest=manifest)


def manifest_of(old: t15_real.Base, new: t15_real.Base, files: dict[str, str]) -> dict[str, str]:
    """T-07's four manifest keys for each sample, `old_` and `new_`; ValueError when a file's hash is missing."""
    whole = {**files, "old_address_labels": t08_real.labels_hash(old.market.labels),
             "new_address_labels": t08_real.labels_hash(new.market.labels)}
    wanted = {f"{side}_{key}" for side in ("old", "new") for key in t07_real.MANIFEST_KEYS}
    if set(whole) != wanted:
        raise ValueError(f"T-16: the manifest's keys differ from the rule's: {sorted(set(whole) ^ wanted)}")
    return whole


def result(found: t15.Run, metric: str) -> dict:
    """One metric's numbers, each group's mean, both models' REL, the target's rate and the largest launch's share."""
    n = t16.numbers(found, metric)
    beside = {name: t15.spread(found, metric, name).folds for name in ("skill_a", "rel_a", "rel_b")}
    return {**n._asdict(), "group_means": t15.group_means(found, metric), "rate": found.scored[t16.TARGET].mean(),
            "largest_launch_share": t15_real.largest_share(found.scored),
            "distrust_first": n.s is not None and n.s > 0.15, **{k: v and v.mean for k, v in beside.items()}}


def run_once(old: t15_real.Base, new: t15_real.Base, rows: pl.DataFrame, files: dict[str, str], path: Path,
             day: date) -> dict:
    """T-16's real run, once: the frozen fit on the old sample, the new launches `rows` read, the two lines written to
    `path`; the first metric's reading is the verdict, the second only stands beside it."""
    run_hash = config_hash(manifest_of(old, new, files))
    frozen = t16.freeze(with_holders(old)[0], split.first_created(old.market.launches), HORIZON)
    found = t16.run(frozen, rows, new.market.launches)
    counted = t15_real.write(path, lines(found, new.incomplete), run_hash, day, HORIZON)
    verdict = t16.reading(t16.numbers(found[t16.METRICS[0]], t16.METRICS[0]))
    return {"reading": verdict, "trained_on": frozen.cells, "trials_so_far": counted,
            **{metric: result(one, metric) for metric, one in found.items()}}
