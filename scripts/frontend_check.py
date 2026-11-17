"""The check before Solana's live fetch is switched on (R-059 as amended 2026-11-17): one launch of the universe
fetched again through Solana's public RPC, its swaps compared with the universe's.

    .venv/bin/python scripts/frontend_check.py --solana MINT --data /home/user/nr-data --scratch DIR \
        [--locks /home/user/nr-data/sol]

MINT is a launch already in `<data>/universe` (older than seven days, and small: the fetch is refused over 2,000
requests, never cut). The public-route fetch goes into `<scratch>`'s own live cache (`scripts/checks/frontlive_sol.py`;
every request through the Limiter in `--locks`, at most 2 a second, and the scratch folder's own day cap); nothing is
written under `--data`. Prints the two counts and "identical" or the first difference; exit 0 when identical, 1 when
not, 2 on a refusal or a usage error. Run it only once SOL/USD is whole (the public RPC is its fetch's until then).
The logic is `scripts/checks/frontcheck.py`."""
from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.chain import avax_quote, quote_usd  # noqa: E402
from scripts.checks import avaxclient, frontcheck, frontlive, frontlive_sol  # noqa: E402


def main(argv: list[str], transport: avaxclient.Transport = quote_usd.transport,
         clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> int:
    """Runs the check; the transport, clock and sleep are the real ones unless a test gives its own (MOD-05)."""
    parser = argparse.ArgumentParser(prog="frontend_check.py", description=__doc__.splitlines()[0])
    parser.add_argument("--solana", required=True, metavar="MINT")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--locks", type=Path, default=frontlive_sol.LOCKS)
    args = parser.parse_args(argv)
    if not avax_quote.outside(args.data) or not avax_quote.outside(args.scratch):
        return 2
    scratch = args.scratch.resolve()
    if scratch == args.data.resolve() or args.data.resolve() in scratch.parents:
        print(f"refused: the scratch folder {scratch} is inside the data folder", file=sys.stderr)
        return 2
    live = scratch / frontlive.FOLDER
    client, guard = frontlive_sol.make_client(transport, args.locks, live, clock, sleep)
    try:
        found = frontcheck.run(client, guard, args.data, scratch, args.solana, clock)
    except (frontcheck.CheckError, frontlive.LiveError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    except avaxclient.FetchError as error:
        print(f"stopped: {error}; the checkpoint under {live} is kept: run again to resume", file=sys.stderr)
        return 1
    print(frontcheck.say(found), flush=True)
    return 0 if found["identical"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
