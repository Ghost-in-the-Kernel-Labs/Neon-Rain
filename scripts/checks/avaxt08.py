"""T-08's inputs from Avalanche's holders' histories (R-058's third amendment, item 3): the thin reader giving
`t08_real.Histories` from `avaxhistory.wallets`' frame and `histories.jsonl`, each file checked against its hash in
the histories' index first, and Avalanche's entries. `t08_real.history`, `past_counts` and `summary` read what this
gives unchanged, the stamp refusal included.

- The layout (data/MANIFEST.md, avalanche-histories): `index.tsv` (launchfetch's `part<TAB>file<TAB>sha256`) names
  `wallets.parquet` (beside the index) and the parts `histories_NN.jsonl` (in `parts/`; `cat` in part order gives
  `histories.jsonl` back). A file with no row, another hash, or an index without `wallets.parquet` or any part is
  NotReady; so is a line whose (wallet, launch) the wallets frame lacks, or a wallets row with no line.
- The trades: `neonrain.chain.arena_history.decode_all` under the reading asked (lower, middle, upper), the frame
  `historyfetch.TRADES`; the decoder's counts returned beside.
- `entries`: `t08_real.entries`' window and subsample refusals are Solana's; here the holder rule's recorded choice
  (`avaxhistory.rule`: "all", or "sampled", which refuses a wallet `holder_sampled` does not keep), and t08_real's
  labelled-address, market and first-buy checks as they are there.
- `assemble`: Solana's dry assembly (`t08_real.assemble`) on Avalanche, for (5)(v)'s count (R-058 (3), its third
  amendment): the census batches (`labelpass.read_batches`, each file against the census index), the histories under
  a reading (`read_histories`, the census's swap keys for the decoder's census matches), `entries` under `RULE`, the
  labelling pass's `launches_labelled.parquet` and the AVAX/USD series; the counts before the labels, what it
  refuses on (`t08_real.readiness`, the series named AVAX/USD), and with nothing refused the counts over the market
  (`t08_real.market`, `history`, `summary` as they are). It never runs T-08: no trial on Avalanche before T-08's
  Solana line (R-051, R-056; R-058 (5)).
Pure but for the readers' file reads: no clock, no network.
"""
import json
from collections import Counter
from pathlib import Path

import polars as pl

from neonrain.chain import arena_history
from neonrain.chain.windows import holder_sampled
from scripts.checks import avaxhistory, historyfetch, labelpass, launchfetch, t08_real
from scripts.checks.t08 import first_buys
from scripts.checks.t08_real import ENTRY, Histories, NotReady, sha256

WALLETS_FILE = "wallets.parquet"
PARTS = "parts"
RULES = ("all", "sampled")
RULE = "all"  # avaxhistory.rule's recorded choice: data/MANIFEST.md's avalanche-histories row (R-056 (2))


def checked_files(folder: Path) -> tuple[Path, list[Path]]:
    """The wallets file and the parts in part order, each checked against `folder/index.tsv` (NotReady else)."""
    index_path = folder / "index.tsv"
    listed = sorted((part, name, digest) for part, files in launchfetch.read_index(index_path).items()
                    for name, digest in files.items())
    paths = [(folder / name if name == WALLETS_FILE else folder / PARTS / name, digest) for _, name, digest in listed]
    wallets = [path for path, _ in paths if path.parent == folder]
    parts = [path for path, _ in paths if path.parent != folder]
    if len(wallets) != 1 or not parts:
        raise NotReady(f"{index_path}: not one {WALLETS_FILE} and at least one part")
    for path, digest in paths:
        if not path.exists() or sha256(path) != digest:
            raise NotReady(f"{path} is missing or does not match its hash in {index_path}")
    return wallets[0], parts


def read_histories(folder: Path, reading: str = "lower",
                   census: arena_history.CensusKeys = frozenset()) -> tuple[Histories, Counter]:
    """The histories (wallets: avaxhistory.WALLETS; trades: historyfetch.TRADES under `reading`) and the decoder's
    counts; NotReady as the module docstring says."""
    wallets_path, parts = checked_files(folder)
    wallets = pl.read_parquet(wallets_path).select(list(avaxhistory.WALLETS))
    items = [json.loads(line) for path in parts for line in path.read_text().splitlines() if line]
    lines = {(item["wallet"], item["launch_id"]) for item in items}
    rows = set(wallets.select("wallet", "launch_id").iter_rows())
    if lines != rows:
        raise NotReady(f"{folder}: the lines' (wallet, launch) differ from {WALLETS_FILE}'s: "
                       f"{len(lines - rows)} lines without a row, {len(rows - lines)} rows without a line")
    trades, counts = arena_history.decode_all(items, census, reading)
    return Histories(wallets, pl.DataFrame(trades, schema=historyfetch.TRADES)), counts


def entries(wallets: pl.DataFrame, swaps: pl.DataFrame, rule: str,
            labelled: frozenset[str] = frozenset()) -> tuple[pl.DataFrame, dict[str, int]]:
    """Avalanche's wallet-entries (ENTRY's columns), in the wallets' order, and the counts of those left out."""
    if rule not in RULES:
        raise ValueError(f"T-08: holder rule {rule!r} is not one of {RULES}")
    chain_of = dict(swaps.select("launch_id", "chain").unique().iter_rows())
    firsts = first_buys(swaps)
    rows, left = [], {"launch_not_in_market": 0, "labelled_address": 0}
    for who, launch, first_time, start, capped in wallets.select(
            "wallet", "launch_id", "first_buy_time", "history_from", "capped").iter_rows():
        if rule == "sampled" and not holder_sampled(who):
            raise ValueError(f"T-08: {who} is not in the hashed subsample of holders, and the rule is sampled")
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


def readiness(frames: labelpass.Frames, labelled: pl.DataFrame | None, quote: pl.DataFrame) -> list[str]:
    """`t08_real.readiness`, the series named AVAX/USD."""
    return [r.replace("SOL/USD", "AVAX/USD") for r in t08_real.readiness(frames, labelled, quote)]


def assemble(census: Path, census_index: Path, histories: Path, quote_path: Path, labels_path: Path | None,
             reading: str = "lower") -> dict:
    """The dry assembly's report (the module docstring); a missing series file is an empty frame (refused by
    `readiness` before any column is read), a missing labels file no labels."""
    frames, _ = labelpass.read_batches(census, census_index)
    keys = frozenset(frames.swaps.select("launch_id", "height", "index").iter_rows())
    held, decoded = read_histories(histories, reading, keys)
    quote = labelpass.read_quote(quote_path) if quote_path.exists() else pl.DataFrame()
    labelled = pl.read_parquet(labels_path) if labels_path is not None and labels_path.exists() else None
    found, left = entries(held.wallets, frames.swaps, RULE, t08_real.addresses(frames.labels))
    report = {"chain": "avalanche", "reading": reading, "rule": RULE, "batches": len(frames.counts),
              "all_launches": frames.launches.height, "decoded": dict(sorted(decoded.items())), "left_out": left,
              "contract_swaps": t08_real.contract_swaps(frames.swaps, frames.labels, frames.launches),
              "before_labels": t08_real.summary(found, t08_real.history(held.trades, found, frames.swaps), frames.swaps),
              "refused": readiness(frames, labelled, quote)}
    if report["refused"]:
        return report
    built = t08_real.market(frames, labelled, quote)
    found, left = entries(held.wallets, built.swaps, RULE, t08_real.addresses(built.labels))
    report["market_left_out"] = left
    report["market"] = t08_real.summary(found, t08_real.history(held.trades, found, built.swaps), built.swaps)
    report["market_contract_swaps"] = t08_real.contract_swaps(built.swaps, built.labels, built.launches)
    return report
