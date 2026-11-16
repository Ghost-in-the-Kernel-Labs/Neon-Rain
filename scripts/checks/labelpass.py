"""The labelling pass (TODO 10.1, R-049, R-050): the fetched windows to the end labels, the rugs and the month counts.

Reads window folders written by `scripts/checks/launchfetch.py` (`day_NNN/` with `launches`, `venues`, `swaps`,
`transfers`, `labels`, `creates` as Parquet and `counts.json`; a folder without `counts.json` is not finished and is
not read) and SOL's USD series (`quote_asset`, `time`, `usd`; R-050), and gives:

- `launches_labelled`: every kept launch with `end` and `end_kind` by `neonrain.chain.ends.ends`, and `price_state`:
  `ok`, `no_sol_venue` (no venue quoted in an asset the series prices) or `no_usd_price` (its observation reaches
  outside the series, which `ends` would read at a stale price). R-050's `dropped_no_quote` is the two together; only
  `ok` launches are counted dead or alive and only they are given to the rugs.
- `rugs`: `neonrain.chain.rugs.rugs` of the `ok` launches, each launch's insider set being `rugs.insiders` of its
  creator (`creates`) and its create buyers: the holders of swaps whose `height` is the create's and whose
  `index // 1000` is its `transaction_index` (R-049 (c)); on Avalanche the holders of the launch's curve buys at the
  create's height (`create_block_buyers`, R-058 (2) as amended 2026-11-16: a superset of the create transaction's).
- `month_counts`: by creation month (UTC) the launches found, kept, left out (by reason), the ones without a price,
  dead, alive, rugged (0 by construction), the rugs by kind and by insider, and the fetcher's skipped events (counts.json
  is per window, so a window's counts go to the month of its start); and `design_rates`, R-049 (e)'s share of the
  design slice's launches with each rug kind (the first `DESIGN_DAYS` days of the sample, TKH-13).
Avalanche (R-058 (2)): `read_batches` reads the census batches (`batch_<first id>/`, the same six frames), each file
checked against its index hash, refuses on any catch of R-058 (1)'s mint rule, and gives `month_counts` a table by
which a batch's fetcher counts go to its first launch's creation month; `label` takes Avalanche's create buyers by
block, and `month_counts` gains `create_block` (the launches with any create-block buy, and with more than one
create-block buyer: the only ones where the superset can differ); `rugs` and `ends` are the same.
Pure functions of frames and files given: no clock, no network (the R2 fetch is the command's).
"""
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import polars as pl

from neonrain.chain import arena, ends, labels, rugs
from neonrain.chain.windows import SAMPLE_FIRST_DAY, SECONDS_PER_DAY
from scripts.checks import launchfetch, r2store

DESIGN_DAYS = 30  # TKH-13's default design slice D
QUOTE_SLACK = 600  # seconds past the series' last row that an observation may reach (two grid steps of R-050)
KINDS = ("collapse", "insider_dump")
LOW, HIGH = 0.01, 0.50  # R-049 (e): a kind that fires on under 1% or over 50% of the design slice may be retuned
NAMES = tuple(launchfetch.SCHEMAS)
CREATE_INDEX_SPAN = 1000  # a swap's `index` is its transaction's index x 1000 plus its place inside it


class Frames(NamedTuple):
    """The six frames of the windows read, concatenated, and each window's counts.json by day index."""

    launches: pl.DataFrame
    venues: pl.DataFrame
    swaps: pl.DataFrame
    transfers: pl.DataFrame
    labels: pl.DataFrame
    creates: pl.DataFrame
    counts: dict[int, dict]


class Labelled(NamedTuple):
    """The pass's frames: the labelled launches, the rugs and the insider set of each launch."""

    launches: pl.DataFrame
    rugs: pl.DataFrame
    insiders: dict[str, set[str]]


def finished_days(folder: Path) -> list[int]:
    """The day indexes of the `day_NNN` folders under `folder` that hold a counts.json, ascending."""
    found = []
    for path in folder.glob("day_*"):
        if (path / "counts.json").exists() and path.name[4:].isdigit():
            found.append(int(path.name[4:]))
    return sorted(found)


def read_frames(folders: dict[int, Path], check: dict[int, dict[str, str]] | None = None) -> tuple[dict, dict, dict]:
    """The six frames of `folders` (key -> folder, read in key order) concatenated, each one's counts.json by key and
    each one's first launch's creation by key (None with no launch); with `check` (key -> file -> SHA-256, an index),
    every file is first checked against its hash (FetchError on no row or another hash)."""
    parts: dict[str, list[pl.DataFrame]] = {name: [] for name in NAMES}
    counts, firsts = {}, {}
    for key, where in sorted(folders.items()):
        if check is not None:
            check_files(where, check.get(key, {}))
        counts[key] = json.loads((where / "counts.json").read_text())
        for name in NAMES:
            parts[name].append(pl.read_parquet(where / f"{name}.parquet"))
        firsts[key] = parts["launches"][-1]["created"].min()
    joined = {name: pl.concat(parts[name]) if parts[name] else pl.DataFrame(schema=launchfetch.SCHEMAS[name])
              for name in NAMES}
    return joined, counts, firsts


def check_files(where: Path, hashes: dict[str, str]) -> None:
    """Every file of a window or batch against its SHA-256 in the index; FetchError on the first that differs."""
    for name in launchfetch.FILES:
        if hashes.get(name) != hashlib.sha256((where / name).read_bytes()).hexdigest():
            raise launchfetch.FetchError(f"{where / name} has no row in the index or does not match its hash")


def read_windows(folder: Path, days: list[int] | None = None) -> Frames:
    """The finished windows of `folder` (those of `days` when given), their frames concatenated in day order; every
    address minted a launch's tokens other than its curve labelled `contract` (R-057 (1)) unless already labelled."""
    chosen = {d: launchfetch.window_folder(folder, d) for d in finished_days(folder) if days is None or d in days}
    joined, counts, _ = read_frames(chosen)
    mints = joined["transfers"].filter(pl.col("from_id").is_null())
    named = joined["labels"].unique(maintain_order=True)
    known = set(named["address"].to_list())
    found = [r for r in labels.mint_labels(mints.to_dicts(), joined["venues"].to_dicts()) if r["address"] not in known]
    joined["labels"] = pl.concat([named, pl.DataFrame(found, schema=launchfetch.SCHEMAS["labels"])])
    return Frames(**joined, counts=counts)


class CatchError(Exception):
    """R-058 (1): a mint caught on Avalanche; it is not labelled, and the pass returns to the ruling tier with
    `caught` (address -> launches)."""

    def __init__(self, caught: dict[str, int]) -> None:
        super().__init__(f"R-058 (1) caught {len(caught)} address(es) on {sum(caught.values())} launch(es): {caught}")
        self.caught = caught


def finished_batches(folder: Path) -> dict[int, Path]:
    """First id -> folder of the `batch_<first id>` folders under `folder` that hold a counts.json."""
    return {int(p.name[6:]): p for p in folder.glob("batch_*") if p.name[6:].isdigit() and (p / "counts.json").exists()}


# Decision: R-058 (2)
def read_batches(folder: Path, index_path: Path) -> tuple[Frames, pl.DataFrame]:
    """Avalanche's census batches under `folder` (`scripts/checks/avaxframes.py`'s `batch_<first id>/`), each file
    checked against its SHA-256 in `index_path` (FetchError), concatenated in id order, with arena's labels each once
    (no label added: R-058 (1)); CatchError when `labels.unpaired_mints` catches any mint. Also the table that
    `month_counts` reads a batch's counts by (`day_index` its first id, `start` its first launch's creation), so a
    batch's fetcher counts go to its first launch's creation month; FetchError for a batch with no launch, a missing
    index or no finished batch."""
    found = finished_batches(folder)
    if not index_path.is_file() or not found:
        raise launchfetch.FetchError(f"no index file {index_path} or no finished batch under {folder}")
    joined, counts, firsts = read_frames(found, launchfetch.read_index(index_path))
    joined["labels"] = joined["labels"].unique(maintain_order=True)
    caught = labels.caught_unpaired(joined["transfers"].filter(pl.col("from_id").is_null()).to_dicts(),
                                    joined["swaps"].to_dicts(), joined["venues"].to_dicts())
    if caught:
        raise CatchError(caught)
    empty = sorted(key for key, start in firsts.items() if start is None)
    if empty:
        raise launchfetch.FetchError(f"batches {empty} hold no launch: their counts have no creation month")
    table = pl.DataFrame({"day_index": list(firsts), "start": list(firsts.values())},
                         schema={"day_index": pl.Int64, "start": pl.Int64})
    return Frames(**joined, counts=counts), table


def create_buyers(swaps: pl.DataFrame, creates: pl.DataFrame) -> dict[str, set[str]]:
    """launch_id -> the holders of the swaps of its create transaction: same `height`, `index // 1000` equal to the
    create's `transaction_index` (R-049 (c))."""
    keys = creates.select("chain", "launch_id", "height", pl.col("transaction_index").alias("tx"))
    inside = swaps.join(keys, on=["chain", "launch_id", "height"]).filter(pl.col("index") // CREATE_INDEX_SPAN == pl.col("tx"))
    grouped = inside.group_by("launch_id").agg(pl.col("holder_id").unique())
    return {launch: set(holders) for launch, holders in grouped.iter_rows()}


# Decision: R-058 (2), amended 2026-11-16 (ruling 2)
def create_block_buyers(swaps: pl.DataFrame, creates: pl.DataFrame, venues: pl.DataFrame) -> dict[str, set[str]]:
    """launch_id -> the holders of its curve buys (`side` buy on a venue of `kind` curve) whose `height` is its
    create's: Avalanche's frames tie no log to a transaction, and the token does not exist before its create, so
    this is the create transaction's buyers plus any later-transaction buyer of the same block."""
    curves = venues.filter(pl.col("kind") == "curve").select("chain", "launch_id", "venue_id")
    keys = creates.select("chain", "launch_id", "height")
    bought = swaps.filter(pl.col("side") == "buy").join(curves, on=["chain", "launch_id", "venue_id"])
    grouped = bought.join(keys, on=["chain", "launch_id", "height"]).group_by("launch_id").agg(pl.col("holder_id").unique())
    return {launch: set(holders) for launch, holders in grouped.iter_rows()}


def buyers_by_chain(frames: Frames) -> dict[str, set[str]]:
    """The create buyers of every launch in `frames.creates`: Avalanche's by `create_block_buyers`, the others'
    (Solana's) by `create_buyers`."""
    avalanche = pl.col("chain") == arena.CHAIN
    found = create_buyers(frames.swaps, frames.creates.filter(~avalanche))
    found.update(create_block_buyers(frames.swaps, frames.creates.filter(avalanche), frames.venues))
    return found


def create_block_counts(frames: Frames) -> dict[str, int]:
    """R-058 (2) amended: of Avalanche's launches, those with any create-block curve buy and those with more than one
    create-block buyer."""
    found = create_block_buyers(frames.swaps, frames.creates.filter(pl.col("chain") == arena.CHAIN), frames.venues)
    return {"launches_with_buy": len(found), "launches_over_one_buyer": sum(len(b) > 1 for b in found.values())}


def insider_sets(frames: Frames, launches: pl.DataFrame, buyers: dict[str, set[str]]) -> dict[str, set[str]]:
    """launch_id -> `rugs.insiders` of each launch in `launches`, from its creator in `creates` and its create buyers."""
    creators = dict(frames.creates.select("launch_id", "creator").iter_rows())
    swaps = frames.swaps.partition_by("launch_id", as_dict=True)
    moves = frames.transfers.partition_by("launch_id", as_dict=True)
    none_s, none_t = frames.swaps.clear(), frames.transfers.clear()
    found = {}
    for launch in launches["launch_id"]:
        creator = creators.get(launch)
        if creator is None:
            continue
        found[launch] = rugs.insiders(launch, swaps.get((launch,), none_s), moves.get((launch,), none_t),
                                      frames.labels, creator, buyers.get(launch, set()))
    return found


def price_states(launches: pl.DataFrame, venues: pl.DataFrame, quote_usd: pl.DataFrame) -> pl.DataFrame:
    """`launches`' `launch_id` with `price_state`: `no_sol_venue` when no venue's quote asset has a series row,
    `no_usd_price` when the launch's life (`created` to `observed_until`) is not inside the series' first row and
    last row plus `QUOTE_SLACK`, else `ok`."""
    priced = venues.filter(pl.col("quote_asset").is_in(quote_usd["quote_asset"].unique().implode())).select("launch_id").unique()
    first, last = (quote_usd["time"].min(), quote_usd["time"].max()) if quote_usd.height else (0, -1)
    covered = (pl.col("created") >= first) & (pl.col("observed_until") <= last + QUOTE_SLACK)
    state = pl.when(~pl.col("has_venue")).then(pl.lit("no_sol_venue")).when(~covered).then(pl.lit("no_usd_price"))
    return (launches.join(priced.with_columns(has_venue=pl.lit(True)), on="launch_id", how="left")
            .with_columns(has_venue=pl.col("has_venue").fill_null(False))
            .select("launch_id", price_state=state.otherwise(pl.lit("ok"))))


def pick(frames: Frames, launch_ids: pl.Series) -> Frames:
    """The frames restricted to the launches in `launch_ids` (labels and counts kept whole)."""
    def keep(frame: pl.DataFrame) -> pl.DataFrame:
        return frame.filter(pl.col("launch_id").is_in(launch_ids.implode()))

    return frames._replace(launches=keep(frames.launches), venues=keep(frames.venues), swaps=keep(frames.swaps),
                           transfers=keep(frames.transfers), creates=keep(frames.creates))


def label(frames: Frames, quote_usd: pl.DataFrame) -> Labelled:
    """The pass: end labels for every kept launch, rugs for the `ok` ones, the insider set of each of those."""
    done = ends.ends(frames.launches, frames.venues, frames.swaps, quote_usd)
    states = price_states(frames.launches, frames.venues, quote_usd)
    done = done.join(states, on="launch_id", how="left")
    ok = pick(frames, done.filter(pl.col("price_state") == "ok")["launch_id"])
    buyers = buyers_by_chain(ok)
    members = insider_sets(ok, ok.launches, buyers)
    found = rugs.rugs(ok.launches, ok.venues, ok.swaps, ok.transfers, ok.labels, quote_usd, members)
    return Labelled(done, found, members)


def month_of(column: str) -> pl.Expr:
    """The UTC creation month `YYYY-MM` of an epoch-seconds column."""
    return pl.from_epoch(column, time_unit="s").dt.strftime("%Y-%m")


def month_of_time(seconds: int) -> str:
    """The UTC month `YYYY-MM` of one epoch second."""
    return pl.select(pl.from_epoch(pl.lit(seconds), time_unit="s").dt.strftime("%Y-%m")).item()


def window_counts(counts: dict[int, dict], table: pl.DataFrame) -> dict[str, dict]:
    """month -> the fetcher's counts of the windows that start in it: found, left_out (by reason), skipped (by reason)."""
    starts = dict(table.select("day_index", "start").iter_rows())
    months: dict[str, dict] = {}
    for day, count in counts.items():
        row = months.setdefault(month_of_time(starts[day]), {"found": 0, "left_out": Counter(), "skipped": Counter()})
        row["found"] += count["launches_found"]
        row["left_out"].update(count["left_out"])
        row["skipped"].update(count["skipped"])
    return months


def month_rows(done: Labelled, counts: dict[int, dict], table: pl.DataFrame) -> dict[str, dict]:
    """The month table: month -> its counts (see the module docstring), months ascending."""
    launches = done.launches.with_columns(month=month_of("created"))
    rug_months = done.rugs.join(launches.select("launch_id", "month"), on="launch_id")
    fetched = window_counts(counts, table)
    rows = {}
    for month in sorted(set(launches["month"]) | set(fetched)):
        mine = launches.filter(pl.col("month") == month)
        ok = mine.filter(pl.col("price_state") == "ok")
        theirs = rug_months.filter(pl.col("month") == month)
        window = fetched.get(month, {"found": 0, "left_out": Counter(), "skipped": Counter()})
        rows[month] = {
            "found": window["found"], "kept": mine.height, "left_out": dict(window["left_out"]),
            "no_sol_venue": int((mine["price_state"] == "no_sol_venue").sum()),
            "no_usd_price": int((mine["price_state"] == "no_usd_price").sum()),
            **ends.end_counts(ok), **rug_counts(theirs), "skipped": dict(window["skipped"]),
        }
    return rows


def rug_counts(found: pl.DataFrame) -> dict[str, int]:
    """Rows of the rugs frame by kind and by insider flag."""
    out = {f"rugs_{kind}": int((found["kind"] == kind).sum()) for kind in KINDS}
    out["rugs_insider"] = int(found["insider"].sum())
    out["rugs_not_insider"] = found.height - out["rugs_insider"]
    return out


def design_rates(done: Labelled, first_day: str = SAMPLE_FIRST_DAY, days: int = DESIGN_DAYS) -> dict:
    """R-049 (e): over the `ok` launches created in the first `days` days of the sample, the share with each rug kind,
    and whether it is under `LOW` or over `HIGH` (a threshold may then be retuned, once)."""
    first = int(pl.Series([first_day]).str.to_date().dt.epoch("d").item()) * SECONDS_PER_DAY
    inside = done.launches.filter((pl.col("price_state") == "ok") & pl.col("created").is_between(first, first + days * SECONDS_PER_DAY, closed="left"))
    own = done.rugs.filter(pl.col("launch_id").is_in(inside["launch_id"].implode()))
    rates = {}
    for kind in KINDS:
        n = own.filter(pl.col("kind") == kind)["launch_id"].n_unique()
        share = n / inside.height if inside.height else None
        rates[kind] = {"launches": n, "share": share,
                       "outside_band": share is not None and (share < LOW or share > HIGH)}
    return {"days": days, "launches": inside.height, "kinds": rates}


def quote_span(quote_usd: pl.DataFrame) -> dict:
    """First and last row time and row count of the series."""
    empty = quote_usd.height == 0
    return {"rows": quote_usd.height, "first": None if empty else quote_usd["time"].min(),
            "last": None if empty else quote_usd["time"].max()}


def month_counts(frames: Frames, done: Labelled, quote_usd: pl.DataFrame, table: pl.DataFrame) -> dict:
    """The whole month_counts document: months, design rates, the series' span and the windows read."""
    document = {"windows": sorted(frames.counts), "quote": quote_span(quote_usd),
                "months": month_rows(done, frames.counts, table), "design": design_rates(done)}
    if (frames.creates["chain"] == arena.CHAIN).any():
        document["create_block"] = create_block_counts(frames)
    return document


def left_out_cell(reasons: dict[str, int]) -> str:
    """`N (reason n, ...)` or `0`."""
    total = sum(reasons.values())
    return f"{total} ({', '.join(f'{k} {v}' for k, v in sorted(reasons.items()))})" if total else "0"


def table_row(month: str, row: dict) -> str:
    """One Markdown row of the month table."""
    cells = [month, row["found"], row["kept"], left_out_cell(row["left_out"]), row["no_sol_venue"],
             row["no_usd_price"], row["dead"], row["alive"], row["rugged"], row["rugs_collapse"],
             row["rugs_insider_dump"], f"{row['rugs_insider']} / {row['rugs_not_insider']}",
             sum(row["skipped"].values())]
    return "| " + " | ".join(str(c) for c in cells) + " |"


HEADER = ["month (UTC)", "launched (found)", "kept", "left out", "no SOL venue", "no USD price", "dead", "alive",
          "rugged", "rug: collapse", "rug: insider dump", "rugs insider / not", "skipped events"]


def markdown(document: dict) -> str:
    """The month table, then the design slice's firing rates, as Markdown."""
    lines = ["| " + " | ".join(HEADER) + " |", "|" + " --- |" * len(HEADER)]
    lines += [table_row(month, row) for month, row in document["months"].items()]
    design = document["design"]
    lines += ["", f"R-049 (e) on the design slice (first {design['days']} days of the sample, {design['launches']} "
              "priced launches):", "", "| kind | launches | share | outside 1% to 50% |", "| --- | --- | --- | --- |"]
    for kind, rate in design["kinds"].items():
        share = "n/a" if rate["share"] is None else f"{rate['share']:.2%}"
        lines.append(f"| {kind} | {rate['launches']} | {share} | {'yes' if rate['outside_band'] else 'no'} |")
    if "create_block" in document:
        block = document["create_block"]
        lines += ["", f"Insider set by create block (R-058 (2)): {block['launches_with_buy']} launches with any "
                  f"create-block buy, {block['launches_over_one_buyer']} with more than one create-block buyer."]
    return "\n".join(lines) + "\n"


def read_quote(path: Path) -> pl.DataFrame:
    """The USD series (`quote_asset`, `time`, `usd`), sorted by time."""
    return pl.read_parquet(path).select("quote_asset", "time", "usd").sort("time")


def fetch_windows(transport: r2store.Transport, account: str, index_path: Path, folder: Path) -> list[int]:
    """Downloads, by hash, the files of every window whole in `index_path` (`launchfetch.is_stored`) into its
    `day_NNN` under `folder`, counts.json last so a half window is never read; a file already there is kept.
    Returns the day indexes fetched."""
    index = launchfetch.read_index(index_path)
    got = []
    for day in sorted(d for d in index if launchfetch.is_stored(index, d)):
        where = launchfetch.window_folder(folder, day)
        if (where / "counts.json").exists():
            continue
        where.mkdir(parents=True, exist_ok=True)
        for name in launchfetch.FILES:
            if not (where / name).exists():
                r2store.get(transport, account, index[day][name], where / name)
        got.append(day)
    return got


def write_outputs(out: Path, done: Labelled, document: dict) -> list[Path]:
    """`launches_labelled.parquet`, `rugs.parquet` and `month_counts.json` into `out` (made if missing)."""
    out.mkdir(parents=True, exist_ok=True)
    done.launches.write_parquet(out / "launches_labelled.parquet")
    done.rugs.write_parquet(out / "rugs.parquet")
    (out / "month_counts.json").write_text(json.dumps(document, indent=1, sort_keys=True) + "\n")
    return [out / "launches_labelled.parquet", out / "rugs.parquet", out / "month_counts.json"]
