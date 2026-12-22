"""ROADMAP 10.6, what a top looked like: the measurement of `scripts/checks/tops.py` on the real design slice.

    PYTHONPATH=. .venv/bin/python scripts/probe/tops.py --windows DIR --quote FILE --labels FILE --index FILE

Prints the summary as JSON (a table's worth of quartiles over launches). It reads the design slice only, writes nothing
and is no trial.
"""
import argparse
import json
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.checks import labelpass, launchfetch, t08_real, tops  # noqa: E402


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="tops.py")
    for name in ("--windows", "--quote", "--labels", "--index"):
        parser.add_argument(name, type=Path, required=True)
    args = parser.parse_args(argv)
    t08_real.verify(args.windows, args.index, launchfetch.FILES)
    market = t08_real.market(labelpass.read_windows(args.windows), pl.read_parquet(args.labels),
                             labelpass.read_quote(args.quote))
    print(json.dumps(tops.summary(*tops.measure(market))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
