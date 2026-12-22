"""T-08's CLI (TODO 10.4 (b)); the logic is in scripts/checks/t08*.py.

    PYTHONPATH=. .venv/bin/python scripts/t08.py synthetic --seed N --pi P --trials PATH [--day YYYY-MM-DD]
    PYTHONPATH=. .venv/bin/python scripts/t08.py probe --trials PATH --out JSON [--day YYYY-MM-DD] [--workers N] [--second]

`synthetic` runs one seed of the synthetic market (π the stable share; 0 is the absent arm), writes its trials lines
to PATH and prints the seed's numbers. `probe` runs seeds 3 to 12 for π 0.5 and 0.0 (R-053 as amended, item 5),
writes every seed's lines to PATH, and the rule's result (P1, P2, A1, A2, G, undefined seeds, item 6's counts) to
JSON; `--second` runs R-057 (2) 3's second probe instead (seeds 13 to 22, the 96-day warm-up, the same rule).
PATH is a scratch trials file: one under the repository's harness/ is refused (R-052 (C) 8). The day is the
lines' date, today by default.

    PYTHONPATH=. .venv/bin/python scripts/t08.py real --windows DIR --histories DIR --quote FILE [--labels FILE]
        [--universe-index FILE] [--histories-index FILE] [--manifest NAME=FILE ...]
        [--run --trials PATH [--day YYYY-MM-DD]]

`real` assembles the real inputs (`scripts/checks/t08_real.py`: the universe's windows, the holders' histories, the
SOL/USD series, the labelling pass's `launches_labelled.parquet`), checks them, and prints the counts and what it
refuses on as JSON. It runs T-08 only with both `--run` and `--trials` (the real file is written once, R-052 (C) 8);
`--run` alone is a usage error. The data manifest (R-057 (4)): `universe_index` and `histories_index` (the index
files, which also check every window file read against its hash, refused on a mismatch), `quote_usd` (`--quote`) and
`launches_labelled` (`--labels`), each the file's SHA-256, and `address_labels`, computed by the assembler;
`--manifest` adds a key by name. Under `--run` the keys must be exactly these five: a missing, repeated or extra one
exits 2 before anything is read; a dry assembly may have none. Exit 1 when the assembly refuses. A launch whose
transfers are incomplete is left out whole and counted under `left_out` (R-057 as amended 2026-11-18); the dry
assembly builds every kept launch's ledger at every cell and prints the phantom-holder bound (`phantom`).

    PYTHONPATH=. .venv/bin/python scripts/t08.py real --chain avalanche --census DIR --census-index FILE
        --histories DIR --quote FILE [--labels FILE] [--reading lower|middle|upper]

On Avalanche (R-058 (3) and its third amendment) `real` is the dry assembly only (`scripts/checks/avaxt08.py`'s
`assemble`: the census batches checked against their index, the histories against theirs, the holder rule `all`,
the labels and the AVAX/USD series), printing the scored-row counts under one reading (lower by default); `--run`
is refused (exit 2: no trial on Avalanche before T-08's Solana line, R-051, R-056), as is a missing `--census` or
`--census-index`; Solana's path needs `--windows` (exit 2 without). Exit 1 when the assembly refuses.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from neonrain.tokenharness import split  # noqa: E402
from neonrain.chain import arena_history  # noqa: E402
from scripts.checks import avaxt08, labelpass, launchfetch, t08_probe, t08_real  # noqa: E402


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="t08.py")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("synthetic")
    one.add_argument("--seed", type=int, required=True)
    one.add_argument("--pi", type=float, required=True)
    every = commands.add_parser("probe")
    every.add_argument("--out", type=Path, required=True)
    every.add_argument("--workers", type=int, default=4)
    every.add_argument("--second", action="store_true")
    real = commands.add_parser("real")
    for name in ("--histories", "--quote"):
        real.add_argument(name, type=Path, required=True)
    for name in ("--windows", "--labels", "--universe-index", "--histories-index", "--census", "--census-index"):
        real.add_argument(name, type=Path, default=None)
    real.add_argument("--chain", choices=["solana", "avalanche"], default="solana")
    real.add_argument("--reading", choices=list(arena_history.READINGS), default="lower")
    real.add_argument("--manifest", nargs="*", default=[], metavar="NAME=FILE")
    real.add_argument("--run", action="store_true")
    for sub in (one, every, real):
        sub.add_argument("--trials", type=Path, required=sub is not real)
        sub.add_argument("--day", type=date.fromisoformat, default=date.today())
    args = parser.parse_args(argv)
    if args.command == "real":
        return real_command(args)
    trials = t08_probe.scratch(args.trials, ROOT)
    if args.command == "synthetic":
        found, manifest = t08_probe.measured(args.seed, args.pi)
        t08_probe.write_seed(trials, found, manifest, args.day)
        print(json.dumps(t08_probe.numbers(found, split.GROUPS)._asdict()))
        return 0
    result = t08_probe.probe(trials, args.out, args.day, args.workers, args.second)
    print(json.dumps({k: result[k] for k in ("checks", "passes", "guard_dropped", "undefined_seeds",
                                               "returns_to_ruling_tier", "counts", "power")}))
    return 0 if result["passes"] and not result["returns_to_ruling_tier"] else 1


def real_command(args: argparse.Namespace) -> int:
    """`real`: assemble, check, print the counts; T-08 runs only with --run and --trials."""
    if args.chain == "avalanche":
        return avalanche_command(args)
    if args.windows is None:
        print("refused: Solana's real assembly needs --windows", file=sys.stderr)
        return 2
    if args.run and args.trials is None:
        print("refused: --run needs --trials, the trials file T-08 writes once (R-052 (C) 8)", file=sys.stderr)
        return 2
    files = {"universe_index": args.universe_index, "histories_index": args.histories_index, "quote_usd": args.quote,
             "launches_labelled": args.labels}
    named = [(k, p) for k, p in files.items() if p is not None and p.exists()]
    named += [(name, Path(path)) for name, path in (m.split("=", 1) for m in args.manifest)]
    problems = t08_real.manifest_problems([k for k, _ in named] + ["address_labels"])
    if args.run and problems:
        print("refused: the run's manifest (R-057 (4)): " + "; ".join(problems), file=sys.stderr)
        return 2
    manifest = {name: t08_real.sha256(path) for name, path in named}
    try:
        report, inputs = t08_real.assemble(args.windows, args.histories, args.quote, args.labels, manifest,
                                           (args.universe_index, args.histories_index))
    except t08_real.NotReady as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    if inputs is None:
        return 1
    if not args.run:
        print("not run: T-08 runs once, with --run and --trials (R-052 (C) 8)", file=sys.stderr)
        return 0
    print(json.dumps({"trials_so_far": t08_real.run_once(inputs, args.trials, args.day, report["left_out"])}))
    return 0


def avalanche_command(args: argparse.Namespace) -> int:
    """`real --chain avalanche`: the dry assembly's counts only (the module docstring)."""
    if args.run:
        print("refused: no T-08 trial on Avalanche before T-08's Solana line (R-051, R-056; R-058 (5))",
              file=sys.stderr)
        return 2
    if args.census is None or args.census_index is None:
        print("refused: Avalanche's real assembly needs --census and --census-index", file=sys.stderr)
        return 2
    try:
        report = avaxt08.assemble(args.census, args.census_index, args.histories, args.quote, args.labels,
                                  args.reading)
    except (t08_real.NotReady, launchfetch.FetchError, labelpass.CatchError) as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    return 1 if report["refused"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
