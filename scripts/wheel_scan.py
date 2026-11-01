"""R-038 layer 5, the rule-based scan of what an update adds (docs/rules/dependencies.md, docs/SUPPLY-CHAIN.md).

    python3 -I scripts/wheel_scan.py --new NEW_TREE [--old OLD_TREE] [--out FILE]

NEW_TREE and OLD_TREE are unpacked wheels (scripts/fetch_wheel.py makes them, outside the repository). Without --old
the whole of NEW_TREE counts as added: a new package's review. It only reads files; it never imports or runs anything
from inside a package. Exit 0 with or without findings (a finding is a hunk the reviewer must explain); 2 for usage.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.checks import wheel_scan  # noqa: E402


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="the rule-based scan of an update (R-038)")
    parser.add_argument("--new", type=Path, required=True)
    parser.add_argument("--old", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    options = parser.parse_args(argv)
    text, _count = wheel_scan.report(options.old, options.new)
    if options.out:
        options.out.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
