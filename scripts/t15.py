"""T-15's CLI (TODO 10.9, R-066); the logic is in scripts/checks/t15*.py.

    PYTHONPATH=. .venv/bin/python scripts/t15.py probe --out JSON DATA
    PYTHONPATH=. .venv/bin/python scripts/t15.py real DATA [--run --probe JSON --trials PATH [--day D]]

DATA is `--windows DIR --quote FILE --labels FILE [--universe-index FILE]`. `probe` runs the power probe on the real
live cells with stand-in holder inputs, writes every seed's numbers to JSON and prints the rule's answer. `real`
assembles the real inputs, checks them for a leak and prints counts; no model is fitted. It runs T-15 only with
`--run`, `--trials`, the universe's index and a probe's JSON that allows the run ("T-15": no run when the probe fails
or its power is under 5 of 10 on both targets); the real trials file is written once. Exit 1 when the data refuses, 2
when the command does.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from neonrain.tokenharness import targets as tg  # noqa: E402
from scripts.checks import t08_real, t15_probe, t15_real  # noqa: E402


def parser() -> argparse.ArgumentParser:
    found = argparse.ArgumentParser(prog="t15.py")
    commands = found.add_subparsers(dest="command", required=True)
    probe, real = commands.add_parser("probe"), commands.add_parser("real")
    for sub in (probe, real):
        for name in ("--windows", "--quote", "--labels"):
            sub.add_argument(name, type=Path, required=True)
        sub.add_argument("--universe-index", type=Path)
    probe.add_argument("--out", type=Path, required=True)
    real.add_argument("--run", action="store_true")
    real.add_argument("--probe", type=Path)
    real.add_argument("--trials", type=Path)
    real.add_argument("--day", type=date.fromisoformat, default=date.today())
    return found


def refusal(args: argparse.Namespace) -> str | None:
    """Why `real --run` may not run, before any data is read; None when it may."""
    if args.trials is None or args.probe is None or args.universe_index is None:
        return "--run needs --trials, --probe and --universe-index"
    if not json.loads(args.probe.read_text())["run_allowed"]:
        return "the power probe does not allow the run (R-066 (5))"
    return None


def main(argv: list[str]) -> int:
    args = parser().parse_args(argv)
    why = refusal(args) if args.command == "real" and args.run else None
    if why:
        print(f"refused: {why}", file=sys.stderr)
        return 2
    try:
        given = t15_real.base(args.windows, args.quote, args.labels, args.universe_index)
    except t08_real.NotReady as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 1
    if args.command == "probe":
        found = t15_probe.probe(given.rows, given.market.launches, tg.TargetConfig().H, t08_real.REAL_SPANS)
        args.out.write_text(json.dumps(found, indent=1) + "\n")
        print(json.dumps({k: v for k, v in found.items() if k != "seeds"}))
        return 0
    report, rows = t15_real.assemble(given)
    print(json.dumps(report, sort_keys=True))
    if rows is None:
        return 1
    if not args.run:
        print("not run: T-15 runs once, with --run, --probe and --trials", file=sys.stderr)
        return 0
    files = {"universe_index": args.universe_index, "quote_usd": args.quote, "launches_labelled": args.labels}
    manifest = {name: t08_real.sha256(path) for name, path in files.items()}
    print(json.dumps(t15_real.run_once(rows, given, manifest, args.trials, args.day)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
