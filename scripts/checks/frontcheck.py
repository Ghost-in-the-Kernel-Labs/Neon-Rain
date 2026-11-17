"""The check R-059's amendment asks before Solana's live fetch is switched on: one launch already in the universe
(fetched by Helius, R-050) fetched again through the public route (`frontlive_sol`) into a scratch folder, and its
swaps rows compared with the universe's for that launch, in place order (height, index), column by column.

`run` answers the two counts, whether the rows are identical, and the first difference (the row's place and both
rows) when they are not; the command is `scripts/frontend_check.py`. The scratch folder is its own `live` cache,
limiter day and ledger: nothing is written under the data folder; the shared limiter is the one the server uses.
Pure but for the fetch and reading parquet; the transport, clock and sleep are the caller's (MOD-05)."""
from collections.abc import Callable
from pathlib import Path

import polars as pl

from neonrain.tokenharness.market import SWAPS
from scripts.checks import avaxclient, frontend, frontlive, frontlive_sol


class CheckError(Exception):
    """A check that cannot be made: the launch is not in the universe; the message says why."""


def universe_swaps(data: Path, mint: str) -> tuple[dict, pl.DataFrame]:
    """(the launch, its swaps in place order) from the universe's frames on disk; CheckError when it is not there."""
    net = frontend.network(frontlive_sol.NETWORK)
    try:
        launch, live = frontend.find_token(data, net, mint)
    except frontend.ViewError as error:
        raise CheckError(f"{mint} is not in the universe under {data / net.frames}: {error}") from error
    if live:
        raise CheckError(f"{mint} is a live fetch, not in the universe: nothing to compare")
    return launch, frontend.token_swaps(data, net, launch["launch_id"]).select(list(SWAPS))


def ordered(swaps: pl.DataFrame) -> pl.DataFrame:
    """The swaps with TKH-03's columns, in place order."""
    return swaps.select(list(SWAPS)).sort("height", "index")


def compare(universe: pl.DataFrame, public: pl.DataFrame) -> dict:
    """The counts, `identical`, and the first difference: its place and both rows (None past an end)."""
    left, right = ordered(universe), ordered(public)
    found = {"universe": left.height, "public": right.height, "identical": left.equals(right), "first": None}
    if found["identical"]:
        return found
    rows = zip(left.iter_rows(named=True), right.iter_rows(named=True))
    at = next((k for k, (a, b) in enumerate(rows) if a != b), min(left.height, right.height))
    found["first"] = {"row": at, "universe": left.row(at, named=True) if at < left.height else None,
                      "public": right.row(at, named=True) if at < right.height else None}
    return found


def run(client: avaxclient.Client, guard: frontlive.Guard, data: Path, scratch: Path, mint: str,
        clock: Callable[[], float]) -> dict:
    """The check of one launch: its public-route fetch into `scratch` (refused over the cap: never a prefix), its
    swaps against the universe's; `compare`'s answer with the two `observed_until` and the requests spent."""
    launch, universe = universe_swaps(data, frontlive_sol.mint_of(mint))
    live = scratch / frontlive.FOLDER
    record = frontlive_sol.fetch(client, guard, live, launch["launch_id"], clock)
    public = pl.read_parquet(live / frontlive_sol.NETWORK / launch["launch_id"] / "swaps.parquet")
    return {**compare(universe, public), "launch": launch["launch_id"], "requests": record["requests"],
            "observed_until": {"universe": launch["observed_until"], "public": record["observed_until"]}}


def say(found: dict) -> str:
    """The check's answer as the command prints it."""
    head = (f"{found['launch']}: universe {found['universe']} swaps, public route {found['public']} swaps "
            f"({found['requests']} requests; observed until {found['observed_until']['universe']} and "
            f"{found['observed_until']['public']})")
    if found["identical"]:
        return f"{head}: identical"
    first = found["first"]
    return f"{head}: first difference at row {first['row']}: universe {first['universe']}, public {first['public']}"
