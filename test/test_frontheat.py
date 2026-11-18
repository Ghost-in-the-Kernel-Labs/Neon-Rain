"""Slice (vii), the holders' cost-basis heatmap, offline: hand-made frames in a temporary folder (made-up ids, no chain
data), each column worked by hand from costbasis's rules, the moment's cut, the empty cases, USD and the server."""
import json
from pathlib import Path

import polars as pl
import pytest

from neonrain.actors import costbasis
from scripts import frontend as cli
from scripts.checks import frontheat as h

TOKEN = "0xAbC0000000000000000000000000000000000001"
ONE = "0xabc0000000000000000000000000000000000002"
NONE_KNOWN = "0xabc0000000000000000000000000000000000003"


def swap(launch: str, place: tuple[int, int, int], holder: str, side: str, tokens: float, quote: float) -> dict:
    return {"chain": "avalanche", "launch_id": launch, "time": place[0], "height": place[1], "index": place[2],
            "holder_id": holder, "side": side, "token_amount": tokens, "quote_amount": quote, "venue_id": "v"}


def move(launch: str, place: tuple[int, int, int], src: str | None, dst: str | None, amount: float) -> dict:
    return {"chain": "avalanche", "launch_id": launch, "time": place[0], "height": place[1], "index": place[2],
            "from_id": src, "to_id": dst, "amount": amount}


@pytest.fixture(autouse=True)
def small_grid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(h, "COLUMNS", 4)
    monkeypatch.setattr(h, "BINS", 4)
    h.CACHE.clear()


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """TOKEN: w1 buys at 0.01, w2 at 0.04, the pool buys at 0.02 (no position), w2 sells half at 0.02, w1 passes half
    to w3 (unknown basis), w1 buys again at 1.0; each swap's token leg is a transfer. ONE: a single buy. NONE_KNOWN:
    a mint to w5 and a pool buy, so no holder has a known basis."""
    folder = tmp_path / "avax/census/batch_1"
    folder.mkdir(parents=True)
    pl.DataFrame([{"chain": "avalanche", "launch_id": launch, "created": 100, "observed_until": 900}
                  for launch in (TOKEN, ONE, NONE_KNOWN)]).write_parquet(folder / "launches.parquet")
    pl.DataFrame([
        swap(TOKEN, (110, 10, 5), "w1", "buy", 100.0, 1.0), swap(TOKEN, (120, 11, 0), "w2", "buy", 100.0, 4.0),
        swap(TOKEN, (130, 12, 0), "pool", "buy", 10.0, 0.2), swap(TOKEN, (400, 40, 0), "w2", "sell", 50.0, 1.0),
        swap(TOKEN, (800, 80, 0), "w1", "buy", 10.0, 10.0), swap(ONE, (200, 20, 0), "w9", "buy", 10.0, 1.0),
        swap(NONE_KNOWN, (160, 16, 0), "pool", "buy", 10.0, 1.0),
    ]).write_parquet(folder / "swaps.parquet")
    pl.DataFrame([
        move(TOKEN, (105, 9, 0), None, "pool", 1000.0), move(TOKEN, (110, 10, 5), "pool", "w1", 100.0),
        move(TOKEN, (120, 11, 0), "pool", "w2", 100.0), move(TOKEN, (400, 40, 0), "w2", "pool", 50.0),
        move(TOKEN, (600, 60, 0), "w1", "w3", 50.0), move(TOKEN, (800, 80, 0), "pool", "w1", 10.0),
        move(ONE, (200, 20, 0), "pool", "w9", 10.0), move(NONE_KNOWN, (150, 15, 0), None, "w5", 40.0),
    ]).write_parquet(folder / "transfers.parquet")
    pl.DataFrame([{"chain": "avalanche", "address": "pool", "class": "pool"}]).write_parquet(folder / "labels.parquet")
    return tmp_path


def test_each_column_is_the_known_supply_by_average_cost(data: Path) -> None:
    m = h.heatmap(data, "avalanche", TOKEN)
    assert m["empty"] is None and m["times"] == [300, 500, 700, 900] and m["units"] == "AVAX"
    assert m["edges"][0] == pytest.approx(0.01) and m["edges"][-1] == pytest.approx(1.0)  # bins: 0.01, .0316, .1, .316
    cols = m["columns"]
    assert cols[0]["cells"] == [0.5, 0.5, 0.0, 0.0] and cols[0]["known_supply"] == 200.0
    assert cols[0]["unknown"] == 0.0 and cols[0]["underwater"] == 0.5  # w2's 0.04 over the pool's last 0.02
    assert cols[1]["cells"] == [pytest.approx(2 / 3, abs=1e-5), pytest.approx(1 / 3, abs=1e-5), 0.0, 0.0]
    assert cols[1]["underwater"] == pytest.approx(1 / 3)
    assert cols[2]["cells"] == [0.5, 0.5, 0.0, 0.0] and cols[2]["unknown"] == pytest.approx(1 / 3)  # w3's 50
    assert cols[3]["cells"] == [0.0, pytest.approx(50 / 110, abs=1e-5), pytest.approx(60 / 110, abs=1e-5), 0.0]
    assert cols[3]["underwater"] == 0.0 and cols[3]["unknown"] == pytest.approx(50 / 160)  # w1's avg 10.5/60
    assert m["price"][-1] == [800, 1.0] and m["labelled"] == [{"address": "pool", "class": "pool"}]
    assert "predicts nothing" in m["note"] and "not today's holders" in m["window"] and "unknown" in m["convention"]


def test_the_columns_are_position_at_at_each_end(data: Path) -> None:
    swaps, transfers, labels = h.frames(data, h.frontend.network("avalanche"), TOKEN, False)
    held = costbasis.positions(swaps, transfers, labels)
    times = [99, 110, 115, 400, 401, 650, 900]
    together = h.states(held, times)
    for col, t in enumerate(times):
        one = together.filter(pl.col("col") == col).drop("col").sort(costbasis.HOLDER)
        assert one.equals(costbasis.position_at(held, t).select(one.columns))


def test_a_moment_reads_no_later_trade_not_even_for_the_axis(data: Path) -> None:
    m = h.heatmap(data, "avalanche", TOKEN, as_of=450)
    assert m["times"][-1] == 450 and all(t <= 450 for t, _ in m["price"])
    assert m["edges"][-1] == pytest.approx(0.04)  # the later 1.0 is not on the axis
    whole = h.heatmap(data, "avalanche", TOKEN)  # the same positions, cut at 450, give the same last column
    assert m["columns"][-1]["known_supply"] == 150.0 and whole["columns"][1]["known_supply"] == 150.0


def test_the_empty_cases_say_why(data: Path) -> None:
    assert h.heatmap(data, "avalanche", TOKEN, as_of=99)["empty"] == "the moment is before the launch's create"
    early = h.heatmap(data, "avalanche", TOKEN, as_of=105)
    assert early["empty"] == "no priced trade up to the end" and early["columns"] == []


def test_a_single_trade_spans_half_to_double_its_price(data: Path) -> None:
    m = h.heatmap(data, "avalanche", ONE)
    assert m["edges"][0] == pytest.approx(0.05) and m["edges"][-1] == pytest.approx(0.2)
    last = m["columns"][-1]["cells"]
    assert sum(last) == pytest.approx(1.0)
    k = next(i for i, share in enumerate(last) if share)
    assert m["edges"][k] * 0.999 <= 0.1 <= m["edges"][k + 1] * 1.001


def test_no_known_basis_is_said_not_drawn_as_zero_cost(data: Path) -> None:
    m = h.heatmap(data, "avalanche", NONE_KNOWN)
    for col in m["columns"]:
        assert col["cells"] == [0.0] * 4 and col["known_supply"] == 0.0
        assert col["unknown"] == 1.0 and col["underwater"] is None


def write_checkpoint(path: Path, rows: list[tuple[int, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps({"g": t, "row": [t, usd], "tx": 1}) for t, usd in rows) + "\n")


def test_usd_prices_every_amount_at_its_time_or_is_refused(data: Path) -> None:
    write_checkpoint(data / "avax/quote/avax_usd.parquet.ckpt", [(100, 10.0), (300, 10.0), (500, 10.0), (700, 10.0)])
    m = h.heatmap(data, "avalanche", TOKEN, usd=True)
    assert m["units"] == "USD" and m["edges"][0] == pytest.approx(0.1) and m["edges"][-1] == pytest.approx(10.0)
    assert m["columns"][0]["cells"] == [0.5, 0.5, 0.0, 0.0]
    h.CACHE.clear()
    write_checkpoint(data / "avax/quote/avax_usd.parquet.ckpt", [(115, 10.0), (300, 10.0)])
    refused = h.heatmap(data, "avalanche", TOKEN, usd=True)
    assert refused["empty"] == "1 buy(s) up to the end have no USD price yet: USD is refused, use AVAX"


def test_positions_are_kept_in_memory_and_nothing_is_written(data: Path) -> None:
    before = sorted(p for p in data.rglob("*"))
    first = h.heatmap(data, "avalanche", TOKEN)
    assert len(h.CACHE) == 1 and h.heatmap(data, "avalanche", TOKEN, as_of=450)["times"][-1] == 450
    assert len(h.CACHE) == 1 and h.heatmap(data, "avalanche", TOKEN) == first
    assert sorted(p for p in data.rglob("*")) == before


def test_the_server_answers_the_heatmap(data: Path) -> None:
    status, body = cli.answer(data, "/api/heatmap", {"network": ["avalanche"], "token": [TOKEN.lower()],
                                                     "as_of": ["450"]})
    assert status == 200 and body["as_of"] == 450 and body["units"] == "AVAX"
    assert cli.answer(data, "/api/heatmap", {"network": ["avalanche"], "token": [TOKEN], "units": ["usd"]})[1][
        "units"] == "USD"
    assert cli.answer(data, "/api/heatmap", {"network": ["avalanche"], "token": [TOKEN], "as_of": ["noon"]})[0] == 400
    assert cli.answer(data, "/api/heatmap", {"network": ["avalanche"], "token": ["0x1"]})[0] == 404


def test_the_page_draws_the_heatmap_and_says_what_it_is() -> None:
    page = cli.PAGE.read_text()
    assert "/api/heatmap" in page and "predicts nothing" in page and "unknown basis" in page


def test_the_column_is_the_last_trade_s_moment_worked_by_hand(data: Path) -> None:
    c = h.heatmap(data, "avalanche", TOKEN, as_of=450)["column"]  # bins 0.01, .0141, .02, .0283 to .04
    assert c["time"] == 400 and c["price"] == pytest.approx(0.02)  # w2's sell; the next trade is at 800
    assert c["cells"] == [pytest.approx(2 / 3, abs=1e-5), 0.0, 0.0, pytest.approx(1 / 3, abs=1e-5)]
    assert c["loss"] == [0.0, 0.0, 0.0, pytest.approx(1 / 3, abs=1e-5)] and c["holders"] == [1, 0, 0, 1]
    assert c["profit"] == pytest.approx(2 / 3) and c["underwater"] == pytest.approx(1 / 3)  # w1 at 0.01, w2 at 0.04
    assert (c["holders_profit"], c["holders_underwater"], c["holders_unknown_only"]) == (1, 1, 0)  # the pool: none
    assert c["known_supply"] == 150.0 and c["unknown"] == 0.0 and c["median_multiple"] == pytest.approx(0.5)
    assert [b["share"] for b in c["bands"]] == [pytest.approx(2 / 3), 0.0, pytest.approx(1 / 3), 0.0]
    whole = h.heatmap(data, "avalanche", TOKEN)["column"]  # at 800: w1 avg 10.5/60, w2 0.04, w3's 50 unknown
    assert whole["time"] == 800 and whole["profit"] == 1.0 and whole["holders_unknown_only"] == 1
    assert whole["unknown"] == pytest.approx(50 / 160) and whole["median_multiple"] == pytest.approx(0.175)
    assert whole["holders"] == [0, 1, 1, 0] and whole["cells"][2] == pytest.approx(60 / 110, abs=1e-5)


def test_the_column_reads_no_later_trade_nor_a_later_transfer(data: Path) -> None:
    swaps, transfers, labels = h.frames(data, h.frontend.network("avalanche"), TOKEN, False)
    cut = h.heatmap(data, "avalanche", TOKEN, as_of=450)
    early = h.frontcolumn.column(costbasis.positions(swaps.filter(pl.col("time") <= 450), transfers.filter(
        pl.col("time") <= 450), labels), cut["price"], cut["edges"], 450)
    assert early == cut["column"]  # the same as if nothing after 450 were on disk
    assert h.heatmap(data, "avalanche", TOKEN, as_of=399)["column"]["time"] == 130  # the pool's buy, not 400
    later = h.heatmap(data, "avalanche", TOKEN, as_of=650)["column"]  # w1 -> w3 at 600 is after the last trade
    assert later["time"] == 400 and later["holders_unknown_only"] == 0 and later["unknown"] == 0.0


def test_unknown_basis_is_apart_and_one_or_no_trade_is_said(data: Path) -> None:
    none = h.heatmap(data, "avalanche", NONE_KNOWN)["column"]  # w5's mint only
    assert none["unknown"] == 1.0 and none["holders_unknown_only"] == 1 and none["cells"] == [0.0] * 4
    assert none["profit"] is None and none["underwater"] is None and none["median_multiple"] is None
    assert none["holders_profit"] == none["holders_underwater"] == 0 and none["bands"][0]["share"] is None
    one = h.heatmap(data, "avalanche", ONE)["column"]  # bought at 0.1, the price 0.1: at cost is in profit
    assert one["profit"] == 1.0 and one["holders_profit"] == 1 and one["median_multiple"] == pytest.approx(1.0)
    assert [b["share"] for b in one["bands"]] == [0.0, 1.0, 0.0, 0.0]
    assert h.heatmap(data, "avalanche", TOKEN, as_of=105)["column"] is None
    assert h.frontcolumn.weighted_median([2.0, 1.0], [5.0, 5.0]) == 1.0
    assert h.frontcolumn.weighted_median([], []) is None


def test_the_page_draws_the_column_and_says_it_forecasts_nothing() -> None:
    page = cli.PAGE.read_text()
    assert h.frontcolumn.FORECAST in page and "col-now" in page and "at a loss (underwater)" in page
    assert "the last trade at or before the moment" in page and "predicts nothing" in page
