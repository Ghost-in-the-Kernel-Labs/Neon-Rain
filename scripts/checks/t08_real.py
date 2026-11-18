"""T-08's real inputs (TODO 10.4 (b) to (d); R-045 (b), R-052 (B) 11 and (C) 2, R-053): `real_inputs` builds
`scripts.checks.t08.Inputs` from the universe's windows (`labelpass.read_windows`), the labelling pass's
`launches_labelled.parquet`, SOL's USD series and the holders' histories (`historyfetch`'s `wallets` and
`wallet_trades`, one folder per holder window). `scripts/t08.py real` assembles, checks and counts; it runs T-08
only with `--run` and a trials path (R-052 (C) 8: the real file is written once).

- The market (TKH-03): the windows' frames restricted to the launches the pass priced (`price_state` `ok`), with
  the pass's `end` and `end_kind`; the series cut at `observed_until` (the launches' latest); `check_token_market`
  run on it. A launch whose transfers are incomplete (`t08_incomplete.incomplete`: TKH-04 would refuse its
  ledger at a cell the run builds) is left out whole before that check (R-057 as amended 2026-11-18, NR-F-22),
  counted under `left_out` (`incomplete_transfers`, `incomplete_transfers_entries`), never under `refused`, since
  a refusal returns no inputs. Without the labels, or with a series that does not cover the universe's launches (first `created` to
  last `observed_until` plus the pass's `QUOTE_SLACK`), it refuses (NotReady): T-08 runs only after the series and
  the labelling pass are complete (R-052 (B) 11).
- The entries (R-045 (b) as amended): every fetched wallet of a holder window (every window since 2026-11-18) whose launch
  is in the market and whose address is not labelled (R-057 (1): the `contract` is left out, counted
  `labelled_address`, never refused), with `capped` and `history_from` as fetched. A wallet from another window, outside the hashed
  subsample, or whose `first_buy_time` is not the second of its first buy in the market's swaps is refused
  (ValueError: misaligned frames); a wallet whose launch the market left out is counted, not kept.
- The history: each entry's own trades (`wallet_trades` rows of its `entry_launch_id`) from its `history_from` on,
  `token` the mint traded. Every row must be strictly earlier than the entry's first buy here (TKH-01's order on one
  chain), else StampRefused (R-052 (C) 2). The fetch asked for `blockTime` strictly before that second, so a
  refusal means misaligned frames; such a row is never trimmed away silently.
Pure functions of frames and files given: no clock, no network.
"""
import hashlib
from datetime import date
from pathlib import Path
from statistics import median
from typing import NamedTuple

import polars as pl

from neonrain.chain.windows import holder_sampled, windows
from neonrain.harness.market import LayoutRefused, StampRefused
from neonrain.tokenharness import split
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import LABELS, LAUNCHES, QUOTE_USD, TokenMarket, check_token_market, strictly_earlier
from scripts.checks import historyfetch, labelpass, launchfetch, t08, t08_incomplete, t08_lines
from scripts.checks.t08 import MIN_PAST, Inputs, first_buys, past_positions

ENTRY = {"chain": pl.String, "launch_id": pl.String, "holder_id": pl.String, "capped": pl.Boolean,
         "history_from": pl.Int64}
HISTORY = {"chain": pl.String, "launch_id": pl.String, "holder_id": pl.String, "token": pl.String, "time": pl.Int64,
           "height": pl.Int64, "index": pl.Int64, "side": pl.String, "token_amount": pl.Float64}
NO_LABELS = ("no launches_labelled.parquet: the labelling pass (scripts/chain/label.py) has not run, so the launches "
             "have no end labels (R-052 (B) 11)")
Key = tuple[str, str, str]
# R-057 (4): exactly these under --run: the two index files, the --quote and --labels files (hashed by the CLI) and
# the market's labels frame (hashed here, `labels_hash`)
MANIFEST_KEYS = ("universe_index", "histories_index", "quote_usd", "launches_labelled", "address_labels")


class NotReady(Exception):
    """An input T-08 needs is missing or incomplete; the message says which (R-052 (B) 11)."""


class Histories(NamedTuple):
    """The holder windows' frames, concatenated: `wallets` (historyfetch.WALLETS and `day_index`) and `trades`."""

    wallets: pl.DataFrame
    trades: pl.DataFrame


def read_histories(folder: Path) -> Histories:
    """Every holder window under `folder` with a counts.json; one cut by `--limit-wallets` is NotReady."""
    wallets, trades = [], []
    for day in labelpass.finished_days(folder):
        where = launchfetch.window_folder(folder, day)
        if not historyfetch.is_done(where):
            raise NotReady(f"{where}: a pilot window cut by --limit-wallets; fetch it whole first")
        wallets.append(pl.read_parquet(where / "wallets.parquet").with_columns(day_index=pl.lit(day, pl.Int64)))
        trades.append(pl.read_parquet(where / "wallet_trades.parquet").select(list(historyfetch.TRADES)))
    if not wallets:
        raise NotReady(f"{folder}: no holders' history window")
    return Histories(pl.concat(wallets), pl.concat(trades))


def entries(wallets: pl.DataFrame, swaps: pl.DataFrame,
            labelled: frozenset[str] = frozenset()) -> tuple[pl.DataFrame, dict[str, int]]:
    """The wallet-entries (ENTRY's columns) of the fetched wallets whose launch has swaps in `swaps` and whose
    address is not in `labelled` (R-057 (1): a labelled address is no holder, TKH-04), in the wallets' order, and the
    counts of those left out; refusals as the module docstring says."""
    holder_days = set(windows().filter(pl.col("holder_window"))["day_index"].to_list())
    chain_of = dict(swaps.select("launch_id", "chain").unique().iter_rows())
    firsts = first_buys(swaps)
    rows, left = [], {"launch_not_in_market": 0, "labelled_address": 0}
    for day, who, launch, first_time, start, capped in wallets.select(
            "day_index", "wallet", "launch_id", "first_buy_time", "history_from", "capped").iter_rows():
        if day not in holder_days:
            raise ValueError(f"T-08: window {day} is not a holder window (R-045 (b) as amended 2026-11-18: every window of the sample)")
        if not holder_sampled(who):
            raise ValueError(f"T-08: {who} (window {day}) is not in the hashed subsample of holders (R-045 (b))")
        if who in labelled:
            left["labelled_address"] += 1
            continue
        chain = chain_of.get(launch)
        if chain is None:
            left["launch_not_in_market"] += 1
            continue
        first = firsts.get((chain, launch, who))
        if first is None or first[0] != first_time:
            raise ValueError(f"T-08: {who} in {launch}: its first buy in the market is {first}, the history was "
                             f"fetched before {first_time}")
        rows.append((chain, launch, who, capped, start))
    return pl.DataFrame(rows, schema=ENTRY, orient="row"), left


def addresses(labels: pl.DataFrame) -> frozenset[str]:
    """The labelled addresses, any class."""
    return frozenset(labels["address"].to_list())


def contract_swaps(swaps: pl.DataFrame, labels: pl.DataFrame, launches: pl.DataFrame) -> dict:
    """R-057 (1) item 5: the swaps whose holder is labelled `contract` (kept in `swaps`: real prints), their share of
    all swaps, and the latest age of one (its time minus its launch's `created`; None when there is none)."""
    contracts = labels.filter(pl.col("class") == "contract").select("chain", pl.col("address").alias("holder_id"))
    mine = swaps.join(contracts, on=["chain", "holder_id"]).join(launches.select("chain", "launch_id", "created"),
                                                                  on=["chain", "launch_id"])
    ages = mine["time"] - mine["created"]
    return {"swaps": mine.height, "of": swaps.height, "share": mine.height / swaps.height if swaps.height else 0.0,
            "latest_age": int(ages.max()) if mine.height else None}  # type: ignore[arg-type]


def history(trades: pl.DataFrame, found: pl.DataFrame, swaps: pl.DataFrame) -> pl.DataFrame:
    """Each entry's own trades from its `history_from` on (HISTORY's columns, in place order); StampRefused on the
    first row not strictly earlier than its entry's first buy here (R-052 (C) 2)."""
    own = trades.rename({"wallet": "holder_id", "launch_id": "token"}).rename({"entry_launch_id": "launch_id"})
    kept = (own.join(found.select("chain", "launch_id", "holder_id", "history_from"), on=["launch_id", "holder_id"])
            .filter(pl.col("time") >= pl.col("history_from")).select(list(HISTORY)).cast(HISTORY)
            .sort("chain", "launch_id", "holder_id", "time", "height", "index", *t08.PLACE_TIES))  # J-125
    firsts = first_buys(swaps)
    for c, ln, h, _, time, height, index, *_ in kept.iter_rows():
        first = firsts[(c, ln, h)]
        if not strictly_earlier(time, (c, height, index), first[0], (c, *first[1:])):
            raise StampRefused(f"T-08: {h} in {ln}: a history row at {(time, height, index)} is not strictly earlier "
                               f"than its first buy here {first} (R-052 (C) 2)")
    return kept


def short_series(launches: pl.DataFrame, quote: pl.DataFrame) -> str | None:
    """Why the series does not cover the launches (first created to last observed_until plus QUOTE_SLACK), or None."""
    first, last = launches["created"].min(), launches["observed_until"].max()
    if quote.height and quote["time"].min() <= first and quote["time"].max() + labelpass.QUOTE_SLACK >= last:
        return None
    span = f"{quote['time'].min()} to {quote['time'].max()}" if quote.height else "empty"
    return (f"the SOL/USD series spans {span}, the universe's launches {first} to {last}: the series is not "
            "complete (R-052 (B) 11)")


def readiness(frames: labelpass.Frames, labelled: pl.DataFrame | None, quote: pl.DataFrame) -> list[str]:
    """Every reason the market cannot be built yet; empty when it can."""
    return [r for r in (None if labelled is not None else NO_LABELS, short_series(frames.launches, quote)) if r]


def market(frames: labelpass.Frames, labelled: pl.DataFrame | None, quote: pl.DataFrame) -> TokenMarket:
    """The TokenMarket of the priced launches whose transfers are complete (the module docstring), checked by
    `check_token_market`; the whole priced market is checked first, since the predicate reads a checked market."""
    reasons = readiness(frames, labelled, quote)
    if reasons or labelled is None:
        raise NotReady("T-08: " + "; ".join(reasons))
    ok = labelled.filter(pl.col("price_state") == "ok")
    picked = labelpass.pick(frames, ok["launch_id"])
    launches = ok.select(list(LAUNCHES)).cast(LAUNCHES).sort("chain", "launch_id")  # type: ignore[arg-type]
    until = int(launches["observed_until"].max())  # type: ignore[arg-type]
    built = TokenMarket(launches, picked.venues, picked.swaps, picked.transfers, frames.labels.select(list(LABELS)),
                        quote.filter(pl.col("time") <= until), until)
    check_token_market(built)
    kept = t08_incomplete.without(built, t08_incomplete.incomplete(built, tg.TargetConfig()))
    check_token_market(kept)
    return kept


def real_inputs(frames: labelpass.Frames, held: Histories, labelled: pl.DataFrame | None, quote: pl.DataFrame,
                manifest: dict[str, str]) -> Inputs:
    """What T-08's real run reads: the market, the entries in it and their histories; the manifest given, with
    `address_labels` (the market's labels frame, `labels_hash`) added."""
    built = market(frames, labelled, quote)
    found, _ = entries(held.wallets, built.swaps, addresses(built.labels))
    return Inputs(built, found, history(held.trades, found, built.swaps),
                  {**manifest, "address_labels": labels_hash(built.labels)})


def manifest_problems(keys: list[str]) -> list[str]:
    """Why `keys` is not exactly MANIFEST_KEYS (R-057 (4)): each key missing, given twice or extra; empty when it is."""
    missing = [f"missing manifest key {k}" for k in MANIFEST_KEYS if k not in keys]
    twice = [f"manifest key {k} given twice" for k in MANIFEST_KEYS if keys.count(k) > 1]
    return missing + twice + [f"extra manifest key {k}" for k in keys if k not in MANIFEST_KEYS]


def labels_hash(labels: pl.DataFrame) -> str:
    """SHA-256 of the labels frame as sorted `chain,address,class` lines, each ended by a newline (R-057 (4))."""
    lines = sorted(f"{c},{a},{k}\n" for c, a, k in labels.select("chain", "address", "class").iter_rows())
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def verify(folder: Path, index_path: Path, files: tuple[str, ...]) -> None:
    """Every file of every finished window under `folder` against its SHA-256 in `index_path` (day, file, hash
    lines); NotReady on the first with no row or another hash (R-057 (4): checked before the run, refused on a
    mismatch)."""
    index = launchfetch.read_index(index_path)
    for day in labelpass.finished_days(folder):
        for name in files:
            path = launchfetch.window_folder(folder, day) / name
            want = index.get(day, {}).get(name)
            if want is None:
                raise NotReady(f"T-08: {path} has no row in the index {index_path}")
            if sha256(path) != want:
                raise NotReady(f"T-08: {path} does not match its hash in the index {index_path}")


def past_counts(found: pl.DataFrame, rows: pl.DataFrame, swaps: pl.DataFrame) -> dict[Key, int]:
    """Each entry's past positions (`t08.past_positions`, the entry's own token left out)."""
    firsts, trades = first_buys(swaps), {}
    for c, ln, h, *rest in rows.sort("time", "height", "index").iter_rows():
        trades.setdefault((c, ln, h), []).append(tuple(rest))
    return {key: len(past_positions([r for r in trades.get(key, []) if r[0] != key[1]], firsts[key][0]))
            for key in found.select("chain", "launch_id", "holder_id").iter_rows()}


def summary(found: pl.DataFrame, rows: pl.DataFrame, swaps: pl.DataFrame) -> dict:
    """The counts before a run, by stratum: entries, scored (at least MIN_PAST past positions), their launches,
    their distinct wallets and their median past positions (R-053 (4) cites the uncapped 7; corrected 2026-11-16,
    R-057 (2): a scratch count with no command, and this rule gives 20)."""
    past = past_counts(found, rows, swaps)
    capped = {(c, ln, h): flag for c, ln, h, flag in found.select("chain", "launch_id", "holder_id", "capped").iter_rows()}
    out: dict = {"launches": found["launch_id"].n_unique(), "entries": found.height, "history_rows": rows.height}
    for name, flag in (("uncapped", False), ("capped", True)):
        mine = {k: n for k, n in past.items() if capped[k] == flag}
        scored = {k: n for k, n in mine.items() if n >= MIN_PAST}
        out[name] = {"entries": len(mine), "scored": len(scored), "launches": len({k[1] for k in scored}),
                     "wallets": len({k[2] for k in scored}),
                     "median_past": float(median(scored.values())) if scored else None}
    return out


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assemble(windows_dir: Path, histories_dir: Path, quote_path: Path, labels_path: Path | None,
             manifest: dict[str, str], indexes: tuple[Path | None, Path | None] = (None, None)
             ) -> tuple[dict, Inputs | None]:
    """The dry assembly's report (the counts over every window's launches, what it refuses on) and the inputs when
    nothing is refused. A missing series file is an empty series. With `indexes` (the universe's, the histories'),
    the window files are first checked against them (`verify`)."""
    for folder, index, files in zip((windows_dir, histories_dir), indexes, (launchfetch.FILES, historyfetch.FILES)):
        if index is not None:
            verify(folder, index, files)
    frames, held = labelpass.read_windows(windows_dir), read_histories(histories_dir)
    quote = labelpass.read_quote(quote_path) if quote_path.exists() else pl.DataFrame(schema=QUOTE_USD)
    labelled = pl.read_parquet(labels_path) if labels_path is not None and labels_path.exists() else None
    found, left = entries(held.wallets, frames.swaps, addresses(frames.labels))
    report = {"windows": len(frames.counts), "history_windows": int(held.wallets["day_index"].n_unique()),
              "all_launches": frames.launches.height, "left_out": left,
              "contract_swaps": contract_swaps(frames.swaps, frames.labels, frames.launches),
              "before_labels": summary(found, history(held.trades, found, frames.swaps), frames.swaps),
              "refused": readiness(frames, labelled, quote)}
    if report["refused"]:
        return report, None
    inputs = real_inputs(frames, held, labelled, quote, manifest)
    gone = left_out_launches(labelled, inputs.market.launches)
    report["left_out"] |= {"incomplete_transfers": [ln for _, ln in gone],
                           "incomplete_transfers_entries": t08_incomplete.entry_counts(found, gone)}
    report["market"] = summary(inputs.entries, inputs.history, inputs.market.swaps)
    report["market_contract_swaps"] = contract_swaps(inputs.market.swaps, inputs.market.labels, inputs.market.launches)
    report["refused"], report["ledgers"], report["phantom"] = dry_run(inputs)
    return report, None if report["refused"] else inputs


def left_out_launches(labelled: pl.DataFrame, kept: pl.DataFrame) -> list[tuple[str, str]]:
    """The priced launches `market` left out (their transfers incomplete), sorted by (chain, launch_id)."""
    priced = labelled.filter(pl.col("price_state") == "ok").select("chain", "launch_id")
    return sorted(priced.join(kept.select("chain", "launch_id"), on=["chain", "launch_id"], how="anti").iter_rows())


def dry_run(inputs: Inputs) -> tuple[list[str], dict | None, dict | None]:
    """The run's own path up to the fit (R-057 as amended 2026-11-18 (6)): every kept launch's ledger at every
    cell the run builds (`targets.labels` at `TargetConfig()`, as `t08.run` calls it), then the phantom-holder upper
    bound over the uncapped scored rows (`t08_incomplete.phantom_bound`). A refusal is named and stops it: no inputs."""
    config = tg.TargetConfig()
    try:
        labels = tg.labels(inputs.market, config)
    except LayoutRefused as refused:
        return [f"T-08: the harness refused a kept launch's ledger: {refused}"], None, None
    rows, _ = t08.coordinates(inputs, labels, config.H)
    market = inputs.market
    phantoms = t08_incomplete.never_falls(inputs.entries, market.swaps, market.transfers)
    ledgers = {"launches": labels.cells.select("chain", "launch_id").unique().height, "cells": labels.cells.height}
    return [], ledgers, t08_incomplete.phantom_bound(rows, phantoms)


# R-051, R-053: the real run takes the token harness's documented defaults (TKH-08's H, TKH-13's spans); the
# settings named in Precision 11 and pinned by test_t08_real (TargetConfig() and these; E = H, no embargo key)
# Decision: R-057 (3)
REAL_SPANS = {"design": split.DESIGN, "min_train": split.MIN_TRAIN, "step": split.STEP}


def run_once(inputs: Inputs, trials: Path, day: date, left_out: dict) -> list[int]:
    """T-08's real run, once: both models, then their lines written to `trials` (`t08_lines.write`), every note
    carrying `incomplete_transfers=` and `incomplete_entries=` from the dry report's `left_out` (R-057 as amended
    2026-11-18 (2)); ValueError when the manifest's keys are not exactly MANIFEST_KEYS (R-057 (4))."""
    problems = manifest_problems(list(inputs.manifest))
    if problems:
        raise ValueError("T-08: " + "; ".join(problems))
    extra = t08_incomplete.notes(left_out)
    config = tg.TargetConfig()
    found = t08.run(inputs, config, REAL_SPANS)
    runs = t08_lines.hashes(config, REAL_SPANS, split.GROUPS, t08.SHRINK, inputs.manifest)
    return t08_lines.write(trials, found, day=day, horizon=config.H, runs=runs, extra=extra)
