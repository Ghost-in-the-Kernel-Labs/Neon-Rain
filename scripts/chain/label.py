"""The labelling pass's command line (TODO 10.1; R-049, R-050).

    python scripts/chain/label.py --windows DIR --quote FILE --out DIR [--from-r2 INDEX.tsv]

Reads the finished `day_NNN/` folders of `--windows` (written by `scripts/chain/launches.py`; a folder without
counts.json is skipped) and SOL's USD series `--quote` (`quote_asset`, `time`, `usd`), and writes into `--out`
`launches_labelled.parquet`, `rugs.parquet` and `month_counts.json`, and prints the month table as Markdown.
`--from-r2 INDEX.tsv` first downloads, by hash, the windows whole in that index into `--windows` (the session's proxy
injects Cloudflare's key). `--windows` and `--out` must be outside the repository (chain data never enters it). The
logic is `scripts/checks/labelpass.py`.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from neonrain.chain.windows import windows  # noqa: E402
from scripts.chain import r2  # noqa: E402
from scripts.checks import launchfetch, labelpass, r2store  # noqa: E402


def inside_repository(path: Path) -> bool:
    """Whether `path` is the repository or below it."""
    return path == ROOT or ROOT in path.parents


def main(argv: list[str]) -> int:
    """Runs the pass; exit 2 on a usage error, 1 on a failed download or an unreadable file."""
    parser = argparse.ArgumentParser(prog="label.py", description=__doc__)
    parser.add_argument("--windows", type=Path, required=True)
    parser.add_argument("--quote", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--from-r2", type=Path, default=None, metavar="INDEX.tsv")
    args = parser.parse_args(argv)
    folder, out = args.windows.resolve(), args.out.resolve()
    if inside_repository(folder) or inside_repository(out):
        print("refused: windows and out must be outside the repository; chain data never enters it", file=sys.stderr)
        return 2
    try:
        if args.from_r2 is not None:
            folder.mkdir(parents=True, exist_ok=True)
            got = labelpass.fetch_windows(r2.transport, r2store.account_id(r2.transport), args.from_r2, folder)
            print(f"downloaded windows {got}", file=sys.stderr)
        frames = labelpass.read_windows(folder)
        quote = labelpass.read_quote(args.quote)
    except (launchfetch.FetchError, r2store.R2Error, OSError) as error:
        print(f"failed: {error}", file=sys.stderr)
        return 1
    done = labelpass.label(frames, quote)
    document = labelpass.month_counts(frames, done, quote, windows())
    labelpass.write_outputs(out, done, document)
    print(labelpass.markdown(document))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
