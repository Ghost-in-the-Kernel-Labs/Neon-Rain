"""The viewer's data from R2 into a data folder outside the repository (R-062 (6), docs/LOCAL.md):

    python scripts/pull_data.py --data DIR [--list data/viewer.tsv]
    .venv\\Scripts\\python scripts\\pull_data.py --data C:\\nr-data          (Windows, PowerShell)

Every file of the list is downloaded by its SHA-256 to DIR at its relative path, its hash checked before it is renamed
into place; a file already there with the right hash is skipped, so an interrupted pull is resumed by running it again.
Refuses a DIR inside the repository (chain data never enters it). The token: `CLOUDFLARE_API_TOKEN` when set (Ghost's
own, read-only; with it `CLOUDFLARE_ACCOUNT_ID` is required), else the cloud session's proxy injects one
(`scripts/chain/r2.py`). The token is never printed. Exit 0 when every file is in place, 1 when any failed or the
call was refused, 2 on a usage error. The logic is `scripts/checks/pull.py`; standard library only.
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
    parser = argparse.ArgumentParser(description="the viewer's data from R2 (docs/LOCAL.md)")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--list", type=Path, default=LIST)
    args = parser.parse_args(argv)
    env = os.environ if environ is None else environ
    data = args.data.resolve()
    if pull.inside(data, ROOT):
        print(f"refused: {data} is inside the repository; chain data never enters it", file=sys.stderr)
        return 2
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


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
