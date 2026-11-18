"""The viewer's data from a clone of Neon-Rain-Data, or from R2, into a data folder outside the repository (R-062 (6),
R-064, docs/LOCAL.md):

    python scripts/pull_data.py --source ../neon-rain-data --data DIR [--list data/viewer.tsv]
    .venv\\Scripts\\python scripts\\pull_data.py --source ..\\neon-rain-data --data C:\\nr-data   (Windows, PowerShell)
    python scripts/pull_data.py --data DIR          (Ghost: from R2, with his token)

Every file of the list goes to DIR at its relative path, its hash checked before it is renamed into place; a file
already there with the right hash is skipped, so an interrupted pull is resumed by running it again. Refuses a DIR
inside the repository (chain data never enters it) or inside the clone. With `--source CLONE` each file is copied
from `CLONE/chain/<its path>` (Data D-003): no network request is made and no token is read. Without it, each is
downloaded from R2 by its SHA-256; the token: `CLOUDFLARE_API_TOKEN` when set (Ghost's own, read-only; with it
`CLOUDFLARE_ACCOUNT_ID` is required), else the cloud session's proxy injects one (`scripts/chain/r2.py`). The token
is never printed. Exit 0 when every file is in place, 1 when any failed (the clone lacks it, or its bytes differ) or
the call was refused, 2 on a usage error. The logic is `scripts/checks/pull.py`; standard library only.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.chain import r2  # noqa: E402
from scripts.checks import pull, r2store  # noqa: E402

LIST = ROOT / "data" / "viewer.tsv"
ACCOUNT_VARIABLE = "CLOUDFLARE_ACCOUNT_ID"


def main(argv: list[str], send: r2store.Transport | None = None, environ: dict[str, str] | None = None) -> int:
    """Runs the pull; `send` and `environ` are the tests' (urllib and os.environ by default)."""
    parser = argparse.ArgumentParser(description="the viewer's data from a Neon-Rain-Data clone or R2 (docs/LOCAL.md)")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--list", type=Path, default=LIST)
    parser.add_argument("--source", type=Path, help="a local clone of Neon-Rain-Data: copy from its chain/, no network")
    args = parser.parse_args(argv)
    data = args.data.resolve()
    if pull.inside(data, ROOT):
        print(f"refused: {data} is inside the repository; chain data never enters it", file=sys.stderr)
        return 2
    if args.source is not None:
        return from_source(args.source.resolve(), data, args.list)
    env = os.environ if environ is None else environ
    try:
        rows = pull.parse(args.list.read_text(encoding="utf-8"))
        token = r2.local_token(env)
        if token and not env.get(ACCOUNT_VARIABLE):
            print(f"refused: with {r2.TOKEN_VARIABLE} set, set {ACCOUNT_VARIABLE} too (docs/LOCAL.md)", file=sys.stderr)
            return 2
        transport = r2.make_transport(token, send)
        account = r2store.account_id(transport, env)
        data.mkdir(parents=True, exist_ok=True)
        counts = pull.pull(rows, data, lambda name, dest: r2store.get(transport, account, name, dest), print)
    except (pull.ListError, r2store.R2Error, OSError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted: run the same command again to resume", file=sys.stderr)
        return 1
    print(pull.summary(counts, data))
    return 1 if counts["failed"] else 0


def from_source(clone: Path, data: Path, listed: Path) -> int:
    """The pull from a local clone of Neon-Rain-Data: no transport is made, no environment variable read."""
    if pull.inside(data, clone):
        print(f"refused: {data} is inside the clone {clone}; give a data folder outside both", file=sys.stderr)
        return 2
    source = clone / pull.SOURCE_FOLDER
    if not source.is_dir():
        print(f"refused: {clone} has no {pull.SOURCE_FOLDER}/ folder; is it a clone of Neon-Rain-Data?", file=sys.stderr)
        return 2
    try:
        rows = pull.parse(listed.read_text(encoding="utf-8"))
        data.mkdir(parents=True, exist_ok=True)
        counts = pull.pull(rows, data, pull.copier(source, data), print)
    except (pull.ListError, OSError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted: run the same command again to resume", file=sys.stderr)
        return 1
    print(pull.summary(counts, data))
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
