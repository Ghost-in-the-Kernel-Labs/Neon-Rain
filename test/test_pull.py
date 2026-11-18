"""The viewer's data pull (R-062 (6)), offline: Ghost's own token in r2.py, the list, and the pull into a data folder,
against test_r2store's fake bucket. What only Windows proves (the real urllib there, Ghost's token) is not run here."""
import io
from collections.abc import Callable
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from scripts import pull_data
from scripts.chain import r2
from scripts.checks import portable, pull, r2store
from test_r2store import ACCOUNT, FakeBucket, digest

TOKEN = "cfut_SECRET-token-0123456789abcdef"
ENV = {r2.TOKEN_VARIABLE: TOKEN, "CLOUDFLARE_ACCOUNT_ID": ACCOUNT}


class EchoBucket(FakeBucket):
    """A bucket that answers a missing object with the headers it was sent: the worst echo a server could make."""

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        status, data = super().__call__(method, url, headers, body)
        return (status, data) if status < 300 else (403, f"denied for {headers}".encode())


def stored(bucket: FakeBucket, data: bytes) -> pull.Row:
    """Puts the bytes in the bucket; their row under a made-up path is the caller's to name."""
    bucket.objects[r2store.key_for(digest(data))] = data
    return pull.Row("x", digest(data), len(data))


def test_local_token_is_read_stripped_and_absent_when_unset() -> None:
    assert r2.local_token({}) is None
    assert r2.local_token({r2.TOKEN_VARIABLE: "  "}) is None
    assert r2.local_token({r2.TOKEN_VARIABLE: f" {TOKEN}\r\n"}) == TOKEN


@pytest.mark.parametrize("bad", [f"{TOKEN} x", f"{TOKEN}\nX-Evil: 1", f"{TOKEN}é"])
def test_a_token_a_header_cannot_carry_is_refused_without_showing_it(bad: str) -> None:
    with pytest.raises(r2store.R2Error) as caught:
        r2.local_token({r2.TOKEN_VARIABLE: bad})
    assert TOKEN not in str(caught.value) and "SECRET" not in str(caught.value)


def test_the_token_is_sent_as_the_bearer_and_the_dummy_without_it() -> None:
    bucket = FakeBucket()
    r2store.ls(r2.make_transport(TOKEN, bucket), ACCOUNT)
    r2store.ls(r2.make_transport(None, bucket), ACCOUNT)
    assert [c[2]["Authorization"] for c in bucket.calls] == [f"Bearer {TOKEN}", "Bearer dummy"]
    assert r2store.HEADERS == {"Authorization": "Bearer dummy"}


def test_an_echoed_token_never_reaches_an_error() -> None:
    with pytest.raises(r2store.R2Error) as caught:
        r2store.get(r2.make_transport(TOKEN, EchoBucket()), ACCOUNT, "a" * 64, Path("unused"))
    assert TOKEN not in str(caught.value) and "[token]" in str(caught.value)


def test_the_urllib_transport_scrubs_an_echo_in_an_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def urlopen(request: urllib.request.Request, timeout: float) -> None:
        echo = f"bad auth {request.get_header('Authorization')}".encode()
        raise urllib.error.HTTPError(request.full_url, 401, "no", {}, io.BytesIO(echo))

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    status, data = r2.make_transport(TOKEN)("GET", "https://example.invalid/x", dict(r2store.HEADERS), None)
    assert status == 401 and data == b"bad auth Bearer [token]"


def test_r2_main_never_prints_the_token(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(r2, "transport", EchoBucket())
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    assert r2.main(["get", "b" * 64, "unused"]) == 1
    assert r2.main(["ls"]) == 0
    out, err = capsys.readouterr()
    assert TOKEN not in out + err and "[token]" in err


def test_parse_reads_rows_and_skips_comments() -> None:
    name = digest(b"x")
    text = f"# header\n\nuniverse/day_1/swaps.parquet\t{name}\t1\nnames/avalanche.jsonl\t{name}\t1\n"
    assert pull.parse(text) == [pull.Row("universe/day_1/swaps.parquet", name, 1),
                                pull.Row("names/avalanche.jsonl", name, 1)]
    assert pull.parse(pull.render(pull.parse(text), "a\nb")) == sorted(pull.parse(text))


@pytest.mark.parametrize("path", ["", "/etc/x", "../x", "a/../x", "a//x", "./x", "a\\x", "C:/x", "C:x", "a/"])
def test_a_path_that_could_leave_the_folder_is_refused(path: str) -> None:
    with pytest.raises(pull.ListError, match="line 1"):
        pull.parse(f"{path}\t{digest(b'x')}\t1\n")


@pytest.mark.parametrize("line", ["a\tb", f"a\t{digest(b'x')}\t-1", f"a\t{digest(b'x').upper()}\t1",
                                  f"a\t{digest(b'x')}\t1\textra"])
def test_a_malformed_line_is_refused(line: str) -> None:
    with pytest.raises(pull.ListError, match="line 1"):
        pull.parse(line)


def test_a_path_listed_twice_is_refused() -> None:
    with pytest.raises(pull.ListError, match="twice"):
        pull.parse(f"a\t{digest(b'x')}\t1\na\t{digest(b'y')}\t1\n")


def fetcher(bucket: FakeBucket) -> Callable[[str, Path], int]:
    return lambda name, dest: r2store.get(bucket, ACCOUNT, name, dest)


def test_pull_fetches_into_place_then_skips_on_a_second_run(tmp_path: Path) -> None:
    bucket = FakeBucket()
    rows = [stored(bucket, b"one")._replace(path="a/b/one.parquet"), stored(bucket, b"two")._replace(path="two.jsonl")]
    said: list[str] = []
    first = pull.pull(rows, tmp_path, fetcher(bucket), said.append)
    assert (tmp_path / "a" / "b" / "one.parquet").read_bytes() == b"one"
    assert (tmp_path / "two.jsonl").read_bytes() == b"two"
    assert (first["fetched"], first["skipped"], first["failed"], first["fetched_bytes"]) == (2, 0, 0, 6)
    gets = len(bucket.calls)
    second = pull.pull(rows, tmp_path, fetcher(bucket), said.append)
    assert (second["fetched"], second["skipped"]) == (0, 2) and len(bucket.calls) == gets
    assert "2 files listed" in pull.summary(second, tmp_path) and "2 already in place" in pull.summary(second, tmp_path)


def test_an_interrupted_pull_resumes_where_it_stopped(tmp_path: Path) -> None:
    bucket = FakeBucket()
    rows = [stored(bucket, bytes([n]) * 3)._replace(path=f"f{n}") for n in range(4)]
    done: list[str] = []

    def stops_at_third(name: str, dest: Path) -> int:
        if len(done) == 2:
            raise KeyboardInterrupt
        done.append(name)
        return r2store.get(bucket, ACCOUNT, name, dest)

    with pytest.raises(KeyboardInterrupt):
        pull.pull(rows, tmp_path, stops_at_third, lambda _: None)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["f0", "f1"]
    again = pull.pull(rows, tmp_path, fetcher(bucket), lambda _: None)
    assert (again["skipped"], again["fetched"]) == (2, 2)


def test_a_stale_file_is_replaced_and_a_refused_one_is_kept_and_counted(tmp_path: Path) -> None:
    bucket = FakeBucket()
    good = stored(bucket, b"fresh")._replace(path="good")
    bad = pull.Row("bad", digest(b"wanted"), 6)
    bucket.objects[r2store.key_for(bad.sha256)] = b"forged"
    (tmp_path / "good").write_bytes(b"stale")
    (tmp_path / "bad").write_bytes(b"old")
    said: list[str] = []
    counts = pull.pull([good, bad], tmp_path, fetcher(bucket), said.append)
    assert (tmp_path / "good").read_bytes() == b"fresh" and (tmp_path / "bad").read_bytes() == b"old"
    assert (counts["fetched"], counts["failed"]) == (1, 1) and any("FAILED bad" in s for s in said)
    assert "run the same command again" in pull.summary(counts, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["bad", "good"]


def write_list(folder: Path, rows: list[pull.Row]) -> Path:
    path = folder / "viewer.tsv"
    path.write_text(pull.render(rows, "test list"))
    return path


def test_pull_data_end_to_end_with_the_token(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    bucket = FakeBucket()
    rows = [stored(bucket, b"launches")._replace(path="avax/census/batch_1/launches.parquet")]
    data = tmp_path / "nr-data"
    code = pull_data.main(["--data", str(data), "--list", str(write_list(tmp_path, rows))], bucket, ENV)
    out, err = capsys.readouterr()
    assert code == 0 and (data / "avax" / "census" / "batch_1" / "launches.parquet").read_bytes() == b"launches"
    assert all(c[2]["Authorization"] == f"Bearer {TOKEN}" for c in bucket.calls)
    assert "1 fetched" in out and TOKEN not in out + err


def test_pull_data_refusals(tmp_path: Path, root: Path, capsys: pytest.CaptureFixture) -> None:
    listed = write_list(tmp_path, [])
    assert pull_data.main(["--data", str(root / "scratch-data"), "--list", str(listed)], FakeBucket(), {}) == 2
    assert not (root / "scratch-data").exists()
    assert pull_data.main(["--data", str(tmp_path / "d"), "--list", str(listed)], FakeBucket(),
                          {r2.TOKEN_VARIABLE: TOKEN}) == 2
    assert pull_data.main(["--data", str(tmp_path / "d"), "--list", str(listed)], EchoBucket(),
                          {r2.TOKEN_VARIABLE: f"{TOKEN}\n x"}) == 1
    assert pull_data.main(["--data", str(tmp_path / "d"), "--list", str(tmp_path / "missing.tsv")], FakeBucket(),
                          {}) == 1
    out, err = capsys.readouterr()
    assert "inside the repository" in err and "CLOUDFLARE_ACCOUNT_ID" in err and TOKEN not in out + err


def test_pull_data_answers_1_when_a_file_fails(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    rows = [pull.Row("lost", digest(b"lost"), 4)]
    code = pull_data.main(["--data", str(tmp_path / "d"), "--list", str(write_list(tmp_path, rows))],
                          EchoBucket(), ENV)
    out, err = capsys.readouterr()
    assert code == 1 and "1 failed" in out and TOKEN not in out + err and "[token]" in out


def test_the_pull_runs_on_the_viewer_lock_and_on_windows(root: Path) -> None:
    assert portable.problems(root, portable.PULL) == []
    assert Path("scripts/checks/pull.py") in portable.closure(root, portable.PULL)


class Untouchable(dict):
    """An environment that fails the test when anything is read from it."""

    def __getitem__(self, key: str) -> str:
        raise AssertionError(f"the environment was read: {key}")

    def get(self, key: str, default: object = None) -> str:
        raise AssertionError(f"the environment was read: {key}")


def refuse_send(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
    raise AssertionError(f"a request was sent: {method} {url}")


def clone_with(folder: Path, files: dict[str, bytes]) -> Path:
    """A stand-in for a clone of Neon-Rain-Data: each file under its `chain/` folder."""
    for path, data in files.items():
        target = folder / pull.SOURCE_FOLDER / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (folder / pull.SOURCE_FOLDER).mkdir(parents=True, exist_ok=True)
    return folder


FILES = {"avax/census/batch_1/swaps.parquet": b"swaps", "names/avalanche.jsonl": b'{"a": 1}\n',
         "quote/solusd.parquet.ckpt": b"quote" * 100}


def rows_of(files: dict[str, bytes]) -> list[pull.Row]:
    return [pull.Row(path, digest(data), len(data)) for path, data in files.items()]


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    """No network and no token: urllib, the R2 transport and the token reader all fail the test if used."""
    def no_urlopen(request: urllib.request.Request, timeout: float) -> None:
        raise AssertionError("urllib was called")

    def no_token(environ: dict[str, str]) -> None:
        raise AssertionError("a token was read")

    def no_transport(token: str | None, send: r2store.Transport | None = None) -> None:
        raise AssertionError("a transport was made")

    monkeypatch.setattr(urllib.request, "urlopen", no_urlopen)
    monkeypatch.setattr(r2, "local_token", no_token)
    monkeypatch.setattr(r2, "make_transport", no_transport)


def source_args(clone: Path, data: Path, listed: Path) -> list[str]:
    return ["--source", str(clone), "--data", str(data), "--list", str(listed)]


def test_the_pull_from_a_clone_copies_and_checks_every_file_offline(
        tmp_path: Path, offline: None, capsys: pytest.CaptureFixture) -> None:
    clone = clone_with(tmp_path / "neon-rain-data", FILES)
    listed, data = write_list(tmp_path, rows_of(FILES)), tmp_path / "nr-data"
    assert pull_data.main(source_args(clone, data, listed), refuse_send, Untouchable()) == 0
    assert {p.relative_to(data).as_posix(): p.read_bytes() for p in data.rglob("*") if p.is_file()} == FILES
    assert pull_data.main(source_args(clone, data, listed), refuse_send, Untouchable()) == 0
    out, _ = capsys.readouterr()
    assert "3 fetched" in out and "3 already in place" in out


def test_a_clone_file_of_other_bytes_is_refused_and_nothing_written(
        tmp_path: Path, offline: None, capsys: pytest.CaptureFixture) -> None:
    clone = clone_with(tmp_path / "clone", {**FILES, "names/avalanche.jsonl": b"forged\n"})
    listed, data = write_list(tmp_path, rows_of(FILES)), tmp_path / "d"
    assert pull_data.main(source_args(clone, data, listed), refuse_send, Untouchable()) == 1
    out, _ = capsys.readouterr()
    assert "1 failed" in out and "FAILED names/avalanche.jsonl" in out and "hashes to" in out
    assert sorted(p.name for p in (data / "names").iterdir()) == []
    assert (data / "quote" / "solusd.parquet.ckpt").read_bytes() == FILES["quote/solusd.parquet.ckpt"]


def test_a_file_the_clone_lacks_fails_and_the_rerun_resumes(
        tmp_path: Path, offline: None, capsys: pytest.CaptureFixture) -> None:
    lacking = dict(FILES)
    del lacking["quote/solusd.parquet.ckpt"]
    clone = clone_with(tmp_path / "clone", lacking)
    listed, data = write_list(tmp_path, rows_of(FILES)), tmp_path / "d"
    assert pull_data.main(source_args(clone, data, listed), refuse_send, Untouchable()) == 1
    out, _ = capsys.readouterr()
    assert "FAILED quote/solusd.parquet.ckpt: not in the source" in out and "2 fetched" in out
    assert not (data / "quote" / "solusd.parquet.ckpt").exists() and not list((data / "quote").iterdir())
    clone_with(clone, FILES)
    assert pull_data.main(source_args(clone, data, listed), refuse_send, Untouchable()) == 0
    out, _ = capsys.readouterr()
    assert "1 fetched" in out and "2 already in place" in out


def test_a_stale_file_in_place_is_replaced_from_the_clone(tmp_path: Path) -> None:
    clone = clone_with(tmp_path / "clone", FILES)
    (tmp_path / "d" / "names").mkdir(parents=True)
    (tmp_path / "d" / "names" / "avalanche.jsonl").write_bytes(b"old")
    counts = pull.pull(rows_of(FILES), tmp_path / "d", pull.copier(clone / "chain", tmp_path / "d"), lambda _: None)
    assert (counts["fetched"], counts["failed"]) == (3, 0)
    assert (tmp_path / "d" / "names" / "avalanche.jsonl").read_bytes() == FILES["names/avalanche.jsonl"]


def test_the_copier_returns_the_bytes_and_refuses_a_link_out_of_the_source(tmp_path: Path) -> None:
    source, data = clone_with(tmp_path / "clone", {"a": b"abc"}) / "chain", tmp_path / "d"
    data.mkdir()
    assert pull.copier(source, data)(digest(b"abc"), data / "a") == 3
    (tmp_path / "outside").write_bytes(b"abc")
    (source / "b").symlink_to(tmp_path / "outside")
    with pytest.raises(pull.SourceError, match="not in the source"):
        pull.copier(source, data)(digest(b"abc"), data / "b")
    assert sorted(p.name for p in data.iterdir()) == ["a"]


def test_the_pull_from_a_clone_refusals(tmp_path: Path, root: Path, offline: None,
                                        capsys: pytest.CaptureFixture) -> None:
    clone = clone_with(tmp_path / "clone", FILES)
    listed = write_list(tmp_path, rows_of(FILES))
    assert pull_data.main(source_args(clone, clone / "data", listed), refuse_send, Untouchable()) == 2
    assert pull_data.main(source_args(clone, clone, listed), refuse_send, Untouchable()) == 2
    assert pull_data.main(source_args(clone, root / "scratch-data", listed), refuse_send, Untouchable()) == 2
    (tmp_path / "bare").mkdir()
    assert pull_data.main(source_args(tmp_path / "bare", tmp_path / "d", listed), refuse_send, Untouchable()) == 2
    assert pull_data.main(source_args(clone, tmp_path / "d", tmp_path / "missing.tsv"), refuse_send,
                          Untouchable()) == 1
    _, err = capsys.readouterr()
    assert "inside the clone" in err and "inside the repository" in err and "no chain/ folder" in err
    assert not (clone / "data").exists() and not (root / "scratch-data").exists() and not (tmp_path / "d").exists()
