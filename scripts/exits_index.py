"""Builds the exit index the front end's past-exits panel reads (R-059's sixth amendment (7)):

    .venv/bin/python scripts/exits_index.py --data /home/user/nr-data

reads `<data>/avax/histories/histories.jsonl` and `<data>/avax/census/`, writes `<data>/avax/exits/` (`legs.parquet`,
`entries.parquet`, `index.json`); refuses an output folder inside the repository (chain data never enters it). The
logic is `scripts/checks/exitsindex.py`. Prints the counts, the census check, the size and the seconds.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.checks import exitsindex  # noqa: E402


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="the exit index of the Avalanche histories")
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args(argv)
    data = args.data.resolve()
    out = data / "avax" / "exits"
    if out == ROOT or ROOT in out.parents:
        print(f"refused: {out} is inside the repository", file=sys.stderr)
        return 1
    histories = data / "avax" / "histories" / "histories.jsonl"
    if not histories.is_file():
        print(f"refused: no {histories}", file=sys.stderr)
        return 1
    start = time.monotonic()
    record = exitsindex.build(histories, data / "avax" / "census", out)
    size = sum(p.stat().st_size for p in out.iterdir() if p.is_file())
    print(f"{record['entries']} entries, {record['legs']} legs, {record['launchpad_tokens']} launchpad tokens; "
          f"census check {record['census_check']}; {size / 1e6:.2f} MB in {time.monotonic() - start:.1f} s -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
