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
    assert f.listing(data, "avalanche") == [{"launch_id": TOKEN, "created": 100, "trades": 4},
                                            {"launch_id": OTHER, "created": 200, "trades": 1}]
    assert len(f.listing(data, "avalanche", limit=1)) == 1


def test_the_table_keeps_the_newest_rows(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(f, "TRADES_SHOWN", 2)
    v = f.view(data, "avalanche", TOKEN)
    assert [row[0] for row in v["trades"]] == [300, 120] and v["trades_shown"] == 2 and v["summary"]["trades"] == 4


def test_the_server_answers_and_refuses(data: Path) -> None:
    status, body = cli.answer(data, "/api/networks", {})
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
