"""The front end's names table (R-059 as amended, (5); slice (iv)): Avalanche's census creates' names, read once.

    .venv/bin/python scripts/names.py avalanche --data /home/user/nr-data [--locks /home/user/nr-data/avax] [--count]

Reads `<data>/avax/census/creates.jsonl` (the token of each from its `launches.jsonl`), counts the creates not yet in
`<data>/names/avalanche.jsonl` (one `eth_getTransactionByHash` each), refuses over CAP, and with no `--count` reads
them through R-056's one limiter in `--locks`, appending a line per create as read, so a rerun resumes. Solana's
names wait for SOL/USD (R-059): no Solana command. The logic is `scripts/checks/frontnames.py`; the data folder must
be outside the repository."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.chain import avax_quote  # noqa: E402
from scripts.checks import avaxclient, frontnames  # noqa: E402

CAP = 1_000  # the coordinator's bound on this fetch's requests (about 620 expected)


def main(argv: list[str]) -> int:
    """Counts, then reads; exit 2 on a usage error or a count over CAP, 1 on a failed request (rerun to resume)."""
    parser = argparse.ArgumentParser(prog="names.py", description=__doc__.splitlines()[0])
    parser.add_argument("network", choices=["avalanche"])
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--locks", type=Path, default=avax_quote.LOCKS)
    parser.add_argument("--count", action="store_true")
    args = parser.parse_args(argv)
    if not avax_quote.outside(args.data):
        return 2
    creates = frontnames.census_creates(args.data / "avax/census")
    path = frontnames.table(args.data, args.network)
    wanted = len(frontnames.to_read(creates, path))
    print(json.dumps({"creates": len(creates), "requests": wanted, "cap": CAP}), flush=True)
    if wanted > CAP:
        print(f"refused: {wanted} requests, over {CAP}", file=sys.stderr)
        return 2
    if args.count:
        return 0
    began = time.monotonic()
    client = avax_quote.make_client(args.locks)
    try:
        counts = frontnames.fetch_avalanche(client, creates, path, lambda done, of: print(
            f"{done} of {of}", file=sys.stderr, flush=True) if done % 50 == 0 or done == of else None)
    except avaxclient.FetchError as error:
        print(f"failed: {error}\nrerun the same command to resume", file=sys.stderr)
        return 1
    print(json.dumps({**counts, "requests": client.requests, "statuses": client.statuses,
                      "seconds": round(time.monotonic() - began, 1)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
