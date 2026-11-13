"""The window fetcher's command line (TODO 10.1/10.2; R-044, R-045).

    python scripts/chain/launches.py fetch --windows LIST|even|odd|all --out DIR [--store] [--limit N]

For each window of `neonrain.chain.windows.windows()` named (a comma list of day indexes, `even`, `odd` or `all`),
writes `DIR/day_NNN/` with `launches`, `venues`, `swaps`, `transfers` and `labels` as Parquet (TKH-03's columns; `end`
and `end_kind` are the labelling pass's) and `counts.json`. `--store` uploads each file to R2 by its SHA-256 and appends
`day_index<TAB>file<TAB>sha256` to `DIR/index.tsv`; a window whose six lines are there is skipped, so a rerun resumes.
`--limit N` handles at most N windows. DIR must be outside the repository (chain data never enters it). A page that
fails after the retries fails the window whole (exit 1, nothing of it in index.tsv). The logic is
`scripts/checks/launchfetch.py`; the session's proxy injects Helius's and Cloudflare's keys.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from neonrain.chain.windows import windows  # noqa: E402
from scripts.chain import quote_usd, r2  # noqa: E402
from scripts.checks import launchfetch, quoteusd, r2store  # noqa: E402


def main(argv: list[str]) -> int:
    """Runs `fetch`; exit 2 on a usage error, 1 on a failed window."""
    parser = argparse.ArgumentParser(prog="launches.py", description=__doc__)
    parser.add_argument("command", choices=["fetch"])
    parser.add_argument("--windows", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--store", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args(argv)
    out = args.out.resolve()
    if ROOT in out.parents or out == ROOT:
        print(f"refused: {out} is inside the repository; chain data never enters it", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    fetcher = launchfetch.Fetcher(quoteusd.Client(quote_usd.transport, time.monotonic, time.sleep), time.sleep)
    try:
        store = (r2.transport, r2store.account_id(r2.transport)) if args.store else None
        done = launchfetch.run(fetcher, windows(), args.windows, out, time.monotonic, store, args.limit)
    except (launchfetch.FetchError, r2store.R2Error) as error:
        print(f"failed: {error}\nrerun the same command to resume", file=sys.stderr)
        return 1
    for day_index, what in done:
        print(f"window {day_index}: {what}")
    print(f"requests {fetcher.client.requests}, transactions {fetcher.transactions}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
