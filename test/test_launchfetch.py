"""TODO 10.1/10.2: the window fetcher, offline: a fake Helius and a fake bucket behind the transports.

Rows are made by hand with made-up addresses (the builders of test_chain_pump); a real transaction never enters the
repository (CLAUDE.md, "Market data never enters this repository")."""
import json
from pathlib import Path
from urllib.parse import unquote, urlparse

import polars as pl
import pytest
from test_chain_pump import MINT, addr, create_row, migration_row, pool_buy_row, row, story

from neonrain.chain import pump
from neonrain.tokenharness.market import (
    LABELS,
    LAUNCHES,
    QUOTE_USD,
    SWAPS,
    TRANSFERS,
    VENUES,
    TokenMarket,
    check_token_market,
)
from scripts.checks import launchfetch, quoteusd, r2store

ACCOUNT = "acct123"
PAGE = 2  # the fake serves two rows a page whatever the limit says, so every list here pages
SIX = set(launchfetch.FILES)


def small_create(mint: str, time: int) -> dict:
    """A create with nothing after it: the mint authority's row, and the whole of its launch's history."""
    create = {"programId": pump.PUMP, "accounts": [mint, pump.MINT_AUTHORITY, addr(200), addr(201)]}
    return row(300, 1, time, [create], ["Program log: Instruction: CreateV2"])


class Helius:
    """A fake `getTransactionsForAddress`: rows by address, filtered by blockTime, PAGE rows a page, tokens as offsets."""

    def __init__(self, chain: dict[str, list[dict]]) -> None:
        self.chain = chain
        self.calls: list[tuple[str, int, int, str | None]] = []
        self.fail_for: str | None = None  # an address whose calls answer 500
        self.throttle_once = False

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        assert method == "POST" and body is not None
        sent = json.loads(body)
        assert sent["method"] == "getTransactionsForAddress"
        address, options = sent["params"]
        assert options["transactionDetails"] == "full" and options["encoding"] == "jsonParsed"
        assert options["maxSupportedTransactionVersion"] == 1 and options["sortOrder"] == "asc"
        assert options["limit"] == 100 and options["filters"]["status"] == "succeeded"
        gte, lt = options["filters"]["blockTime"]["gte"], options["filters"]["blockTime"]["lt"]
        token = options.get("paginationToken")
        self.calls.append((address, gte, lt, token))
        if self.throttle_once:
            self.throttle_once = False
            return 429, b"slow down"
        if address == self.fail_for:
            return 500, b"boom"
        inside = [r for r in self.chain.get(address, []) if r["blockTime"] is not None and gte <= r["blockTime"] < lt]
        first = int(token) if token else 0
        result: dict = {"data": inside[first:first + PAGE]}
        if first + PAGE < len(inside):
            result["paginationToken"] = str(first + PAGE)
        return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}).encode()


class Bucket:
    """A fake R2 bucket: the listing and PUT endpoints; `puts` counts uploads."""

    def __init__(self, fail: bool = False) -> None:
        self.objects: dict[str, bytes] = {}
        self.puts = 0
        self.fail = fail

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        parsed = urlparse(url)
        if parsed.path.endswith("/objects"):
            items = [{"key": k, "size": len(v)} for k, v in sorted(self.objects.items())]
            return 200, json.dumps({"result": items, "result_info": {}}).encode()
        assert method == "PUT"
        if self.fail:
            return 500, b"nope"
        self.puts += 1
        self.objects[unquote(parsed.path.rsplit("/objects/", 1)[1])] = body or b""
        return 200, b"{}"


class Clock:
    """A clock that moves a second each time it is read."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1.0
        return self.now


def fetcher_for(helius: quoteusd.Transport) -> launchfetch.Fetcher:
    return launchfetch.Fetcher(quoteusd.Client(helius, Clock(), lambda _s: None), lambda _s: None)


def chain_of_three() -> dict[str, list[dict]]:
    """Three creates (seconds 1000, 1010, 1020) on the authority, over two pages; the first has a history of three rows."""
    one = story("buy sell")
    return {
        pump.MINT_AUTHORITY: [one[0], small_create(addr(40), 1010), small_create(addr(41), 1020)],
        MINT: one,
        addr(40): [small_create(addr(40), 1010)],
        addr(41): [small_create(addr(41), 1020)],
    }


def same_second_chain() -> dict[str, list[dict]]:
    """One launch that migrates in its own creation second, and one plain."""
    quick = migration_row()
    quick["blockTime"] = 1000
    return {
        pump.MINT_AUTHORITY: [create_row(), small_create(addr(40), 1010)],
        MINT: [create_row(), quick, pool_buy_row()],
        addr(40): [small_create(addr(40), 1010)],
    }


def test_creates_are_found_across_pages_and_each_history_is_read_to_its_age() -> None:
    helius = Helius(chain_of_three())
    window = launchfetch.fetch_window(fetcher_for(helius), 1000, 1064, Clock())
    assert window.counts["launches_found"] == 3 and window.counts["launches_kept"] == 3
    assert window.counts["left_out"] == {}
    authority = [c for c in helius.calls if c[0] == pump.MINT_AUTHORITY]
    assert authority == [(pump.MINT_AUTHORITY, 1000, 1064, None), (pump.MINT_AUTHORITY, 1000, 1064, "2")]
    mint_calls = [c for c in helius.calls if c[0] == MINT]
    assert mint_calls == [(MINT, 1000, 1000 + 604800, None), (MINT, 1000, 1000 + 604800, "2")]  # three rows, two pages
    launches = window.frames["launches"]
    assert launches["launch_id"].to_list() == [MINT, addr(40), addr(41)]
    assert launches["created"].to_list() == [1000, 1010, 1020]
    assert launches["observed_until"].to_list() == [1000 + 604799, 1010 + 604799, 1020 + 604799]
    assert len(window.frames["swaps"]) == 3  # the creator's buy, Alice's buy and sell
    assert window.counts["requests"] == len(helius.calls) == 2 + 2 + 1 + 1
    assert window.counts["transactions"] == 3 + 3 + 1 + 1
    assert window.counts["seconds"] > 0


def test_a_history_over_several_pages_is_joined_whole() -> None:
    chain = chain_of_three()
    chain[MINT] = story("buy sell share burn two_buys")  # six rows: three pages
    window = launchfetch.fetch_window(fetcher_for(Helius(chain)), 1000, 1064, Clock())
    assert len(window.frames["swaps"]) == 1 + 1 + 1 + 2
    assert window.counts["transactions"] == 3 + 6 + 1 + 1


def test_a_launch_that_migrates_in_its_creation_second_is_left_out_and_counted() -> None:
    window = launchfetch.fetch_window(fetcher_for(Helius(same_second_chain())), 1000, 1064, Clock())
    counts = window.counts
    assert counts["launches_found"] == 2 and counts["launches_kept"] == 1
    assert counts["left_out"] == {"migration_not_after_create": 1}
    assert counts["skipped"]["pool_event_no_venue"] == 1 and counts["skipped"]["migration_not_after_create"] == 1
    assert window.frames["launches"]["launch_id"].to_list() == [addr(40)]
    assert MINT not in window.frames["transfers"]["launch_id"].to_list()


def test_a_throttled_page_is_retried_and_counted_as_a_request() -> None:
    helius = Helius(chain_of_three())
    helius.throttle_once = True
    window = launchfetch.fetch_window(fetcher_for(helius), 1000, 1064, Clock())
    assert window.counts["launches_kept"] == 3 and window.counts["requests"] == 7


def test_a_window_with_no_creates_has_empty_frames_of_the_right_layout() -> None:
    window = launchfetch.fetch_window(fetcher_for(Helius({})), 1000, 1064, Clock())
    assert window.counts["launches_found"] == 0
    assert all(len(frame) == 0 for frame in window.frames.values())
    assert window.frames["swaps"].schema == pl.Schema(SWAPS)


def test_the_frames_have_tkh03_columns_and_dtypes_and_pass_the_harness_once_labelled() -> None:
    chain = chain_of_three()
    chain[MINT] = story("buy migration pool_buy")
    chain[MINT][2]["blockTime"] = 1001  # the create second is 1000: the migration is later
    chain[MINT][3]["blockTime"] = 1002
    window = launchfetch.fetch_window(fetcher_for(Helius(chain)), 1000, 1064, Clock())
    frames = window.frames
    no_end = {k: v for k, v in LAUNCHES.items() if k not in ("end", "end_kind")}
    assert list(frames["launches"].columns) == ["chain", "launch_id", "created", "observed_until"]
    assert frames["launches"].schema == pl.Schema(no_end)
    for name, schema in (("venues", VENUES), ("swaps", SWAPS), ("transfers", TRANSFERS), ("labels", LABELS)):
        assert frames[name].schema == pl.Schema(schema), name
    assert len(frames["venues"].filter(pl.col("kind") == "pool")) == 1
    # R-049 (c)'s insider set starts from the create's fee payer and its transaction's place
    made = frames["creates"].filter(pl.col("launch_id") == MINT).row(0, named=True)
    create = create_row()
    assert made["creator"] == create["transaction"]["message"]["accountKeys"][0]["pubkey"]
    assert (made["height"], made["transaction_index"]) == (create["slot"], create["transactionIndex"])
    assert frames["creates"].schema == pl.Schema(launchfetch.CREATES)
    launches = frames["launches"].with_columns(
        pl.lit(None, dtype=pl.Int64).alias("end"), pl.lit("alive").alias("end_kind")).select(list(LAUNCHES))
    quotes = pl.DataFrame([{"quote_asset": "SOL", "time": 900, "usd": 100.0}], schema=QUOTE_USD)
    check_token_market(TokenMarket(launches, frames["venues"], frames["swaps"], frames["transfers"],
                                   frames["labels"], quotes, launches["observed_until"].max()))


def table() -> pl.DataFrame:
    """Three windows: the first holds the three creates, the second is empty, the third has one create."""
    return pl.DataFrame({"day_index": [0, 1, 2], "start": [1000, 90_000, 180_000], "end": [1064, 90_064, 180_064]})


def three_window_chain() -> dict[str, list[dict]]:
    chain = chain_of_three()
    chain[pump.MINT_AUTHORITY].append(small_create(addr(42), 180_010))
    chain[addr(42)] = [small_create(addr(42), 180_010)]
    return chain


def test_run_writes_the_window_folders_and_the_store_gets_each_file_by_its_hash(tmp_path: Path) -> None:
    helius, bucket = Helius(three_window_chain()), Bucket()
    done = launchfetch.run(fetcher_for(helius), table(), "even", tmp_path, Clock(), (bucket, ACCOUNT))
    assert done == [(0, "fetched"), (2, "fetched")]
    assert {p.name for p in (tmp_path / "day_000").iterdir()} == SIX
    counts = json.loads((tmp_path / "day_000" / "counts.json").read_text())
    assert counts["launches_found"] == 3
    assert set(counts) >= {"requests", "transactions", "seconds", "skipped", "left_out", "launches_kept"}
    lines = [line.split("\t") for line in (tmp_path / "index.tsv").read_text().splitlines()]
    assert len(lines) == 2 * len(launchfetch.FILES) and {line[0] for line in lines} == {"0", "2"}
    for _, _, digest in lines:
        assert r2store.key_for(digest) in bucket.objects
    day0 = {name: digest for day, name, digest in lines if day == "0"}
    assert set(day0) == SIX
    assert day0["counts.json"] == r2store.hash_of((tmp_path / "day_000" / "counts.json").read_bytes())


def test_a_rerun_skips_a_stored_window_and_makes_no_request_for_it(tmp_path: Path) -> None:
    helius, bucket = Helius(three_window_chain()), Bucket()
    launchfetch.run(fetcher_for(helius), table(), "0,1", tmp_path, Clock(), (bucket, ACCOUNT))
    calls, puts = len(helius.calls), bucket.puts
    again = launchfetch.run(fetcher_for(helius), table(), "0,1,2", tmp_path, Clock(), (bucket, ACCOUNT))
    assert again == [(0, "skipped"), (1, "skipped"), (2, "fetched")]
    assert all(call[1] >= 180_000 for call in helius.calls[calls:])
    assert bucket.puts > puts
    assert len((tmp_path / "index.tsv").read_text().splitlines()) == 3 * len(launchfetch.FILES)


def test_a_partly_indexed_window_is_fetched_again(tmp_path: Path) -> None:
    (tmp_path / "index.tsv").write_text("".join(f"0\t{name}\t{'a' * 64}\n" for name in launchfetch.FILES[:5]))
    done = launchfetch.run(fetcher_for(Helius(chain_of_three())), table(), "0", tmp_path, Clock(), (Bucket(), ACCOUNT))
    assert done == [(0, "fetched")]


def test_limit_counts_fetched_windows(tmp_path: Path) -> None:
    done = launchfetch.run(fetcher_for(Helius(three_window_chain())), table(), "all", tmp_path, Clock(), None, 2)
    assert done == [(0, "fetched"), (1, "fetched")]
    assert not (tmp_path / "index.tsv").exists()


def test_a_failed_window_writes_nothing_to_the_index_and_no_files(tmp_path: Path) -> None:
    helius, bucket = Helius(three_window_chain()), Bucket()
    helius.fail_for = MINT
    with pytest.raises(launchfetch.FetchError, match=MINT):
        launchfetch.run(fetcher_for(helius), table(), "0,2", tmp_path, Clock(), (bucket, ACCOUNT))
    assert not (tmp_path / "index.tsv").exists() and bucket.puts == 0
    assert not (tmp_path / "day_000").exists() and not (tmp_path / "day_002").exists()
    assert helius.calls.count((MINT, 1000, 1000 + 604800, None)) == launchfetch.PAGE_TRIES


def test_a_failed_store_appends_no_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr(r2store.time, "sleep", waits.append)  # the store's retries wait 1, 2, 4, 8 s
    with pytest.raises(launchfetch.FetchError, match="store failed"):
        launchfetch.run(fetcher_for(Helius(chain_of_three())), table(), "0", tmp_path, Clock(),
                        (Bucket(fail=True), ACCOUNT))
    assert not (tmp_path / "index.tsv").exists()
    assert waits[:4] == [1.0, 2.0, 4.0, 8.0]


def test_a_window_earlier_in_the_run_stays_when_a_later_one_fails(tmp_path: Path) -> None:
    helius, bucket = Helius(three_window_chain()), Bucket()
    helius.fail_for = addr(42)
    with pytest.raises(launchfetch.FetchError):
        launchfetch.run(fetcher_for(helius), table(), "0,2", tmp_path, Clock(), (bucket, ACCOUNT))
    index = launchfetch.read_index(tmp_path / "index.tsv")
    assert launchfetch.is_stored(index, 0) and not launchfetch.is_stored(index, 2)


def test_pick_names_windows_and_refuses_unknown_ones() -> None:
    assert launchfetch.pick("all", table()) == [0, 1, 2]
    assert launchfetch.pick("even", table()) == [0, 2] and launchfetch.pick("odd", table()) == [1]
    assert launchfetch.pick("2,0", table()) == [2, 0]
    for bad in ("7", "x", "0,,1"):
        with pytest.raises(launchfetch.FetchError):
            launchfetch.pick(bad, table())


def test_a_page_that_is_not_a_result_fails_the_window() -> None:
    def broken(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        return 200, json.dumps({"error": {"code": -32000}}).encode()

    with pytest.raises(launchfetch.FetchError, match="no result"):
        launchfetch.fetch_window(fetcher_for(broken), 1000, 1064, Clock())


def test_a_bad_index_line_is_refused(tmp_path: Path) -> None:
    (tmp_path / "index.tsv").write_text("0\tlaunches.parquet\n")
    with pytest.raises(launchfetch.FetchError, match="line 1"):
        launchfetch.read_index(tmp_path / "index.tsv")
