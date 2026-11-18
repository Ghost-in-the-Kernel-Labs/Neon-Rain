"""Writes the viewer's list of hashes (R-062 (6)) from a data folder:

    .venv/bin/python scripts/viewer_list.py --data /home/user/nr-data [--out data/viewer.tsv] [--store]

`--store` first puts each listed file in R2 (`scripts/chain/r2.py`'s put: nothing uploaded when the key is there with
that size), so every hash the list names can be pulled. The logic and the files chosen are
`scripts/checks/viewerlist.py`. Prints the count and size.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.chain import r2  # noqa: E402
from scripts.checks import r2store, viewerlist  # noqa: E402


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="the viewer's list of hashes")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "viewer.tsv")
    parser.add_argument("--store", action="store_true")
    args = parser.parse_args(argv)
    store = None
    try:
        if args.store:
            transport = r2.make_transport(r2.local_token())
            account = r2store.account_id(transport)

            def store(content: bytes) -> None:
                r2store.put(transport, account, content)

        rows = viewerlist.write(args.data, args.out, store)
    except r2store.R2Error as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(f"{len(rows)} files, {sum(r.size for r in rows) / 1e6:.1f} MB -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
