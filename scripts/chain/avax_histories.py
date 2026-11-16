"""Avalanche holders' histories (R-056 (2) (A); TODO 10.8 step 6), after the census's frames.

    python scripts/chain/avax_histories.py count --census DIR
    python scripts/chain/avax_histories.py fetch --census DIR --out DIR --rule all|sampled [--limit N] [--launch TOKEN]
        [--locks DIR]

`count` prints the census's holders (every buyer's first buy per launch, unlabelled), the `holder_sampled` share and
R-056's rule from that count (every holder under about 40,000 Data API requests, else the % 4 ones), before any
history is read: the rule goes into `data/MANIFEST.md` first. `fetch` refuses `--rule all` when the count puts it over
the limit; it appends a line per holder entry to OUT/histories.jsonl (a rerun resumes) and writes OUT/wallets.parquet
(`wallet`, `launch_id`, `first_buy_time`, `history_from`, `capped`, `rows`, `holder_sampled`). OUT must be outside
the repository. The logic is `scripts/checks/avaxhistory.py`; the limiter is avax_quote.py's.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from scripts.chain import avax_quote  # noqa: E402
from scripts.checks import avaxclient, avaxhistory  # noqa: E402


def main(argv: list[str]) -> int:
    """Runs `count` or `fetch`; exit 2 on a usage error or a refused rule, 1 on a failed request."""
    parser = argparse.ArgumentParser(prog="avax_histories.py", description=__doc__)
    parser.add_argument("command", choices=["count", "fetch"])
    parser.add_argument("--census", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--rule", choices=["all", "sampled"])
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--launch", default=None, help="only this launch's holders (a smoke run)")
    parser.add_argument("--locks", type=Path, default=avax_quote.LOCKS)
    args = parser.parse_args(argv)
    found = [e for e in avaxhistory.entries(args.census) if args.launch in (None, e.launch_id)]
    counted = avaxhistory.rule(found)
    if args.command == "count":
        print(json.dumps(counted, sort_keys=True))
        return 0
    if args.out is None or args.rule is None or not avax_quote.outside(args.out):
        print("fetch needs --out (outside the repository) and --rule", file=sys.stderr)
        return 2
    if args.rule == "all" and counted["rule"] != "all":
        print(f"refused: every holder is {counted['requests_all']} requests, over {avaxhistory.ALL_LIMIT}; "
              "--rule sampled (R-056)", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    client = avax_quote.make_client(args.locks)
    began = time.monotonic()
    try:
        counts = avaxhistory.run(client, found, args.rule, args.out, args.limit)
    except avaxclient.FetchError as error:
        print(f"failed: {error}\nrerun the same command to resume", file=sys.stderr)
        return 1
    rows = avaxhistory.wallets(args.out).height
    print(json.dumps({**counts, "wallet_rows": rows, "requests": client.requests, "statuses": client.statuses,
                      "seconds": round(time.monotonic() - began, 1)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
