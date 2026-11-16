"""Avalanche's census (R-056 (2) (A); TODO 10.8 step 5): every create of the launchpad in Solana's bounds, read to
7 days, then TKH-03's frames.

    python scripts/chain/avax_census.py fetch --out DIR [--first S] [--end S] [--limit N] [--locks DIR]
    python scripts/chain/avax_census.py frames --out DIR [--store]

`fetch` writes DIR/creates.jsonl (the creates, once read) and DIR/launches.jsonl (a line per launch, appended when
whole: its receipts, its Data API transfers, its pool's logs, liquidity and sample check), so a rerun resumes;
`--limit N` reads at most N launches; `--first`/`--end` narrow the bounds (a smoke run). `frames` writes
DIR/batch_<first id>/ (100 token ids each: `launches`, `venues`, `swaps`, `transfers`, `labels`, `creates` as
Parquet and counts.json) and DIR/summary.json (the token ids' completeness); `--store` uploads each batch to R2 by
SHA-256 with `batch<TAB>file<TAB>sha256` lines in DIR/index.tsv, a stored batch skipped. DIR must be outside the
repository. The logic is `scripts/checks/avaxcensus.py` and `avaxframes.py`; the limiter is avax_quote.py's.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from scripts.chain import avax_quote, r2  # noqa: E402
from scripts.checks import avaxcensus, avaxclient, avaxframes, launchfetch, r2store  # noqa: E402


def main(argv: list[str]) -> int:
    """Runs `fetch` or `frames`; exit 2 on a usage error, 1 on a failed request or store."""
    parser = argparse.ArgumentParser(prog="avax_census.py", description=__doc__)
    parser.add_argument("command", choices=["fetch", "frames"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--first", type=int, default=avaxcensus.FIRST)
    parser.add_argument("--end", type=int, default=avaxcensus.END)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--locks", type=Path, default=avax_quote.LOCKS)
    parser.add_argument("--store", action="store_true")
    args = parser.parse_args(argv)
    if not avax_quote.outside(args.out):
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    try:
        if args.command == "fetch":
            client = avax_quote.make_client(args.locks)
            counts = avaxcensus.run(client, avaxclient.Blocks(client), args.out, args.first, args.end, args.limit)
            counts.update(requests=client.requests, statuses=client.statuses)
        else:
            store = (r2.transport, r2store.account_id(r2.transport)) if args.store else None
            counts = avaxframes.run(args.out, store)
    except (avaxclient.FetchError, launchfetch.FetchError, r2store.R2Error) as error:
        print(f"failed: {error}\nrerun the same command to resume", file=sys.stderr)
        return 1
    print(json.dumps({**counts, "seconds": round(time.monotonic() - began, 1)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
