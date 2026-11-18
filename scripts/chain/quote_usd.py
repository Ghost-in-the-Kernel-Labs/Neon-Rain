"""SOL's USD series from Orca's SOL/USDC pool through Helius or Solana's public RPC (R-050).

    python scripts/chain/quote_usd.py fetch --from FIRST --to LAST [--step 300] --out FILE [--limit-requests N]
        [--route helius|public|alchemy]

Writes FILE, a Parquet file (`quote_asset` String "SOL", `time` Int64, `usd` Float64, strictly ascending), and
FILE.ckpt beside it, one line per finished grid point, so an interrupted or limited run resumes where it stopped.
FILE must be outside the repository (chain data never enters it). Prints the summary, the requests made and the
transactions returned. The logic is `scripts/checks/quoteusd.py`; the session's proxy injects Helius's key. `--route
public` (R-050 as amended 2026-11-15) reads the same rule through https://api.mainnet-beta.solana.com, which needs
no key, into the same checkpoint; Helius stays the default.
"""
import argparse
import sys
import time
import http.client
import urllib.error
import urllib.request
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from scripts.checks import quoteusd  # noqa: E402

TIMEOUT_SECONDS = 60


def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
    """The real transport: urllib, which follows HTTPS_PROXY and SSL_CERT_FILE."""
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
    except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
        return quoteusd.NETWORK, str(error).encode()


def write_parquet(rows: list[quoteusd.Row], path: Path) -> None:
    """The rows as Parquet, written beside the target and moved into place."""
    frame = pl.DataFrame(
        {"quote_asset": ["SOL"] * len(rows), "time": [t for t, _ in rows], "usd": [u for _, u in rows]},
        schema={"quote_asset": pl.String, "time": pl.Int64, "usd": pl.Float64},
    )
    temp = path.with_name(path.name + ".tmp")
    frame.write_parquet(temp)
    temp.replace(path)


# R-050's fourth route (2026-11-19): Helius's route (`getTransactionsForAddress`, one request a grid point) through
# Alchemy's Solana RPC, its key injected by the session's proxy as a bearer header (never in the URL or the code).
# Alchemy meters it at 100 compute units a call against a free plan of 30M a month and 300 a second (its throughput
# page: a rolling window, a 429 past it); 2 a second keeps 100 units a second free for the key's other users.
ALCHEMY_URL = "https://solana-mainnet.g.alchemy.com/v2"
ALCHEMY_PER_SECOND = 2


def route(name: str) -> tuple[quoteusd.Client, object]:
    """The client and the fetch of a route: Helius's call (Helius, or Alchemy's address), or the public paged one."""
    if name == "public":
        return quoteusd.Client(transport, time.monotonic, time.sleep, quoteusd.PUBLIC_URL,
                               quoteusd.PUBLIC_PER_SECOND, quoteusd.PUBLIC_MAX_TRIES), quoteusd.fetch_public
    if name == "alchemy":
        return quoteusd.Client(transport, time.monotonic, time.sleep, ALCHEMY_URL, ALCHEMY_PER_SECOND), quoteusd.fetch
    return quoteusd.Client(transport, time.monotonic, time.sleep), quoteusd.fetch


def main(argv: list[str]) -> int:
    """Runs `fetch`; exit 2 on a usage error, 1 on a failed request."""
    parser = argparse.ArgumentParser(prog="quote_usd.py", description=__doc__)
    parser.add_argument("command", choices=["fetch"])
    parser.add_argument("--from", dest="first", type=int, required=True)
    parser.add_argument("--to", dest="last", type=int, required=True)
    parser.add_argument("--step", type=int, default=quoteusd.STEP)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit-requests", type=int, default=None)
    parser.add_argument("--route", choices=["helius", "public", "alchemy"], default="helius")
    args = parser.parse_args(argv)
    out = args.out.resolve()
    if ROOT in out.parents:
        print(f"refused: {out} is inside the repository; chain data never enters it", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    points = quoteusd.grid(args.first, args.last, args.step)
    checkpoint = out.with_name(out.name + ".ckpt")
    client, fetch = route(args.route)
    began = time.monotonic()
    try:
        counts = fetch(client, points, checkpoint, args.limit_requests, args.step)
    except quoteusd.QuoteError as error:
        print(error, file=sys.stderr)
        return 1
    rows, dropped = quoteusd.continuous(quoteusd.rows_from(checkpoint, points))
    print(f"dropped_discontinuous {dropped}")
    write_parquet(rows, out)
    print(f"seconds {time.monotonic() - began:.1f}")
    print(" ".join(f"{k} {v}" for k, v in counts.items()))
    print(" ".join(f"{k} {v}" for k, v in quoteusd.summary(rows).items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
