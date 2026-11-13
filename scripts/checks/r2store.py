"""The chain store's R2 client, as a library (R-044): bytes named by their SHA-256 in the bucket `neon-rain-chain`.

The key of a blob is `sha256/<first two hex>/<64 hex>`. Every call goes through a `transport(method, url, headers,
body) -> (status, body bytes)`, so the tests run offline; `scripts/chain/r2.py` supplies the real one (urllib, the
session's proxy). The header sent is `Authorization: Bearer dummy`: the proxy replaces it, and no token is ever
written here. Nothing in this file reads the clock or the network on its own.
"""
import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote, urlencode

API = "https://api.cloudflare.com/client/v4"
BUCKET = "neon-rain-chain"
HEADERS = {"Authorization": "Bearer dummy"}
HASH_LENGTH = 64
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class R2Error(Exception):
    """A call that failed or a download that was refused; the message says why."""


def check_hash(name: str) -> str:
    """The name if it is a lowercase SHA-256 hex digest, else R2Error."""
    if len(name) != HASH_LENGTH or any(c not in "0123456789abcdef" for c in name):
        raise R2Error(f"not a SHA-256 hex digest (64 lowercase hex characters): {name!r}")
    return name


def key_for(name: str) -> str:
    """`sha256/<first two hex>/<64 hex>`."""
    check_hash(name)
    return f"sha256/{name[:2]}/{name}"


def hash_of(data: bytes) -> str:
    """The SHA-256 of the bytes, lowercase hex."""
    return hashlib.sha256(data).hexdigest()


NETWORK = 599  # the transport's status for a dropped connection or a timeout
RETRY = frozenset({429, 500, 502, 503, 504, NETWORK})
TRIES = 5


def call(transport: Transport, method: str, url: str, body: bytes | None = None,
         sleep: Callable[[float], None] | None = None) -> bytes:
    """One request with the dummy token header; a passing failure (RETRY) is tried again after 1, 2, 4, 8 s, TRIES
    tries in all (every request here is idempotent: a PUT names its bytes by their hash); a status outside 200 to
    299 that is not passing, or a passing one TRIES times, raises R2Error."""
    wait = time.sleep if sleep is None else sleep
    for attempt in range(TRIES):
        status, data = transport(method, url, dict(HEADERS), body)
        if 200 <= status < 300:
            return data
        if status not in RETRY or attempt == TRIES - 1:
            break
        wait(2.0 ** attempt)
    raise R2Error(f"{method} {url} answered {status}: {data[:200]!r}")


def account_id(transport: Transport, environ: dict[str, str] | None = None) -> str:
    """`CLOUDFLARE_ACCOUNT_ID` if set, else the first account `GET /accounts` lists."""
    given = (os.environ if environ is None else environ).get("CLOUDFLARE_ACCOUNT_ID")
    if given:
        return given
    results = json.loads(call(transport, "GET", f"{API}/accounts")).get("result") or []
    if not results:
        raise R2Error("the accounts list is empty")
    return results[0]["id"]


def objects_url(account: str) -> str:
    """The bucket's objects endpoint."""
    return f"{API}/accounts/{account}/r2/buckets/{BUCKET}/objects"


def object_url(account: str, key: str) -> str:
    """One object's endpoint; the key's slashes are percent-encoded."""
    return f"{objects_url(account)}/{quote(key, safe='')}"


def listing(transport: Transport, account: str, prefix: str = "") -> list[dict]:
    """Every object whose key starts with the prefix, following the cursor; each has `key` and `size`."""
    found: list[dict] = []
    cursor = ""
    while True:
        query = {"prefix": prefix, **({"cursor": cursor} if cursor else {})}
        reply = json.loads(call(transport, "GET", f"{objects_url(account)}?{urlencode(query)}"))
        found.extend(reply.get("result") or [])
        cursor = (reply.get("result_info") or {}).get("cursor") or ""
        if not cursor:
            return found


def size_of(transport: Transport, account: str, key: str) -> int | None:
    """The stored size of the key, or None when no object has exactly that key."""
    for item in listing(transport, account, key):
        if item.get("key") == key:
            return int(item["size"])
    return None


def put(transport: Transport, account: str, data: bytes) -> tuple[str, bool]:
    """Stores the bytes under their hash; returns (hash, uploaded). A key present with the same size uploads nothing."""
    name = hash_of(data)
    key = key_for(name)
    if size_of(transport, account, key) == len(data):
        return name, False
    call(transport, "PUT", object_url(account, key), data)
    return name, True


def get(transport: Transport, account: str, name: str, dest: Path) -> int:
    """Downloads the blob to a temp file beside `dest`; moves it to `dest` only if it hashes to its name.

    A wrong hash raises R2Error and leaves nothing behind; returns the byte count."""
    data = call(transport, "GET", object_url(account, key_for(name)))
    if hash_of(data) != name:
        raise R2Error(f"refused: the bytes downloaded for {name} hash to {hash_of(data)}; nothing written")
    handle, temp = tempfile.mkstemp(dir=dest.parent, prefix=".r2-")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.replace(temp, dest)
    finally:
        Path(temp).unlink(missing_ok=True)
    return len(data)


def ls(transport: Transport, account: str, prefix: str = "") -> list[str]:
    """One line per object, `<key><TAB><size>`, for the keys under the prefix."""
    return [f"{item['key']}\t{item['size']}" for item in listing(transport, account, prefix)]


def rm(transport: Transport, account: str, name: str) -> None:
    """Deletes the one key the hash names, and nothing else."""
    call(transport, "DELETE", object_url(account, key_for(name)))
