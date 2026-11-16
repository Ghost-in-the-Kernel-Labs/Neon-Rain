"""The labelling pass's command line (TODO 10.1; R-049, R-050; Avalanche: R-058).

    python scripts/chain/label.py --windows DIR --quote FILE --out DIR [--from-r2 INDEX.tsv]
    python scripts/chain/label.py --chain avalanche --windows DIR --index INDEX.tsv --quote FILE --out DIR

Reads the finished `day_NNN/` folders of `--windows` (written by `scripts/chain/launches.py`; a folder without
counts.json is skipped) and SOL's USD series `--quote` (`quote_asset`, `time`, `usd`), and writes into `--out`
`launches_labelled.parquet`, `rugs.parquet` and `month_counts.json`, and prints the month table as Markdown.
`--from-r2 INDEX.tsv` first downloads, by hash, the windows whole in that index into `--windows` (the session's proxy
injects Cloudflare's key). `--chain avalanche` reads instead the census batches (`batch_<first id>/`, written by
`scripts/chain/avax_census.py frames`) of `--windows`, each file checked against its hash in `--index`, with AVAX's
USD series as `--quote`; it exits 3, writing nothing, when R-058 (1)'s mint rule catches a mint or a launch has no
USD price (R-058 (2): either returns to the ruling tier; the pass runs once, on a whole series). `--windows` and
`--out` must be outside the repository (chain data never enters it). The logic is `scripts/checks/labelpass.py`.
"""
import argparse
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from neonrain.chain.windows import windows  # noqa: E402
from scripts.chain import r2  # noqa: E402
from scripts.checks import launchfetch, labelpass, r2store  # noqa: E402

RULING = 3  # the exit of a pass that returns to the ruling tier (R-058 (2))


def inside_repository(path: Path) -> bool:
    """Whether `path` is the repository or below it."""
    return path == ROOT or ROOT in path.parents


def arguments(argv: list[str]) -> argparse.Namespace:
    """The parsed command line."""
    parser = argparse.ArgumentParser(prog="label.py", description=__doc__)
    parser.add_argument("--chain", choices=["solana", "avalanche"], default="solana")
    parser.add_argument("--windows", type=Path, required=True)
    parser.add_argument("--quote", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--from-r2", type=Path, default=None, metavar="INDEX.tsv")
    parser.add_argument("--index", type=Path, default=None, metavar="INDEX.tsv")
    return parser.parse_args(argv)


def usage_problem(args: argparse.Namespace) -> str | None:
    """Why the arguments are refused, or None."""
    if inside_repository(args.windows.resolve()) or inside_repository(args.out.resolve()):
        return "windows and out must be outside the repository; chain data never enters it"
    if args.chain == "avalanche" and (args.index is None or args.from_r2 is not None):
        return "--chain avalanche takes --index (the census batches' index.tsv) and no --from-r2"
    return None


def read(args: argparse.Namespace) -> tuple[labelpass.Frames, pl.DataFrame]:
    """The frames and the windows' (or batches') table; downloads first with --from-r2."""
    folder = args.windows.resolve()
    if args.chain == "avalanche":
        return labelpass.read_batches(folder, args.index)
    if args.from_r2 is not None:
        folder.mkdir(parents=True, exist_ok=True)
        got = labelpass.fetch_windows(r2.transport, r2store.account_id(r2.transport), args.from_r2, folder)
        print(f"downloaded windows {got}", file=sys.stderr)
    return labelpass.read_windows(folder), windows()


def unpriced(frames: labelpass.Frames, quote: pl.DataFrame) -> int:
    """The launches whose price_state is `no_usd_price`."""
    states = labelpass.price_states(frames.launches, frames.venues, quote)
    return int((states["price_state"] == "no_usd_price").sum())


def main(argv: list[str]) -> int:
    """Runs the pass; exit 2 on a usage error, 1 on a failed download or an unreadable file, 3 on a pass that
    returns to the ruling tier (Avalanche: a catch, or a launch with no USD price)."""
    args = arguments(argv)
    problem = usage_problem(args)
    if problem is not None:
        print(f"refused: {problem}", file=sys.stderr)
        return 2
    try:
        frames, table = read(args)
        quote = labelpass.read_quote(args.quote)
    except labelpass.CatchError as error:
        print(f"returns to the ruling tier: {error}", file=sys.stderr)
        return RULING
    except (launchfetch.FetchError, r2store.R2Error, OSError) as error:
        print(f"failed: {error}", file=sys.stderr)
        return 1
    missing = unpriced(frames, quote) if args.chain == "avalanche" else 0
    if missing:
        print(f"returns to the ruling tier: {missing} launches with no USD price (R-058 (2)); nothing written",
              file=sys.stderr)
        return RULING
    done = labelpass.label(frames, quote)
    document = labelpass.month_counts(frames, done, quote, table)
    labelpass.write_outputs(args.out.resolve(), done, document)
    print(labelpass.markdown(document))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
