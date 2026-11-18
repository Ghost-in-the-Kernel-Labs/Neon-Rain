"""T-08's launches whose transfers are incomplete (R-057 as amended 2026-11-18, NR-F-22): left out whole.

The mint's `getTransactionsForAddress` never returns a plain SPL transfer or a token-account owner change that does
not name the mint (R-045 (c)), so an address can sell more than the stored transfers gave it, and TKH-04 refuses a
balance below −NEGATIVE_TOLERANCE × minted. `incomplete` names every launch TKH-04 would refuse at a cell the run
builds: the harness's own `Ledger`, taken forward through the grid cells (`targets.grid`) that have a price and their
venue's quote in USD, the cells `targets.launch_labels` takes holdings at; a launch is incomplete when `Ledger.at`
(`settle`'s rule, the harness's constant) refuses one. Only that call is caught: any other refusal still stops.
`without` drops such launches whole (launches row, venues, swaps, transfers; so their cells and entries). The
tolerance is unchanged, nothing is floored or inferred, and the harness still refuses what slips through.

`never_falls` and `phantom_bound` give R-057's amendment (3)'s phantom-holder upper bound, before `--run`: the
wallet-entries with no transfer out of their address after their last buy, through `observed_until`, and their
share of the uncapped scored rows and of those rows' launches. Pure functions of their arguments.
"""
import polars as pl

from neonrain.harness.market import LayoutRefused
from neonrain.tokenharness import price as px
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import Ledger, TokenMarket, chain_labels, transfer_rows
from scripts.checks.t08 import MIN_PAST

LaunchKey = tuple[str, str]
Key = tuple[str, str, str]
PLACE = ["time", "height", "index"]


def refuses(launch: px.Launch, transfers: pl.DataFrame, labels: dict[str, str], series: px.UsdSeries,
            config: tg.TargetConfig) -> bool:
    """Whether TKH-04 refuses the launch's ledger at a cell `targets.launch_labels` keeps (a price and a quote)."""
    times, prices = px.qualifying(launch)
    ledger = Ledger(transfer_rows(transfers))
    for t in tg.grid(launch.created, launch.end, launch.observed_until, config):
        if px.last_print(times, prices, t) is None or px.active_usd(launch, series, t) is None:
            continue
        try:
            ledger.at(t, labels, f"{launch.chain}:{launch.launch_id}")
        except LayoutRefused:
            return True
    return False


def incomplete(market: TokenMarket, config: tg.TargetConfig) -> list[LaunchKey]:
    """The (chain, launch_id) of every launch of a checked market whose transfers are incomplete, sorted."""
    series = px.usd_series(market.quote_usd)
    transfers = px.by_launch(market.transfers)
    empty = market.transfers.clear()
    found = []
    for launch in px.launches(market, config.q_min):
        key = (launch.chain, launch.launch_id)
        if refuses(launch, transfers.get(key, empty), chain_labels(market.labels, launch.chain), series, config):
            found.append(key)
    return found


def without(market: TokenMarket, keys: list[LaunchKey]) -> TokenMarket:
    """The market with these launches left out whole; `observed_until` the kept launches' latest, the series cut
    there."""
    gone = pl.DataFrame(keys, schema={"chain": pl.String, "launch_id": pl.String}, orient="row")
    launches, venues, swaps, transfers = (frame.join(gone, on=["chain", "launch_id"], how="anti", maintain_order="left")
                                          for frame in market[:4])
    until = int(launches["observed_until"].max())  # type: ignore[arg-type]
    return TokenMarket(launches, venues, swaps, transfers, market.labels,
                       market.quote_usd.filter(pl.col("time") <= until), until)


def entry_counts(found: pl.DataFrame, keys: list[LaunchKey]) -> dict[str, int]:
    """The wallet-entries of these launches by stratum, and their launches (`incomplete_transfers_entries`)."""
    gone = pl.DataFrame(keys, schema={"chain": pl.String, "launch_id": pl.String}, orient="row")
    mine = found.join(gone, on=["chain", "launch_id"])
    return {"uncapped": int((~mine["capped"]).sum()), "capped": int(mine["capped"].sum()),
            "launches": mine.select("chain", "launch_id").unique().height}


def notes(left_out: dict) -> tuple[str, str]:
    """The two keys the real run's trials notes carry: `incomplete_transfers=N; incomplete_entries=N`."""
    entries = left_out["incomplete_transfers_entries"]
    return (f"incomplete_transfers={len(left_out['incomplete_transfers'])}",
            f"incomplete_entries={entries['uncapped'] + entries['capped']}")


def latest(frame: pl.DataFrame, who: str) -> dict[Key, tuple[int, int, int]]:
    """Each (chain, launch_id, `who`)'s last place (time, height, index) in the frame."""
    ordered = frame.sort(PLACE).select("chain", "launch_id", who, *PLACE)
    return {(c, ln, h): (t, height, index) for c, ln, h, t, height, index in ordered.iter_rows()}


def never_falls(entries: pl.DataFrame, swaps: pl.DataFrame, transfers: pl.DataFrame) -> set[Key]:
    """The wallet-entries with no transfer out of their address placed after their last buy in the launch."""
    holders = entries["holder_id"].unique().to_list()
    buys = latest(swaps.filter((pl.col("side") == "buy") & pl.col("holder_id").is_in(holders)), "holder_id")
    outs = latest(transfers.filter(pl.col("from_id").is_in(holders)), "from_id")
    keys = entries.select("chain", "launch_id", "holder_id").iter_rows()
    return {key for key in keys if key not in outs or outs[key] <= buys[key]}


def phantom_bound(rows: pl.DataFrame, phantoms: set[Key]) -> dict:
    """Of the uncapped scored rows (`t08.coordinates`' rows with at least MIN_PAST past positions, uncapped, the
    launch not ending in the window; the stratum needs the fit, so it is not applied), those of `phantoms`: rows and
    their share, launches with such a row and their share of the launches with a scored row."""
    scored = rows.filter((pl.col("past") >= MIN_PAST) & ~pl.col("capped") & ~pl.col("ends_in_window"))
    keys = list(scored.select("chain", "launch_id", "holder_id").iter_rows())
    mine = [key for key in keys if key in phantoms]
    launches, hit = {key[:2] for key in keys}, {key[:2] for key in mine}
    return {"rows": len(mine), "of_rows": len(keys), "row_share": len(mine) / len(keys) if keys else None,
            "launches": len(hit), "of_launches": len(launches),
            "launch_share": len(hit) / len(launches) if launches else None}
