"""Check the goldens against the harnesses, or write them (docs/HARNESS.md HAR-14, docs/TOKENHARNESS.md TKH-28, AGT-05).

    .venv/bin/python scripts/goldens.py                       # both directories; exit 1 and say how each golden differs
    .venv/bin/python scripts/goldens.py --token               # only the token harness's
    .venv/bin/python scripts/goldens.py --write               # the equity freeze: the first write, no decision
    .venv/bin/python scripts/goldens.py --write --token       # the token freeze (9.7): the first write, no decision
    .venv/bin/python scripts/goldens.py --write --decision R-0nn   # a change, under a decision in force

--write writes one directory (the equity one, or the token one with --token) and refuses a change to a golden that
comes with no decision in force in theGhost.md.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from neonrain.harness import goldens  # noqa: E402
from neonrain.tokenharness import goldens as token_goldens  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DIRECTORY = ROOT / "harness" / "goldens"
TOKEN_DIRECTORY = ROOT / "harness" / "token_goldens"


def main() -> int:
    parser = argparse.ArgumentParser(description="the harnesses' goldens")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--token", action="store_true", help="the token harness only")
    parser.add_argument("--decision", default=None)
    options = parser.parse_args()
    ghost = (ROOT / "theGhost.md").read_text()
    if options.write:
        module, directory = (token_goldens, TOKEN_DIRECTORY) if options.token else (goldens, DIRECTORY)
        files = module.compute()
        try:
            written = module.write(directory, files, ghost, options.decision)
        except module.GoldenChange as refused:
            print(f"goldens: refused: {refused}")
            return 1
        print(f"goldens: wrote {len(written)} of {len(files)}")
        return 0
    problems: list[str] = []
    counts: list[str] = []
    for name, module, directory in [("equity", goldens, DIRECTORY), ("token", token_goldens, TOKEN_DIRECTORY)]:
        if options.token and name == "equity":
            continue
        files = module.compute()
        found = module.check(directory, files, ghost)
        problems += [f"{name}: {line}" for line in found]
        counts.append(f"{len(files)} {name}")
    print("\n".join(problems) if problems else f"goldens: {' and '.join(counts)} identical")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
