"""T-08's CLI (TODO 10.4 (b)); the logic is in scripts/checks/t08*.py. Synthetic rehearsals only, for now.

    PYTHONPATH=. .venv/bin/python scripts/t08.py synthetic --seed N --pi P --trials PATH [--day YYYY-MM-DD]
    PYTHONPATH=. .venv/bin/python scripts/t08.py probe --trials PATH --out JSON [--day YYYY-MM-DD] [--workers N]

`synthetic` runs one seed of the synthetic market (π the stable share; 0 is the absent arm), writes its trials lines
to PATH and prints the seed's numbers. `probe` runs seeds 3 to 12 for π 0.5 and 0.0 (R-053 as amended, item 5),
writes every seed's lines to PATH, and the rule's result (P1, P2, A1, A2, G, undefined seeds, item 6's counts) to
JSON. PATH is a scratch trials file: one under the repository's harness/ is refused (R-052 (C) 8). The day is the
lines' date, today by default.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from neonrain.tokenharness import split  # noqa: E402
from scripts.checks import t08_probe  # noqa: E402


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="t08.py")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("synthetic")
    one.add_argument("--seed", type=int, required=True)
    one.add_argument("--pi", type=float, required=True)
    every = commands.add_parser("probe")
    every.add_argument("--out", type=Path, required=True)
    every.add_argument("--workers", type=int, default=4)
    for sub in (one, every):
        sub.add_argument("--trials", type=Path, required=True)
        sub.add_argument("--day", type=date.fromisoformat, default=date.today())
    args = parser.parse_args(argv)
    trials = t08_probe.scratch(args.trials, ROOT)
    if args.command == "synthetic":
        found, manifest = t08_probe.measured(args.seed, args.pi)
        t08_probe.write_seed(trials, found, manifest, args.day)
        print(json.dumps(t08_probe.numbers(found, split.GROUPS)._asdict()))
        return 0
    result = t08_probe.probe(trials, args.out, args.day, args.workers)
    print(json.dumps({k: result[k] for k in ("checks", "passes", "guard_dropped", "undefined_seeds",
                                               "returns_to_ruling_tier", "counts", "power")}))
    return 0 if result["passes"] and not result["returns_to_ruling_tier"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
