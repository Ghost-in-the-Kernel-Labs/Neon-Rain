"""T-07's CLI (TODO 10.5); the logic is in scripts/checks/t07*.py. Synthetic rehearsals only, for now.

    PYTHONPATH=. .venv/bin/python scripts/t07.py synthetic --seed N --arm ARM --trials PATH [--sd SD] [--day D]
    PYTHONPATH=. .venv/bin/python scripts/t07.py calibrate --sd SD --trials PATH [--day D] [--workers N]
    PYTHONPATH=. .venv/bin/python scripts/t07.py probe --trials PATH --out JSON [--day D] [--workers N]

`synthetic` runs one arm (absent, planted_top, planted_bot or real) of one seed of the synthetic market, writes its
trials lines to PATH and prints the seed's numbers per target. `calibrate` runs the planted arms on seeds 0 to 2 at
noise sd SD (both planted arms, each read on its own target) and prints each planted S̄ and their mean beside the aim
of 0.03 (R-054 amended, 3 (ix)); each target's chosen sd is then written once into `t07_probe.PLANTED_NOISE_SD_TOP`
and `_BOT`. Every synthetic run uses the per-cell floor of 2 and prints it. `probe` runs seeds 3 to 12 in every arm
at those frozen sds, writes
every run's lines to PATH, and the rule's result to JSON. PATH is a scratch trials file: one under the repository's
harness/ is refused (R-052 (C) 8). The day is the lines' date, today by default.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.checks import t07_lines, t07_probe  # noqa: E402


def parser() -> argparse.ArgumentParser:
    found = argparse.ArgumentParser(prog="t07.py")
    commands = found.add_subparsers(dest="command", required=True)
    one = commands.add_parser("synthetic")
    one.add_argument("--seed", type=int, required=True)
    one.add_argument("--arm", choices=tuple(t07_probe.STREAMS), required=True)
    one.add_argument("--sd", type=float)
    tune = commands.add_parser("calibrate")
    tune.add_argument("--sd", type=float, required=True)
    every = commands.add_parser("probe")
    every.add_argument("--out", type=Path, required=True)
    for sub in (one, tune, every):
        sub.add_argument("--trials", type=Path, required=True)
        sub.add_argument("--day", type=date.fromisoformat, default=date.today())
    for sub in (tune, every):
        sub.add_argument("--workers", type=int, default=3)
    return found


def main(argv: list[str]) -> int:
    args = parser().parse_args(argv)
    trials = t07_lines.scratch(args.trials, ROOT)
    if args.command == "synthetic":
        [(_, found, manifest)] = t07_probe.measured(args.seed, {args.arm: args.sd}, (args.arm,))
        t07_probe.write_seed(trials, found, manifest, args.day)
        print(json.dumps({"floor": found.floor, **{m: t07_probe.numbers(found, m)._asdict()
                                                   for m in t07_probe.TARGETS}}))
        return 0
    if args.command == "calibrate":
        print(json.dumps(t07_probe.calibrate(trials, args.sd, args.day, args.workers)))
        return 0
    result = t07_probe.probe(trials, args.out, args.day, args.workers)
    print(json.dumps({k: result[k] for k in ("floor", "passes", "returns_to_ruling_tier", "power")}))
    return 0 if result["passes"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
