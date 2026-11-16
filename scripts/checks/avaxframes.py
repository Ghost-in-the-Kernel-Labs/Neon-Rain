"""Avalanche's census as the token harness's frames (TKH-03; R-056; TODO 10.8 step 5), from `avaxcensus`'s
`launches.jsonl`, `BATCH` token ids a folder (`batch_<first id>`, the ids `first id` to `first id + BATCH - 1`).

Each launch is `arena.extract_launch` on its receipts, its Data API transfer rows and its pool's logs (the create's
block's second given); `launches` gets `observed_until` = created + AGE − 1 (TKH-03; `end` and `end_kind` are the
labelling pass's, R-049). The six frames and `counts.json` are written and stored as `launchfetch` writes a window
(`write_window`, `store_window`, `index.tsv` lines `batch<TAB>file<TAB>sha256`, a batch whole in the index or not at
all), so `--store` resumes. `counts.json` holds per batch the launches, the extract's skipped reasons summed, the
records left out (no create, or two, in the create's receipt; an extract refused) and each pool's check (its
position's liquidity at the end, `liquidity_*` counts, the sample's disagreements). `summary` adds the token ids'
completeness (`avaxcensus.ids`) over every batch.
"""
import json
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from neonrain.chain import arena, pump
from scripts.checks import avaxcensus, launchfetch, r2store

BATCH = 100


def records(path: Path) -> Iterator[dict]:
    """The checkpoint's launches, one at a time (a migrated launch's line can be large)."""
    with path.open() as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def extract(record: dict) -> pump.Extract:
    """One launch's rows; ValueError as `arena.extract_launch` raises it."""
    pool = record.get("pool") or {}
    got = arena.extract_launch(record["token"], record["receipts"], record["rows"], pool.get("logs") or [],
                               {record["block"]: record["time"]})
    for row in got.launches:
        row["observed_until"] = record["time"] + avaxcensus.AGE - 1
    return got


def creates_row(record: dict) -> dict:
    """The launch's `creates` row (launchfetch's CREATES: the creator, the create's block and transaction index)."""
    return {"chain": arena.CHAIN, "launch_id": record["token"], "creator": record["creator"],
            "height": record["block"], "transaction_index": record["transaction_index"]}


def pool_check(record: dict, got: pump.Extract) -> dict:
    """What the batch keeps of a migrated launch's pool."""
    pool = record["pool"]
    return {"launch_id": record["token"], "id": record["id"], "pool_id": pool["pool_id"],
            "position": pool["position"], "liquidity_at_end": pool["liquidity_at_end"], **pool["sample"],
            **{k: n for k, n in got.skipped.items() if k.startswith("liquidity_") or k == "fee_collection"}}


def batch(items: list[dict]) -> launchfetch.Window:
    """One batch's frames and counts."""
    kept: list[pump.Extract] = []
    made: list[dict] = []
    left_out: Counter = Counter()
    pools: list[dict] = []
    for record in items:
        if record.get("creates_in_receipt") != 1:
            left_out[f"creates_in_receipt_{record.get('creates_in_receipt')}"] += 1
            continue
        try:
            got = extract(record)
        except ValueError:
            left_out["extract_refused"] += 1
            continue
        kept.append(got)
        made.append(creates_row(record))
        if record.get("pool"):
            pools.append(pool_check(record, got))
    merged = pump.merge(kept)
    frames = {name: launchfetch.frame(name, made if name == "creates" else getattr(merged, name))
              for name in launchfetch.SCHEMAS}
    counts = {"launches_found": len(items), "launches_kept": len(kept), "left_out": dict(sorted(left_out.items())),
              "skipped": dict(sorted(merged.skipped.items())), "pools": pools,
              "ids": [r["id"] for r in items if "id" in r]}
    return launchfetch.Window(frames, counts)


def batches(path: Path) -> Iterator[tuple[int, list[dict]]]:
    """(first id of the batch, its records) in the checkpoint's order; a record with no id goes with the batch
    before it (its create's receipt held no create, or two)."""
    current: int | None = None
    items: list[dict] = []
    for record in records(path):
        key = record["id"] // BATCH * BATCH if "id" in record else current
        if key != current and items:
            yield current if current is not None else -1, items
            items = []
        current = key
        items.append(record)
    if items:
        yield current if current is not None else -1, items


def run(out: Path, store: tuple[r2store.Transport, str] | None = None) -> dict:
    """Writes every batch under `out` (stored ones skipped when storing) and `summary.json`; returns the summary."""
    index_path = out / "index.tsv"
    numbers: list[int] = []
    skipped: Counter = Counter()
    written = 0
    for first, items in batches(out / "launches.jsonl"):
        numbers += [r["id"] for r in items if "id" in r]
        if store is not None and launchfetch.is_stored(launchfetch.read_index(index_path), first):
            continue
        window = batch(items)
        skipped.update(window.counts["skipped"])
        folder = out / f"batch_{first}"
        launchfetch.write_window(folder, window)
        if store is not None:
            launchfetch.store_window(store[0], store[1], folder, first, index_path)
        written += 1
    summary = {"batches_written": written, "ids": avaxcensus.ids(numbers), "skipped": dict(sorted(skipped.items()))}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    return summary
