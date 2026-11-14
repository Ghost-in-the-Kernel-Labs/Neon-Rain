"""R-044's R2 client, offline: a fake bucket behind the transport."""
import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from scripts.checks import r2store

ACCOUNT = "acct123"
BASE = f"{r2store.API}/accounts/{ACCOUNT}/r2/buckets/neon-rain-chain/objects"


class FakeBucket:
    """An in-memory bucket speaking the three endpoints; `calls` records (method, url, headers)."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.calls: list[tuple[str, str, dict[str, str]]] = []

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        self.calls.append((method, url, headers))
        parsed = urlparse(url)
        if parsed.path.endswith("/accounts"):
            return 200, json.dumps({"result": [{"id": ACCOUNT}, {"id": "second"}]}).encode()
        if parsed.path.endswith("/objects"):
            prefix = parse_qs(parsed.query).get("prefix", [""])[0]
            items = [{"key": k, "size": len(v)} for k, v in sorted(self.objects.items()) if k.startswith(prefix)]
            return 200, json.dumps({"result": items, "result_info": {}}).encode()
        key = unquote(parsed.path.rsplit("/objects/", 1)[1])
        if method == "PUT":
            self.objects[key] = body or b""
            return 200, b"{}"
        if method == "DELETE":
            return (200, b"{}") if self.objects.pop(key, None) is not None else (404, b"gone")
        return (200, self.objects[key]) if key in self.objects else (404, b"missing")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_key_names() -> None:
    name = digest(b"x")
    assert r2store.key_for(name) == f"sha256/{name[:2]}/{name}"
    for bad in ("", name[:-1], name.upper(), name + "0", "g" * 64):
        with pytest.raises(r2store.R2Error):
            r2store.key_for(bad)


def test_account_id_from_environment_or_first_listed() -> None:
    bucket = FakeBucket()
    assert r2store.account_id(bucket, {"CLOUDFLARE_ACCOUNT_ID": "mine"}) == "mine"
    assert bucket.calls == []
    assert r2store.account_id(bucket, {}) == ACCOUNT
    assert r2store.account_id(bucket, {"CLOUDFLARE_ACCOUNT_ID": ""}) == ACCOUNT


def test_account_id_empty_list_raises() -> None:
    with pytest.raises(r2store.R2Error):
        r2store.account_id(lambda *_: (200, b'{"result": []}'), {})


def test_put_stores_under_the_key_and_sends_the_dummy_token() -> None:
    bucket = FakeBucket()
    name, uploaded = r2store.put(bucket, ACCOUNT, b"hello")
    assert (name, uploaded) == (digest(b"hello"), True)
    assert bucket.objects == {f"sha256/{name[:2]}/{name}": b"hello"}
    assert all(headers == {"Authorization": "Bearer dummy"} for _, _, headers in bucket.calls)
    puts = [url for method, url, _ in bucket.calls if method == "PUT"]
    assert puts == [f"{BASE}/sha256%2F{name[:2]}%2F{name}"]


def test_put_skips_when_present_with_the_same_size() -> None:
    bucket = FakeBucket()
    r2store.put(bucket, ACCOUNT, b"hello")
    bucket.calls.clear()
    assert r2store.put(bucket, ACCOUNT, b"hello") == (digest(b"hello"), False)
    assert [method for method, _, _ in bucket.calls] == ["GET"]


def test_put_uploads_again_when_the_stored_size_differs() -> None:
    bucket = FakeBucket()
    name = digest(b"hello")
    bucket.objects[r2store.key_for(name)] = b"hel"
    assert r2store.put(bucket, ACCOUNT, b"hello") == (name, True)
    assert bucket.objects[r2store.key_for(name)] == b"hello"


def test_size_of_ignores_keys_that_only_share_the_prefix() -> None:
    bucket = FakeBucket()
    bucket.objects["a/b"] = b"12"
    bucket.objects["a/bc"] = b"1234"
    assert r2store.size_of(bucket, ACCOUNT, "a/b") == 2
    assert r2store.size_of(bucket, ACCOUNT, "a/c") is None


def test_get_round_trip(tmp_path: Path) -> None:
    bucket = FakeBucket()
    name, _ = r2store.put(bucket, ACCOUNT, b"payload")
    dest = tmp_path / "out.bin"
    assert r2store.get(bucket, ACCOUNT, name, dest) == 7
    assert dest.read_bytes() == b"payload"
    assert [p.name for p in tmp_path.iterdir()] == ["out.bin"]


def test_get_refuses_a_wrong_hash_and_writes_nothing(tmp_path: Path) -> None:
    bucket = FakeBucket()
    name = digest(b"payload")
    bucket.objects[r2store.key_for(name)] = b"tampered"
    dest = tmp_path / "out.bin"
    with pytest.raises(r2store.R2Error, match="refused"):
        r2store.get(bucket, ACCOUNT, name, dest)
    assert list(tmp_path.iterdir()) == []


def test_get_keeps_an_existing_dest_when_refused(tmp_path: Path) -> None:
    bucket = FakeBucket()
    name = digest(b"payload")
    bucket.objects[r2store.key_for(name)] = b"tampered"
    dest = tmp_path / "out.bin"
    dest.write_bytes(b"old")
    with pytest.raises(r2store.R2Error):
        r2store.get(bucket, ACCOUNT, name, dest)
    assert dest.read_bytes() == b"old"


def test_get_missing_raises(tmp_path: Path) -> None:
    with pytest.raises(r2store.R2Error, match="404"):
        r2store.get(FakeBucket(), ACCOUNT, digest(b"nope"), tmp_path / "x")


def test_ls_lists_keys_and_sizes_under_a_prefix() -> None:
    bucket = FakeBucket()
    name, _ = r2store.put(bucket, ACCOUNT, b"abc")
    r2store.put(bucket, ACCOUNT, b"defg")
    lines = r2store.ls(bucket, ACCOUNT, f"sha256/{name[:2]}/")
    assert lines == [f"sha256/{name[:2]}/{name}\t3"]
    assert len(r2store.ls(bucket, ACCOUNT)) == 2


def test_listing_follows_the_cursor() -> None:
    pages = {"": {"result": [{"key": "a", "size": 1}], "result_info": {"cursor": "c1"}},
             "c1": {"result": [{"key": "b", "size": 2}], "result_info": {"cursor": ""}}}

    def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        cursor = parse_qs(urlparse(url).query).get("cursor", [""])[0]
        return 200, json.dumps(pages[cursor]).encode()

    assert [item["key"] for item in r2store.listing(transport, ACCOUNT)] == ["a", "b"]


def test_rm_deletes_only_the_given_key() -> None:
    bucket = FakeBucket()
    keep, _ = r2store.put(bucket, ACCOUNT, b"keep")
    drop, _ = r2store.put(bucket, ACCOUNT, b"drop")
    r2store.rm(bucket, ACCOUNT, drop)
    assert list(bucket.objects) == [r2store.key_for(keep)]
    with pytest.raises(r2store.R2Error):
        r2store.rm(bucket, ACCOUNT, drop)
    with pytest.raises(r2store.R2Error):
        r2store.rm(bucket, ACCOUNT, "sha256/")


def test_call_raises_on_a_failing_status() -> None:
    with pytest.raises(r2store.R2Error, match="403"):
        r2store.call(lambda *_: (403, b"no"), "GET", "https://x")


def test_a_passing_failure_is_tried_again_and_a_lasting_one_is_refused() -> None:
    answers = [(502, b"upstream"), (r2store.NETWORK, b"reset"), (200, b"ok")]
    waits: list[float] = []
    def answer(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        return answers.pop(0)
    assert r2store.call(answer, "GET", "u", sleep=waits.append) == b"ok"
    assert waits == [1.0, 2.0]
    tries: list[int] = []

    def stuck(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        tries.append(1)
        return 503, b"busy"
    with pytest.raises(r2store.R2Error, match="503"):
        r2store.call(stuck, "GET", "u", sleep=waits.append)
    assert len(tries) == r2store.TRIES


def test_a_refusal_is_not_tried_again() -> None:
    tries: list[int] = []

    def refused(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        tries.append(1)
        return 403, b"no"
    with pytest.raises(r2store.R2Error, match="403"):
        r2store.call(refused, "GET", "u", sleep=lambda _: None)
    assert tries == [1]
