"""The holders' histories' command line (TODO 10.2/10.4; R-043, R-045 b).

    python scripts/chain/histories.py fetch --universe DIR --windows holder --out DIR [--store] [--limit-wallets N]
        [--route helius|alchemy] [--per-second R]

For each holder window of `neonrain.chain.windows.windows()` (every window, R-045 (b) as amended 2026-11-18), reads `UNIVERSE/day_NNN/` (the
window fetcher's frames, `scripts/chain/launches.py`) and writes `OUT/day_NNN/` with `wallets` and `wallet_trades` as
Parquet and `counts.json`: the sampled holders' own pump.fun trades in the six months before their first buy. `--store`
uploads each file to R2 by its SHA-256 and appends `day_index<TAB>file<TAB>sha256` to `OUT/index.tsv`; a window whose
three lines are there is skipped, so a rerun resumes (without `--store`, a window whose counts.json was not cut by
`--limit-wallets`). `--limit-wallets N` fetches each window's first N sampled wallets only (a pilot). OUT must be
outside the repository and not the universe folder. A page that fails after the retries fails the window whole (exit 1,
nothing of it in index.tsv). `--route alchemy` sends the same `getTransactionsForAddress` calls to Alchemy's Solana
address (`scripts/chain/quote_usd.py`'s, at its rate unless `--per-second` is given); Helius is the default. The logic
is `scripts/checks/historyfetch.py`; the session's proxy injects Helius's, Alchemy's and Cloudflare's keys.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from neonrain.chain.windows import windows  # noqa: E402
from scripts.chain import quote_usd, r2  # noqa: E402
from scripts.checks import historyfetch, launchfetch, quoteusd, r2store  # noqa: E402


def main(argv: list[str]) -> int:
    """Runs `fetch`; exit 2 on a usage error, 1 on a failed window."""
    parser = argparse.ArgumentParser(prog="histories.py", description=__doc__)
    parser.add_argument("command", choices=["fetch"])
    parser.add_argument("--universe", type=Path, required=True)
    parser.add_argument("--windows", choices=["holder"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--store", action="store_true")
    parser.add_argument("--limit-wallets", type=int, default=None)
    parser.add_argument("--route", choices=["helius", "alchemy"], default="helius")
    parser.add_argument("--per-second", type=float, default=None,
                        help="requests a second; Helius's free plan answers 429 'max usage reached' over an interval "
                             f"(default {quoteusd.MAX_PER_SECOND} on Helius, {quote_usd.ALCHEMY_PER_SECOND} on Alchemy)")
    args = parser.parse_args(argv)
    out, universe = args.out.resolve(), args.universe.resolve()
    if ROOT in out.parents or out == ROOT:
        print(f"refused: {out} is inside the repository; chain data never enters it", file=sys.stderr)
        return 2
    if out == universe:
        print("refused: --out is the universe folder (counts.json would be overwritten)", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    url, rate = ((quote_usd.ALCHEMY_URL, quote_usd.ALCHEMY_PER_SECOND) if args.route == "alchemy"
                 else (quoteusd.URL, quoteusd.MAX_PER_SECOND))
    per_second = rate if args.per_second is None else args.per_second
    fetcher = historyfetch.HistoryFetcher(quoteusd.Client(quote_usd.transport, time.monotonic, time.sleep, url,
                                                           per_second), time.sleep)
    try:
        store = (r2.transport, r2store.account_id(r2.transport)) if args.store else None
        done = historyfetch.run(fetcher, windows(), universe, out, time.monotonic, store, args.limit_wallets)
    except (launchfetch.FetchError, r2store.R2Error) as error:
        print(f"failed: {error}\nrerun the same command to resume", file=sys.stderr)
        return 1
    for day_index, what in done:
        print(f"window {day_index}: {what}")
    print(f"requests {fetcher.client.requests}, transactions {fetcher.transactions}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
