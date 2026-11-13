"""The chain store in Cloudflare R2 (R-044): bytes named by SHA-256 in the bucket `neon-rain-chain`.

    python scripts/chain/r2.py put FILE          # prints the hash; uploads nothing if the key exists with that size
    python scripts/chain/r2.py get HASH DEST     # refuses and writes nothing unless the bytes hash to HASH
    python scripts/chain/r2.py ls [PREFIX]       # `<key><TAB><size>` per object
    python scripts/chain/r2.py rm HASH           # deletes that one key

The logic is `scripts/checks/r2store.py`. The session's proxy injects the API token; the header sent is a dummy.
`CLOUDFLARE_ACCOUNT_ID` names the account, else the first account the API lists.
"""
import http.client
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from scripts.checks import r2store  # noqa: E402

TIMEOUT_SECONDS = 120


def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
    """The real transport: urllib, which follows HTTPS_PROXY and SSL_CERT_FILE."""
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
    except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
        return r2store.NETWORK, str(error).encode()


def main(argv: list[str]) -> int:
    """Runs one command; prints its result; exit 2 on a usage error, 1 on a refused or failed call."""
    command, rest = (argv[0], argv[1:]) if argv else ("", [])
    sizes = {"put": (1, 1), "get": (2, 2), "ls": (0, 1), "rm": (1, 1)}
    if command not in sizes or not sizes[command][0] <= len(rest) <= sizes[command][1]:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        account = r2store.account_id(transport)
        if command == "put":
            name, uploaded = r2store.put(transport, account, Path(rest[0]).read_bytes())
            print(name)
            print("uploaded" if uploaded else "already stored", file=sys.stderr)
        elif command == "get":
            r2store.get(transport, account, rest[0], Path(rest[1]))
        elif command == "ls":
            print("\n".join(r2store.ls(transport, account, rest[0] if rest else "")))
        else:
            r2store.rm(transport, account, rest[0])
    except r2store.R2Error as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
