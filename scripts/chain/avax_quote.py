"""AVAX's USD series from Uniswap v3's WAVAX/USDC 0.05% pool through Avalanche's public RPC (R-050, R-056; TODO 10.8
step 4).

    python scripts/chain/avax_quote.py fetch --out FILE [--from FIRST] [--to LAST] [--limit-requests N] [--locks DIR]

Writes FILE, a Parquet file (`quote_asset` String "AVAX", `time` Int64, `usd` Float64, strictly ascending, after
R-050's continuity check), and FILE.ckpt beside it, one line per finished grid point, so a stopped run resumes. The
grid is 300 s from FIRST (default the census's T0 − 600) to LAST (default the largest `observed_until`). FILE must
be outside the repository. Every request goes through R-056's limiter, whose lock files are in DIR (default
/home/user/nr-data/avax, shared by every Avalanche fetch). The logic is `scripts/checks/avaxquote.py`.
"""
import argparse
import sys
import time
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from scripts.chain import quote_usd  # noqa: E402
from scripts.checks import avaxclient, avaxquote, quoteusd  # noqa: E402

LOCKS = Path("/home/user/nr-data/avax")


def make_client(locks: Path) -> avaxclient.Client:
    """The real client: urllib, wall time and one limiter per host under `locks` (the Data API's daily cap)."""
    limiters = {"rpc": avaxclient.Limiter(locks, "rpc", time.time, time.sleep),
                "data": avaxclient.Limiter(locks, "data", time.time, time.sleep, avaxclient.DAILY_CAP)}
    return avaxclient.Client(quote_usd.transport, limiters, time.sleep)


def outside(path: Path) -> bool:
    """True when `path` is outside the repository (chain data never enters it); says so when not."""
    resolved = path.resolve()
    if resolved == ROOT or ROOT in resolved.parents:
        print(f"refused: {resolved} is inside the repository; chain data never enters it", file=sys.stderr)
        return False
    return True


def write_parquet(rows: list[quoteusd.Row], path: Path) -> None:
    """The rows as Parquet, written beside the target and moved into place."""
    frame = pl.DataFrame({"quote_asset": ["AVAX"] * len(rows), "time": [t for t, _ in rows],
                          "usd": [u for _, u in rows]},
                         schema={"quote_asset": pl.String, "time": pl.Int64, "usd": pl.Float64})
    temp = path.with_name(path.name + ".tmp")
    frame.write_parquet(temp)
    temp.replace(path)


def main(argv: list[str]) -> int:
    """Runs `fetch`; exit 2 on a usage error, 1 on a failed request."""
    parser = argparse.ArgumentParser(prog="avax_quote.py", description=__doc__)
    parser.add_argument("command", choices=["fetch"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--from", dest="first", type=int, default=avaxquote.GRID_FIRST)
    parser.add_argument("--to", dest="last", type=int, default=avaxquote.GRID_LAST)
    parser.add_argument("--limit-requests", type=int, default=None)
    parser.add_argument("--locks", type=Path, default=LOCKS)
    args = parser.parse_args(argv)
    if not outside(args.out):
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    client = make_client(args.locks)
    points = quoteusd.grid(args.first, args.last, avaxquote.STEP)
    checkpoint = args.out.with_name(args.out.name + ".ckpt")
    began = time.monotonic()
    try:
        counts = avaxquote.fetch(client, avaxclient.Blocks(client), points, checkpoint, args.limit_requests)
    except (avaxclient.FetchError, quoteusd.QuoteError) as error:
        print(f"failed: {error}\nrerun the same command to resume", file=sys.stderr)
        return 1
    rows, dropped = quoteusd.continuous(quoteusd.rows_from(checkpoint, points))
    write_parquet(rows, args.out)
    print(f"seconds {time.monotonic() - began:.1f} dropped_discontinuous {dropped} statuses {client.statuses}")
    print(" ".join(f"{k} {v}" for k, v in {**counts, **quoteusd.summary(rows)}.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
