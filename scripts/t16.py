"""T-16's CLI (TODO 10.9, R-067); the logic is in scripts/checks/t16*.py.

    PYTHONPATH=. .venv/bin/python scripts/t16.py probe OLD
    PYTHONPATH=. .venv/bin/python scripts/t16.py fetch --out DIR [--limit N]
    PYTHONPATH=. .venv/bin/python scripts/t16.py prepare --windows DIR --old-quote FILE --new-quote FILE --out DIR
    PYTHONPATH=. .venv/bin/python scripts/t16.py real OLD NEW [--run --trials PATH [--day D]]

OLD is `--old-windows DIR --old-index FILE --old-quote FILE --old-labels FILE`, NEW the same with `--new-`, its quote
and labels those `prepare` wrote. `probe` prints the power on the old sample with stand-in holder inputs. `fetch`
reads the 105 windows through Helius, stores each in R2 and resumes by DIR/index.tsv; it **spends Helius credits**, so
it waits on Ghost's word (R-067 (6)), and stops at the cap, counted in DIR/credits.txt. `prepare` labels the new
launches; the new USD series comes from `scripts/chain/quote_usd.py fetch --route public`. `real` assembles, checks
for a leak and prints counts; it fits and writes only with `--run` and `--trials`, once. DIR must be outside the
repository. Exit 1 when the data refuses or a fetch stops, 2 when the command does.
"""
import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.chain import quote_usd, r2  # noqa: E402
from scripts.checks import launchfetch, quoteusd, r2store, t08_real, t15_real, t16_fetch, t16_probe, t16_real  # noqa: E402

FILES = {"index": "universe_index", "quote": "quote_usd", "labels": "launches_labelled"}


def parser() -> argparse.ArgumentParser:
    found = argparse.ArgumentParser(prog="t16.py")
    commands = found.add_subparsers(dest="command", required=True)
    probe, fetch, prepare, real = (commands.add_parser(n) for n in ("probe", "fetch", "prepare", "real"))
    for sub, sides in ((probe, ("old",)), (real, ("old", "new"))):
        for side in sides:
            for name in ("windows", *FILES):
                sub.add_argument(f"--{side}-{name}", type=Path, required=True)
    fetch.add_argument("--out", type=Path, required=True)
    fetch.add_argument("--limit", type=int)
    for name in ("--windows", "--old-quote", "--new-quote", "--out"):
        prepare.add_argument(name, type=Path, required=True)
    real.add_argument("--run", action="store_true")
    real.add_argument("--trials", type=Path)
    real.add_argument("--day", type=date.fromisoformat, default=date.today())
    return found


def base(args: argparse.Namespace, side: str) -> t15_real.Base:
    """One sample's base, its windows checked against its index."""
    return t15_real.base(*(getattr(args, f"{side}_{name}") for name in ("windows", "quote", "labels", "index")))


def fetch_command(args: argparse.Namespace) -> int:
    """The new windows, stored as they come; FetchError (the cap among them) stops it and a rerun resumes."""
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    client = quoteusd.Client(quote_usd.transport, time.monotonic, time.sleep)
    fetcher = t16_fetch.Capped(client, time.sleep, out / "credits.txt")
    store = (r2.transport, r2store.account_id(r2.transport))
    done = launchfetch.run(fetcher, t16_fetch.table(), "all", out, time.monotonic, store, args.limit)
    print(json.dumps({"windows": len(done), "credits": fetcher.spent()}))
    return 0


def real_command(args: argparse.Namespace) -> int:
    """The dry assembly; the run only with --run."""
    old, new = base(args, "old"), base(args, "new")
    report, rows = t16_real.assemble(old, new)
    print(json.dumps(report, sort_keys=True))
    if rows is None:
        return 1
    if not args.run:
        print("not run: T-16 runs once, with --run and --trials", file=sys.stderr)
        return 0
    files = {f"{side}_{key}": t08_real.sha256(getattr(args, f"{side}_{name}"))
             for side in ("old", "new") for name, key in FILES.items()}
    print(json.dumps(t16_real.run_once(old, new, rows, files, args.trials, args.day)))
    return 0


def main(argv: list[str]) -> int:
    args = parser().parse_args(argv)
    if args.command == "real" and args.run and args.trials is None:
        print("refused: --run needs --trials", file=sys.stderr)
        return 2
    if args.command in ("fetch", "prepare") and args.out.resolve().is_relative_to(ROOT):
        print("refused: chain data never enters the repository", file=sys.stderr)
        return 2
    try:
        if args.command == "fetch":
            return fetch_command(args)
        if args.command == "real":
            return real_command(args)
        if args.command == "prepare":
            print(json.dumps(t16_real.prepare(args.windows, args.old_quote, args.new_quote, args.out)))
            return 0
        given = base(args, "old")
        for row in t16_probe.probe(given.rows, given.market.launches, t16_real.HORIZON):
            print(json.dumps(row), flush=True)
        return 0
    except (t08_real.NotReady, launchfetch.FetchError, r2store.R2Error) as stopped:
        print(f"stopped: {stopped}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
