"""R-059's fifth amendment, offline: the newest launches (`frontlive_list`), a young live launch refreshed
(`frontlive_refresh`), the window's mark, and the page offering Avalanche alone unless started with --solana. The fake
chain is `avax_fake`'s with hand-made rows (made-up addresses and names, no chain data)."""
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import polars as pl
import pytest
from avax_fake import Chain, Clock
from test_avax_census import header, native, serve
from test_chain_arena import ALICE, TOKEN, UNIT, Story
from test_frontlive import wired

from scripts import frontend as cli
from scripts.checks import avaxclient, frontend, frontlive, frontlive_list, frontlive_refresh
from neonrain.chain import arena, evm

LAUNCH_A, LAUNCH_B = "0x" + "a1" * 20, "0x" + "b2" * 20


def created(tx: str, block: int, token: str | None, name: str = "Made Up", status: str = "1",
            method: str = "0x30f51a46") -> dict:
    """A launchpad transaction row of the Data API: a create minting `token` (no leg when None)."""
    row = native(tx, block, header(block), method)
    row["nativeTransaction"]["txStatus"] = status
    legs = [] if token is None else [{"from": {"address": evm.ZERO}, "to": {"address": arena.LAUNCHPAD},
                                      "value": "1", "logIndex": 1,
                                      "erc20Token": {"address": token.upper().replace("0X", "0x"), "name": name,
                                                     "symbol": "MU", "decimals": 18}}]
    return {**row, "erc20Transfers": legs}


def listing_chain(rows: list[dict]) -> Chain:
    chain = Chain(header, 1_000)
    chain.data[frontlive_list.PATH] = rows
    return chain


def lister(chain: Chain, tmp: Path, clock: Clock) -> frontlive_list.Make:
    def make(cap: int) -> tuple:
        shared = {"data": avaxclient.Limiter(tmp / "locks", "data", clock, clock.sleep, avaxclient.DAILY_CAP)}
        return frontlive.make_client(frontlive_list.Capped(chain, cap), shared, tmp / "live", clock, clock.sleep)
    return make


def ledger(tmp: Path) -> list[dict]:
    return [json.loads(x) for x in (tmp / "live/ledger.jsonl").read_text().splitlines()]


def test_the_listing_reads_the_newest_creates_with_their_names_as_text(tmp_path: Path) -> None:
    rows = [created("0xc2", 200, LAUNCH_B, "Bee\u0007<b>x</b>"), created("0xc1", 100, LAUNCH_A),
            created("0xc3", 300, LAUNCH_A, status="0"), native("0xb1", 250, header(250), "0xdeadbeef"),
            created("0xc4", 150, None)]
    clock = Clock(header(300) + 60)
    found = frontlive_list.newest(lister(listing_chain(rows), tmp_path, clock), tmp_path / "live", clock)
    assert [(r["tx"], r["address"]) for r in found["launches"]] == [("0xc2", LAUNCH_B), ("0xc4", None),
                                                                    ("0xc1", LAUNCH_A)]
    newest = found["launches"][0]
    assert (newest["name"], newest["symbol"], newest["age"]) == ("Bee<b>x</b>", "MU", 60 + 6 * 100)
    assert found["requests"] == 1 and not found["partial"]
    assert ledger(tmp_path) == [{"time": int(clock()), "network": "avalanche", "kind": "listing", "requests": 1}]
    assert not (tmp_path / "live/avalanche").exists()  # a listed launch is not a launch on disk


def test_a_listing_is_at_most_five_requests_even_with_retries(tmp_path: Path) -> None:
    chain = listing_chain([native(f"0xb{k}", 100 + k, header(100 + k), "0xdeadbeef") for k in range(30)])
    chain.page = 1  # a row a page, none a create: the listing pages on
    clock = Clock()
    found = frontlive_list.newest(lister(chain, tmp_path, clock), tmp_path / "live", clock)
    assert found["requests"] == len(chain.served) == frontlive_list.PER_LISTING and not found["partial"]
    clock.now += 61
    chain.fail = [429] * 3  # each retry is a request: the cap holds
    found = frontlive_list.newest(lister(chain, tmp_path / "b", clock), tmp_path / "b/live", clock)
    assert found["requests"] == frontlive_list.PER_LISTING and found["partial"]


def test_one_listing_a_minute(tmp_path: Path) -> None:
    clock = Clock()
    make = lister(listing_chain([created("0xc1", 100, LAUNCH_A)]), tmp_path, clock)
    frontlive_list.newest(make, tmp_path / "live", clock)
    clock.now += 59
    with pytest.raises(frontlive.LiveError, match="one listing a minute: wait 1 s"):
        frontlive_list.newest(make, tmp_path / "live", clock)
    clock.now += 1
    assert frontlive_list.newest(make, tmp_path / "live", clock)["requests"] == 1
    assert [x["requests"] for x in ledger(tmp_path)] == [1, 1]  # a refused listing sends nothing and is no line


def test_the_listing_requests_of_a_day_are_capped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(frontlive_list, "DAY", 7)
    chain = listing_chain([native(f"0xb{k}", 100 + k, header(100 + k), "0xdeadbeef") for k in range(30)])
    chain.page = 1
    clock = Clock(86400 * 20_000 + 10)
    make = lister(chain, tmp_path, clock)
    assert frontlive_list.newest(make, tmp_path / "live", clock)["requests"] == 5
    clock.now += 60
    found = frontlive_list.newest(make, tmp_path / "live", clock)
    assert (found["requests"], found["left_today"]) == (2, 0)
    clock.now += 60
    with pytest.raises(frontlive.LiveError, match="7 listing requests today"):
        frontlive_list.newest(make, tmp_path / "live", clock)
    clock.now += 86400  # a new UTC day
    assert frontlive_list.newest(make, tmp_path / "live", clock)["requests"] == 5


def young() -> Chain:
    """A create and ten buys a block apart (each at its block's own second), the head at block 105."""
    story = Story().create()
    for k in range(10):
        story.trade(f"0xa{k}", 101 + k, header(101 + k), ALICE, 100, UNIT)
    chain = serve(story)
    chain.head = 105
    return chain


def receipts_read(chain: Chain) -> list[str]:
    """The receipts the chain serves from now on, recorded."""
    seen: list[str] = []
    real = chain.rpc

    def counting(method: str, params: list) -> object:
        if method == "eth_getTransactionReceipt":
            seen.append(params[0])
        return real(method, params)
    chain.rpc = counting
    return seen


def fetched_young(tmp: Path) -> tuple[Chain, Path]:
    chain = young()
    client, blocks, guard = wired(chain, tmp)
    found = frontlive.fetch(client, blocks, guard, tmp / "live", TOKEN, lambda: 0)
    assert found["observed_until"] == header(105) and found["window"].endswith(", window not complete")
    return chain, tmp / "live/avalanche" / TOKEN


def refresh(chain: Chain, tmp: Path, at: float) -> tuple[dict, dict]:
    client, blocks, guard = wired(chain, tmp)
    counted = frontlive_refresh.count(client, blocks, guard, tmp / "live", TOKEN, lambda: at)
    return counted, frontlive_refresh.fetch(client, guard, tmp / "live", TOKEN, lambda: at)


def test_a_refresh_reads_only_the_new_receipts_and_marks_the_window(tmp_path: Path) -> None:
    chain, folder = fetched_young(tmp_path)
    assert frontend.view(tmp_path, "avalanche", TOKEN)["window"] == frontlive.window_note(header(100), header(105))
    chain.head = 108
    seen = receipts_read(chain)
    counted, found = refresh(chain, tmp_path, 1000)
    assert (counted["new_transactions"], counted["from_block"], counted["to_block"]) == (3, 106, 108)
    assert sorted(seen) == ["0xa5", "0xa6", "0xa7"]  # the kept five receipts are not read again
    assert pl.read_parquet(folder / "swaps.parquet")["height"].to_list() == list(range(101, 109))
    assert found["observed_until"] == header(108) and "window not complete" in found["window"]
    assert found["refreshes"] == 1 and json.loads((folder / frontlive.RECORD).read_text()) == found
    line = ledger(tmp_path)[-1]
    assert line == {"time": 1000, "network": "avalanche", "kind": "refresh", "launch": TOKEN,
                    "requests": counted["requests"], "from_block": 106, "to_block": 108, "truncated": False}
    assert not (folder / "work" / frontlive_refresh.PLAN).exists() and not (folder / "work/next").exists()
    chain.head = 200_000  # past the window: the refresh reaches create + 7 days, whole
    counted, found = refresh(chain, tmp_path, 1100)
    assert found["window"] is None and found["observed_until"] == header(100) + 604_800 - 1
    assert pl.read_parquet(folder / "swaps.parquet").height == 10 and sorted(seen)[3:] == ["0xa8", "0xa9"]
    with pytest.raises(frontlive.LiveError, match="whole: nothing new in the window"):
        refresh(chain, tmp_path, 1200)


def test_a_whole_record_is_refused_with_no_request(tmp_path: Path) -> None:
    chain = young()
    chain.head = 200_000
    client, blocks, guard = wired(chain, tmp_path)
    assert frontlive.fetch(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 0)["window"] is None
    client, blocks, guard = wired(chain, tmp_path)
    with pytest.raises(frontlive.LiveError, match="whole: nothing new in the window"):
        frontlive_refresh.count(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 0)
    assert guard.sent == 0
    with pytest.raises(frontlive.LiveError, match="not fetched live yet"):
        frontlive_refresh.count(client, blocks, guard, tmp_path / "live", "0x" + "99" * 20, lambda: 0)


def test_a_stopped_refresh_leaves_the_old_record_whole_and_resumes(tmp_path: Path) -> None:
    chain, folder = fetched_young(tmp_path)
    old = (folder / frontlive.RECORD).read_text()
    old_view = frontend.view(tmp_path, "avalanche", TOKEN)
    chain.head = 108
    client, blocks, guard = wired(chain, tmp_path)
    frontlive_refresh.count(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 1000)
    seen = receipts_read(chain)
    real = chain.rpc

    def stopping(method: str, params: list) -> object:
        if method == "eth_getTransactionReceipt" and not seen:
            chain.fail.append(413)  # the request after the first new receipt
        return real(method, params)
    chain.rpc = stopping
    with pytest.raises(frontlive.Stopped, match="413"):
        frontlive_refresh.fetch(client, guard, tmp_path / "live", TOKEN, lambda: 1000)
    assert (folder / frontlive.RECORD).read_text() == old
    assert frontend.view(tmp_path, "avalanche", TOKEN) == old_view  # the old frames read as before
    chain.rpc = real
    client, blocks, guard = wired(chain, tmp_path)
    found = frontlive_refresh.fetch(client, guard, tmp_path / "live", TOKEN, lambda: 1010)
    assert guard.sent == 2 and found["transactions"] == 9  # the two receipts not yet read, none twice


def test_one_refresh_of_a_launch_a_minute(tmp_path: Path) -> None:
    chain, _ = fetched_young(tmp_path)
    chain.head = 106
    client, blocks, guard = wired(chain, tmp_path)
    first = frontlive_refresh.count(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 1000)
    spent = guard.sent
    again = frontlive_refresh.count(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 1030)
    assert guard.sent == spent and again == {**first, "kept": True}  # the kept count answers, no request
    frontlive_refresh.fetch(client, guard, tmp_path / "live", TOKEN, lambda: 1030)
    with pytest.raises(frontlive.LiveError, match="one refresh of a launch a minute: wait 30 s"):
        frontlive_refresh.count(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 1030)
    with pytest.raises(frontlive.LiveError, match="count the refresh first"):
        frontlive_refresh.fetch(client, guard, tmp_path / "live", TOKEN, lambda: 1030)
    chain.head = 107
    assert frontlive_refresh.count(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 1060)["to_block"] == 107


def test_the_page_offers_avalanche_alone_in_avax_without_the_flag(tmp_path: Path) -> None:
    status, body = cli.answer(tmp_path, "/api/networks", {})
    assert status == 200 and [(n["key"], n["quote"], n["usd"]) for n in body] == [("avalanche", "AVAX", False)]
    for path in ("/api/launches", "/api/view", "/api/heatmap", "/api/names"):
        assert cli.answer(tmp_path, path, {"network": ["solana"], "token": ["x"]}) == (404, {"error": cli.SOLANA_HIDDEN})
    flagged = cli.answer(tmp_path, "/api/networks", {}, solana=True)[1]
    assert [n["key"] for n in flagged] == ["solana", "avalanche"] and all(n["usd"] for n in flagged)
    page = cli.PAGE.read_text()
    assert "/api/newest" in page and "/api/refresh-count" in page and "Newest launches" in page
    assert not any(sink in page for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"))


def demo_live(tmp: Path) -> cli.Live:
    clock = Clock()
    rows = [created("0xc1", 100, LAUNCH_A)]
    return cli.Live(tmp / "live", {"avalanche": cli.avalanche(lambda: wired(young(), tmp)[::2])}, clock,
                    lister(listing_chain(rows), tmp, clock))


def test_the_new_posts_are_origin_checked_and_never_a_get(tmp_path: Path) -> None:
    live = demo_live(tmp_path)
    for path in ("/api/newest", "/api/refresh-count", "/api/refresh"):
        assert cli.answer(tmp_path, path, {"network": ["avalanche"], "token": [TOKEN]}, live)[0] == 404
    assert not (tmp_path / "live").exists()
    server = cli.ThreadingHTTPServer((cli.HOST, 0), cli.handler(tmp_path, live))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    own = f"http://{cli.HOST}:{server.server_address[1]}"

    def send(path: str, origin: str | None, token: str = TOKEN) -> tuple[int, dict]:
        body = json.dumps({"network": "avalanche", "token": token}).encode()
        request = urllib.request.Request(own + path, body, {"Content-Type": "application/json",
                                                             **({"Origin": origin} if origin else {})})
        try:
            with urllib.request.urlopen(request, timeout=10) as reply:
                return reply.status, json.loads(reply.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())
    try:
        for path in ("/api/newest", "/api/refresh-count", "/api/refresh"):
            assert send(path, None)[0] == 403 and send(path, "http://evil.example")[0] == 403
        assert not (tmp_path / "live").exists()  # refused before anything was sent or written
        status, found = send("/api/newest", own)
        assert status == 200 and [r["address"] for r in found["launches"]] == [LAUNCH_A]
        assert send("/api/newest", own)[0] == 400  # the minute
        status, refused = send("/api/refresh-count", own)
        assert status == 400 and "not fetched live yet" in refused["error"]
    finally:
        server.shutdown()
        server.server_close()


def test_a_listed_create_without_its_token_is_counted_by_its_create(tmp_path: Path) -> None:
    live = demo_live(tmp_path)
    status, counted = cli.post(live, "/api/count", {"network": "avalanche", "create": "0xC1"})
    assert status == 200 and counted["launch"] == TOKEN and not counted["cached"]
    by_address = cli.post(demo_live(tmp_path / "b"), "/api/count", {"network": "avalanche", "token": TOKEN})[1]
    assert counted["spent"] == by_address["spent"] + 1  # the create's receipt, one request of the count's
    assert cli.post(live, "/api/count", {"network": "avalanche", "create": "0xa0"}) == (
        400, {"error": frontlive.NO_DECODER})  # a buy holds no Create
    assert "not a transaction hash" in cli.post(live, "/api/count", {"network": "avalanche", "create": "x1"})[1]["error"]
    moved = {**created("0xc5", 120, None), "erc20Transfers": [
        {"from": {"address": arena.LAUNCHPAD}, "to": {"address": ALICE}, "value": "1", "logIndex": 2,
         "erc20Token": {"address": LAUNCH_B, "name": "Moved", "symbol": "MV", "decimals": 18}}]}
    assert frontlive_list.token_of(moved) == (LAUNCH_B, "Moved", "MV")  # no mint: the one token its legs move
