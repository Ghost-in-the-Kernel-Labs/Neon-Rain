"""The viewer as a standalone package for a reviewer's own machine (Ghost's order 2026-11-18):

    .venv/bin/python scripts/export_viewer.py --out DIR [--data DATA]

Writes DIR (new or empty, outside the repository) with the viewer's import closure, its page, its lock and a README;
with `--data`, DIR/data holds Avalanche's census frames and names table from DATA, each checked against
`data/viewer.tsv`. Then DIR.zip and DIR.zip.sha256 beside it. Prints what the leak grep found, the size and the hash.
The logic is `scripts/checks/viewerexport.py`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import polars as pl  # noqa: E402

from scripts.checks import viewerexport  # noqa: E402


def launches(data: Path) -> int:
    """How many launches the sample's launches frames hold."""
    rows = viewerexport.sample_rows((ROOT / viewerexport.LISTING).read_text())
    files = [data / path for path, _, _ in rows if path.endswith("launches.parquet")]
    return sum(pl.read_parquet(path).height for path in files if path.is_file())


def size(folder: Path) -> int:
    """Bytes of every file under folder."""
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=None, help="a data folder whose Avalanche census is packed")
    args = parser.parse_args(argv)
    problem = viewerexport.out_problem(args.out, ROOT)
    if problem:
        print(f"refused: {problem}", file=sys.stderr)
        return 2
    out = args.out.resolve()
    found = viewerexport.build(ROOT, out, args.data, launches(args.data) if args.data else None)
    for line in found["leaks"] + found["readme"] + found["data"]:
        print(line)
    data = out / "data"
    print(f"{found['members']} files of code, page, lock and README; data {size(data) if data.is_dir() else 0:,} bytes; "
          f"package {size(out):,} bytes; {found['zip']} {found['zip'].stat().st_size:,} bytes, sha256 {found['sha256']}")
    return 1 if found["readme"] or found["data"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
