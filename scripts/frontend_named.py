"""A live fetch of one Avalanche token Ghost names in chat, with the named caps (R-059's third amendment): a count of
at most 400 requests, a fetch of at most 20,000, at most 25,000 live requests a host a UTC day; every other token keeps
the page's 60, 2,000 and 10,000. The coordinator runs it; the server is not changed.

    .venv/bin/python scripts/frontend_named.py --token ADDRESS --data /home/user/nr-data            # the count
    .venv/bin/python scripts/frontend_named.py --token ADDRESS --data /home/user/nr-data --fetch    # then the fetch
        [--prefix] [--slow] [--locks /home/user/nr-data/avax]

The count is run and reported first. Over 20,000 the fetch is refused unless `--prefix` (the oldest part, marked
truncated), and the number goes to Ghost. The launch is written to `<data>/live/avalanche/<token>/` as the page's
live fetch writes it, so the viewer shows it; the ledger's line says it was named and with which caps. A 413, or 429s
past 15%, stops it with the checkpoint kept: rerun with `--slow` (one request a second) to resume. Prints the count or
the record as JSON; exit 0, 1 when stopped, 2 on a refusal. The logic is `scripts/checks/frontlive.py`."""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.chain import avax_quote, quote_usd  # noqa: E402
from scripts.checks import avaxclient, frontlive  # noqa: E402


def slowed(transport: avaxclient.Transport, sleep: Callable[[float], None]) -> avaxclient.Transport:
    """The transport with a second's pause before each request (a stopped named fetch resumes at 1 a second)."""
    def send(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        sleep(1.0)
        return transport(method, url, headers, body)
    return send


def main(argv: list[str], transport: avaxclient.Transport = quote_usd.transport,
         clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> int:
    """The count, or the fetch; the transport, clock and sleep are the real ones unless a test gives its own (MOD-05)."""
    parser = argparse.ArgumentParser(prog="frontend_named.py", description=__doc__.splitlines()[0])
    parser.add_argument("--token", required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--locks", type=Path, default=avax_quote.LOCKS)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--prefix", action="store_true")
    parser.add_argument("--slow", action="store_true")
    args = parser.parse_args(argv)
    if not avax_quote.outside(args.data):
        return 2
    live, limits = args.data.resolve() / frontlive.FOLDER, frontlive.caps(named=True)
    shared = {"rpc": avaxclient.Limiter(args.locks, "rpc", clock, sleep),
              "data": avaxclient.Limiter(args.locks, "data", clock, sleep, avaxclient.DAILY_CAP)}
    client, guard = frontlive.make_client(slowed(transport, sleep) if args.slow else transport, shared, live, clock,
                                          sleep, limits.daily)
    blocks = avaxclient.Blocks(client)
    try:
        if args.fetch:
            found = frontlive.fetch(client, blocks, guard, live, args.token, clock, args.prefix,
                                    lambda update: None, limits)
        else:
            found = frontlive.count(client, blocks, guard, live, args.token, limits)
    except frontlive.LiveError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    except avaxclient.FetchError as error:
        print(f"stopped: {error}; the checkpoint under {live} is kept: rerun with --slow to resume", file=sys.stderr)
        return 1
    print(json.dumps(found, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
