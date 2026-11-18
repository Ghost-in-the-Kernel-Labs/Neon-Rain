"""R-059's front end, offline: hand-made frames in a temporary folder (made-up ids, no chain data), the view cut at a
moment, the refusals, and the server's answers."""
import json
from pathlib import Path

import polars as pl
import pytest

from scripts import frontend as cli
from scripts.checks import frontend as f

TOKEN = "0xAbC0000000000000000000000000000000000001"
OTHER = "0xabc0000000000000000000000000000000000002"


def swap(launch: str, time: int, height: int, index: int, holder: str, side: str, tokens: float, quote: float) -> dict:
    return {"chain": "avalanche", "launch_id": launch, "time": time, "height": height, "index": index,
            "holder_id": holder, "side": side, "token_amount": tokens, "quote_amount": quote, "venue_id": "v"}


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """Two Avalanche batches: TOKEN's swaps split across them, out of place order in the file; OTHER with one."""
    first, second = tmp_path / "avax/census/batch_1", tmp_path / "avax/census/batch_2"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    pl.DataFrame([{"chain": "avalanche", "launch_id": TOKEN, "created": 100, "observed_until": 900}]).write_parquet(
        first / "launches.parquet")
    pl.DataFrame([{"chain": "avalanche", "launch_id": OTHER, "created": 200, "observed_until": 900}]).write_parquet(
        second / "launches.parquet")
    pl.DataFrame([
        swap(TOKEN, 120, 11, 0, "w2", "buy", 100.0, 2.0),
        swap(TOKEN, 110, 10, 5, "w1", "buy", 100.0, 1.0),
        swap(TOKEN, 110, 10, 2, "w1", "buy", 0.0, 0.5),  # no price: counted, not drawn
    ]).write_parquet(first / "swaps.parquet")
    pl.DataFrame([
        swap(TOKEN, 300, 30, 0, "w2", "sell", 50.0, 3.0),
        swap(OTHER, 250, 25, 0, "w3", "buy", 10.0, 1.0),
    ]).write_parquet(second / "swaps.parquet")
    return tmp_path


def test_the_view_reads_every_batch_in_place_order(data: Path) -> None:
    v = f.view(data, "avalanche", TOKEN)
    assert v["known"] == [[110, 0.01], [120, 0.02], [300, 0.06]]
    assert v["after"] == [] and v["after_trades"] == 0
    assert v["summary"] == {"trades": 4, "buys": 3, "sells": 1, "holders": 2, "volume": 6.5, "first": 110, "last": 300}
    assert [row[0] for row in v["trades"]] == [300, 120, 110, 110]  # newest first
    assert v["prediction"]["available"] is False and "phase 15" in v["prediction"]["why"]


def test_a_moment_cuts_what_was_known_and_sets_the_rest_apart(data: Path) -> None:
    v = f.view(data, "avalanche", TOKEN, as_of=120)
    assert v["known"] == [[110, 0.01], [120, 0.02]]
    assert v["after"] == [[300, 0.06]] and v["after_trades"] == 1
    assert v["summary"]["trades"] == 3 and v["summary"]["last"] == 120 and v["summary"]["sells"] == 0
    assert all(row[0] <= 120 for row in v["trades"])
    before = f.view(data, "avalanche", TOKEN, as_of=0)
    assert before["known"] == [] and before["summary"]["trades"] == 0 and before["summary"]["first"] is None


def test_an_avalanche_address_is_found_in_any_case(data: Path) -> None:
    assert f.view(data, "avalanche", TOKEN.lower())["launch"]["launch_id"] == TOKEN
    assert f.view(data, "avalanche", f"  {TOKEN.upper().replace('0X', '0x')} ")["launch"]["launch_id"] == TOKEN


def test_the_refusals_name_what_is_missing(data: Path, tmp_path: Path) -> None:
    with pytest.raises(f.ViewError, match="unknown network"):
        f.view(data, "ethereum", TOKEN)
    with pytest.raises(f.ViewError, match="no launch"):
        f.view(data, "avalanche", "0xdead")
    with pytest.raises(f.ViewError, match="no launches frames"):
        f.view(data, "solana", TOKEN)


def test_the_listing_puts_the_most_traded_first(data: Path) -> None:
    assert f.listing(data, "avalanche") == [{"launch_id": TOKEN, "created": 100, "trades": 4, "live": False},
                                            {"launch_id": OTHER, "created": 200, "trades": 1, "live": False}]
    assert len(f.listing(data, "avalanche", limit=1)) == 1


def test_the_table_keeps_the_newest_rows(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(f, "TRADES_SHOWN", 2)
    v = f.view(data, "avalanche", TOKEN)
    assert [row[0] for row in v["trades"]] == [300, 120] and v["trades_shown"] == 2 and v["summary"]["trades"] == 4


def test_the_server_answers_and_refuses(data: Path) -> None:
    status, body = cli.answer(data, "/api/networks", {}, solana=True)  # --solana: both, as before the demo
    assert status == 200 and [n["key"] for n in body] == ["solana", "avalanche"]
    status, body = cli.answer(data, "/api/view", {"network": ["avalanche"], "token": [TOKEN], "as_of": ["120"]})
    assert status == 200 and body["as_of"] == 120
    assert cli.answer(data, "/api/view", {"network": ["avalanche"], "token": [TOKEN], "as_of": ["noon"]})[0] == 400
    assert cli.answer(data, "/api/view", {"network": ["avalanche"], "token": ["0x1"]})[0] == 404
    assert cli.answer(data, "/api/launches", {"network": ["avalanche"]})[1][0]["launch_id"] == TOKEN
    assert cli.answer(data, "/api/other", {})[0] == 404


def test_the_server_refuses_a_data_folder_in_the_repository() -> None:
    assert cli.main(["--data", str(cli.ROOT / "data")]) == 2
    assert cli.main(["--data", str(cli.ROOT)]) == 2


def test_the_page_is_served_and_binds_this_machine_only() -> None:
    assert cli.HOST == "127.0.0.1"
    page = cli.PAGE.read_text()
    assert "/api/view" in page and "/api/networks" in page and "<script src" not in page  # no outside code
    assert "/api/record" in page and "/api/names" in page  # slices (v) and (iv)
    assert not any(sink in page for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
                                             "eval(", "new Function"))  # chain text is set as text only


def write_checkpoint(path: Path, rows: list[tuple[int, float | None]]) -> None:
    """quoteusd's checkpoint lines, one per grid point (a None price is a point with no row)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"g": t, "row": None if usd is None else [t, usd], "tx": 1}) for t, usd in rows]
    path.write_text("\n".join(lines) + "\n")


def test_usd_is_the_last_series_row_at_or_before_each_trade(data: Path) -> None:
    write_checkpoint(data / "avax/quote/avax_usd.parquet.ckpt", [(100, 10.0), (115, 11.0), (125, None), (130, 11.5)])
    v = f.view(data, "avalanche", TOKEN, as_of=120)
    assert v["usd"]["known"] == [[110, pytest.approx(0.1)], [120, pytest.approx(0.22)]]  # 110 reads 100's, 120 reads 115's
    assert v["usd"]["after"] == [[300, pytest.approx(0.69)]]  # after the moment, still the row at or before it
    assert v["usd"]["volume"] == pytest.approx(1.0 * 10 + 0.5 * 10 + 2.0 * 11)
    assert v["usd"]["uncovered"] == 0
    assert v["usd"]["series"] == {"source": "checkpoint", "rows": 3, "first": 100, "last": 130}


def test_a_moment_never_reads_a_later_usd_row(data: Path) -> None:
    write_checkpoint(data / "avax/quote/avax_usd.parquet.ckpt", [(111, 10.0), (130, 11.0)])
    v = f.view(data, "avalanche", TOKEN)
    assert v["usd"]["known"] == [[120, pytest.approx(0.2)], [300, pytest.approx(0.66)]]  # 110 has no row before it
    assert v["usd"]["uncovered"] == 2  # the two trades at 110


def test_a_stale_row_is_no_price(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_checkpoint(data / "avax/quote/avax_usd.parquet.ckpt", [(99, 10.0), (100, 10.0)])
    monkeypatch.setattr(f, "STALE", 15)
    v = f.view(data, "avalanche", TOKEN)
    assert v["usd"]["known"] == [[110, pytest.approx(0.1)]] and v["usd"]["uncovered"] == 2  # 120 is 20 s on
    monkeypatch.setattr(f, "STALE", 20)
    assert f.view(data, "avalanche", TOKEN)["usd"]["known"][-1] == [120, pytest.approx(0.2)]


def test_the_checkpoint_is_continuity_checked_as_the_writer_checks_it(data: Path) -> None:
    write_checkpoint(data / "avax/quote/avax_usd.parquet.ckpt", [(100, 10.0), (105, 10.1), (108, 99.0), (115, 10.2)])
    series, source = f.usd_series(data, f.network("avalanche"))
    assert source == "checkpoint" and series["usd"].to_list() == [10.0, 10.1, 10.2]


def test_the_whole_series_is_read_before_the_checkpoint(data: Path) -> None:
    write_checkpoint(data / "avax/quote/avax_usd.parquet.ckpt", [(100, 10.0)])
    pl.DataFrame({"quote_asset": ["AVAX"] * 2, "time": [200, 100], "usd": [30.0, 20.0]}).write_parquet(
        data / "avax/quote/avax_usd.parquet")
    series, source = f.usd_series(data, f.network("avalanche"))
    assert source == "whole" and series.rows() == [(100, 20.0), (200, 30.0)]
    assert f.view(data, "avalanche", TOKEN)["usd"]["known"][0] == [110, pytest.approx(0.2)]


def test_no_series_gives_no_usd_price(data: Path) -> None:
    v = f.view(data, "avalanche", TOKEN)
    assert v["usd"]["known"] == [] and v["usd"]["uncovered"] == 4 and v["usd"]["volume"] == 0.0
    assert v["usd"]["series"] == {"source": "none", "rows": 0, "first": None, "last": None}


LIVE = "0x" + "11" * 20  # test_chain_arena's TOKEN: the hand-built launch the fake chain serves


def write_live(data: Path, token: str, record: bool = True, truncated: bool = False) -> None:
    """A live fetch's folder by hand: its launch, one swap and (unless `record` is False) its RECORD."""
    folder = data / "live/avalanche" / token
    folder.mkdir(parents=True)
    pl.DataFrame([{"chain": "avalanche", "launch_id": token, "created": 500, "observed_until": 990}]).write_parquet(
        folder / "launches.parquet")
    pl.DataFrame([swap(token, 510, 50, 0, "w9", "buy", 10.0, 1.0)]).write_parquet(folder / "swaps.parquet")
    if record:
        (folder / "live.json").write_text(json.dumps({"fetched_at": 1000, "requests": 42, "truncated": truncated,
                                                      "observed_until": 990}))


def test_a_live_fetch_is_read_from_its_cache_and_marked(data: Path) -> None:
    token = "0x" + "ab" * 20
    write_live(data, token, truncated=True)
    v = f.view(data, "avalanche", token.upper().replace("0X", "0x"))
    assert v["live"] is True and v["known"] == [[510, 0.1]]
    assert v["live_record"] == {"fetched_at": 1000, "requests": 42, "truncated": True, "observed_until": 990,
                                "note": "live fetch, not in the universe"}
    census = f.view(data, "avalanche", TOKEN)
    assert census["live"] is False and census["live_record"] is None
    rows = f.listing(data, "avalanche")
    assert [(r["launch_id"], r["live"]) for r in rows] == [(TOKEN, False), (OTHER, False), (token, True)]


def test_a_live_folder_without_its_record_is_not_whole_and_not_read(data: Path) -> None:
    token = "0x" + "cd" * 20
    write_live(data, token, record=False)
    with pytest.raises(f.NotOnDisk):
        f.view(data, "avalanche", token)
    assert all(not r["live"] for r in f.listing(data, "avalanche"))
    status, body = cli.answer(data, "/api/view", {"network": ["avalanche"], "token": [token]})
    assert status == 404 and body["not_on_disk"] is True


def test_live_fetches_alone_are_listed_and_viewed(tmp_path: Path) -> None:
    write_live(tmp_path, LIVE)
    assert f.listing(tmp_path, "avalanche") == [{"launch_id": LIVE, "created": 500, "trades": 1, "live": True}]
    assert f.view(tmp_path, "avalanche", LIVE)["live"] is True


def fake_live(tmp_path: Path) -> cli.Live:
    """The server's Live over test_frontlive's fake chain."""
    from test_avax_census import serve
    from test_chain_arena import migrated
    from test_frontlive import wired

    def make() -> tuple:
        client, _, guard = wired(serve(migrated()), tmp_path)
        return client, guard
    return cli.Live(tmp_path / "live", {"avalanche": cli.avalanche(make)}, lambda: 1_900_000_000)


def test_a_post_counts_then_fetches_in_the_background(tmp_path: Path) -> None:
    live = fake_live(tmp_path)
    assert cli.answer(tmp_path, "/api/fetch-status", {}, live)[1] == {"state": "idle"}
    status, counted = cli.post(live, "/api/count", {"network": "avalanche", "token": LIVE})
    assert status == 200 and counted["transactions"] == 4 and not counted["over"]
    assert not (tmp_path / "live/avalanche" / LIVE / "live.json").exists()  # a count fetches no receipt
    status, started = cli.post(live, "/api/fetch", {"network": "avalanche", "token": LIVE, "prefix": False})
    assert status == 202 and started["state"] == "running"
    live.thread.join(30)
    done = live.read()
    assert done["state"] == "done" and done["record"]["requests"] == counted["requests"]
    v = cli.answer(tmp_path, "/api/view", {"network": ["avalanche"], "token": [LIVE]})[1]
    assert v["live"] is True and v["summary"]["trades"] == 2
    assert {p.name for p in tmp_path.iterdir()} == {"live", "locks"}  # live/, and the shared limiter's --locks
    assert not (tmp_path / "names").exists()  # the server writes the names table never (R-059, a live name)


def test_a_live_folder_holding_only_a_name_is_not_a_launch_on_disk(data: Path) -> None:
    folder = data / "live/avalanche" / LIVE
    folder.mkdir(parents=True)
    (folder / "name.json").write_text(json.dumps({"address": LIVE, "tx": "0xc1", "name": "Only", "symbol": "O"}))
    with pytest.raises(f.NotOnDisk):
        f.view(data, "avalanche", LIVE)
    assert all(not r["live"] for r in f.listing(data, "avalanche"))
    names = cli.answer(data, "/api/names", {"network": ["avalanche"], "name": ["only"]})[1]
    assert names["matches"] == [{"address": LIVE, "name": "Only", "symbol": "O", "live": True}]


def test_a_post_is_refused_for_solana_a_bad_token_and_while_one_runs(tmp_path: Path) -> None:
    live = fake_live(tmp_path)
    for path in ("/api/count", "/api/fetch"):  # a GET never fetches
        assert cli.answer(tmp_path, path, {"network": ["avalanche"], "token": [LIVE]}, live)[0] == 404
    assert not (tmp_path / "live").exists()
    assert cli.post(live, "/api/fetch", {"network": "solana", "token": LIVE}) == (
        409, {"error": "Solana live fetch is off until SOL/USD is whole (R-059)"})
    assert cli.post(live, "/api/count", {"network": "ethereum", "token": LIVE})[0] == 404
    assert cli.post(live, "/api/count", {"network": "avalanche", "token": "0x1"})[0] == 400
    assert cli.post(live, "/api/other", {"network": "avalanche", "token": LIVE})[0] == 404
    live.status = {"state": "running"}
    assert cli.post(live, "/api/fetch", {"network": "avalanche", "token": LIVE}) == (
        400, {"error": "a live fetch is running; one at a time"})


def test_a_post_from_another_origin_is_refused(tmp_path: Path) -> None:
    import threading
    import urllib.error
    import urllib.request

    server = cli.ThreadingHTTPServer((cli.HOST, 0), cli.handler(tmp_path, fake_live(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    own = f"http://{cli.HOST}:{server.server_address[1]}"
    body = json.dumps({"network": "solana", "token": LIVE}).encode()

    def status(origin: str | None) -> int:
        request = urllib.request.Request(own + "/api/count", body, {"Content-Type": "application/json",
                                                                     **({"Origin": origin} if origin else {})})
        try:
            return urllib.request.urlopen(request, timeout=10).status
        except urllib.error.HTTPError as error:
            return error.code
    try:
        assert status(None) == 403 and status("http://evil.example") == 403
        assert status(own.replace("127.0.0.1", "localhost")) == 403
        assert status(own) == 409  # through the Origin check: Solana is off
    finally:
        server.shutdown()
        server.server_close()
