"""The exit index (R-059's sixth amendment (7)): `<data>/avax/exits/`, built from the raw Avalanche histories
(`avax/histories/histories.jsonl`, `scripts/checks/avaxhistory.py`) by `scripts/exits_index.py`, never by the server.
The front end's past-exits panel (`frontexits.py`) reads it and nothing else; no labelling pass, T-08, T-07, harness,
probe or count in a document reads it.

Three files: `entries.parquet` (one row per history line: wallet, entry, first_buy_time, history_from, capped, rows),
`legs.parquet` (each entry's legs on the launchpad's other tokens, `frontexits.LEG_SCHEMA`: the priced curve trades
with their AVAX, and the unpriced legs the closed rule and the counts need) and `index.json` (the SHA-256 and size of
the histories file it was built from, the counts, and `frontexits.census_check` against the census swaps it overlaps).
A token is the launchpad's when a history holds a marked curve leg of it or the census holds its launch; the entry's
own token is left out (a history ends before the wallet's first buy there). Each file is written beside its name and
moved into place, `index.json` last, so a reader finds all three or no index."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import polars as pl

from scripts.checks import frontexits


def read(histories: Path) -> tuple[list[dict], list[dict], dict]:
    """(the entries, every entry's legs, the file's sha256 and bytes), the file read once, line by line."""
    digest, size = hashlib.sha256(), 0
    entries: list[dict] = []
    legs: list[dict] = []
    with histories.open("rb") as lines:
        for line in lines:
            digest.update(line)
            size += len(line)
            head, found = frontexits.entry_legs(json.loads(line))
            entries.append(head)
            legs += found
    return entries, legs, {"file": histories.name, "sha256": digest.hexdigest(), "bytes": size}


def launchpad_tokens(legs: pl.DataFrame, launches: list[str]) -> list[str]:
    """The tokens of the launchpad: those with a marked curve leg in a history, and the census's launches."""
    curve = legs.filter(pl.col("kind").is_in(["buy", "sell"]))["token"].unique().to_list()
    return sorted(set(curve) | {launch.lower() for launch in launches})


def census_frame(census: Path, name: str) -> pl.DataFrame | None:
    """The census's `<name>.parquet` frames together, None when there are none."""
    files = sorted(census.glob(f"batch_*/{name}.parquet"))
    return pl.read_parquet(files) if files else None


def place(frame: pl.DataFrame, path: Path) -> None:
    """Writes the frame beside `path` and moves it into place."""
    part = path.with_name(path.name + ".part")
    frame.write_parquet(part)
    os.replace(part, path)


def build(histories: Path, census: Path, out: Path) -> dict:
    """Builds the index in `out` from the histories file and the census folder; returns `index.json`'s record."""
    entries, rows, source = read(histories)
    launches, swaps = census_frame(census, "launches"), census_frame(census, "swaps")
    legs = pl.DataFrame(rows, schema=frontexits.LEG_SCHEMA)
    tokens = launchpad_tokens(legs, launches["launch_id"].to_list() if launches is not None else [])
    legs = legs.filter(pl.col("token").is_in(tokens) & (pl.col("token") != pl.col("entry")))
    check = frontexits.census_check(legs, swaps) if swaps is not None else None
    record = {"histories": source, "entries": len(entries), "legs": legs.height, "launchpad_tokens": len(tokens),
              "census_check": check, "reader": "scripts/checks/frontexits.py"}
    out.mkdir(parents=True, exist_ok=True)
    place(pl.DataFrame(entries, schema=frontexits.ENTRY_SCHEMA), out / frontexits.ENTRIES)
    place(legs, out / frontexits.LEGS)
    part = out / (frontexits.INDEX + ".part")
    part.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(part, out / frontexits.INDEX)
    return record
