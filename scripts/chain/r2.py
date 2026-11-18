"""The chain store in Cloudflare R2 (R-044): bytes named by SHA-256 in the bucket `neon-rain-chain`.

    python scripts/chain/r2.py put FILE          # prints the hash; uploads nothing if the key exists with that size
    python scripts/chain/r2.py get HASH DEST     # refuses and writes nothing unless the bytes hash to HASH
    python scripts/chain/r2.py ls [PREFIX]       # `<key><TAB><size>` per object
    python scripts/chain/r2.py rm HASH           # deletes that one key

The logic is `scripts/checks/r2store.py`. In a cloud session the proxy injects the API token and the header sent is a
dummy. On Ghost's own machine (`docs/LOCAL.md`, R-062 (6)) `CLOUDFLARE_API_TOKEN` in the environment is sent as the
bearer token instead; it is never printed, logged or written, and any echo of it in an answer or an error is replaced
by `[token]` (`scrub`). `CLOUDFLARE_ACCOUNT_ID` names the account, else the first account the API lists.
"""
import http.client
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from scripts.checks import r2store  # noqa: E402

TIMEOUT_SECONDS = 120
TOKEN_VARIABLE = "CLOUDFLARE_API_TOKEN"
HIDDEN = b"[token]"


def local_token(environ: dict[str, str] | None = None) -> str | None:
    """`CLOUDFLARE_API_TOKEN`, stripped, or None when unset or empty. R2Error, naming no character of it, when it holds
    anything but printable ASCII without spaces (a header cannot carry it, and http.client would echo it)."""
    given = ((os.environ if environ is None else environ).get(TOKEN_VARIABLE) or "").strip()
    if not given:
        return None
    if any(not "!" <= c <= "~" for c in given):
        raise r2store.R2Error(f"{TOKEN_VARIABLE} holds a space or a character a header cannot carry; "
                              "copy the token again (it is not shown here)")
    return given


def scrub(data: bytes, token: str | None) -> bytes:
    """The bytes with every copy of the token replaced by `[token]`."""
    return data.replace(token.encode(), HIDDEN) if token else data


def make_transport(token: str | None, send: r2store.Transport | None = None) -> r2store.Transport:
    """The transport: `send` (urllib by default) with the bearer token when one is given, the proxy's dummy when not;
    whatever comes back is scrubbed of the token."""
    inner = transport if send is None else send

    def local(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        sent = {**headers, "Authorization": f"Bearer {token}"} if token else headers
        status, data = inner(method, url, sent, body)
        return status, scrub(data, token)

    return local


def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
    """The urllib transport, which follows HTTPS_PROXY and SSL_CERT_FILE."""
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
        send = make_transport(local_token())
        account = r2store.account_id(send)
        if command == "put":
            name, uploaded = r2store.put(send, account, Path(rest[0]).read_bytes())
            print(name)
            print("uploaded" if uploaded else "already stored", file=sys.stderr)
        elif command == "get":
            r2store.get(send, account, rest[0], Path(rest[1]))
        elif command == "ls":
            print("\n".join(r2store.ls(send, account, rest[0] if rest else "")))
        else:
            r2store.rm(send, account, rest[0])
    except r2store.R2Error as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
