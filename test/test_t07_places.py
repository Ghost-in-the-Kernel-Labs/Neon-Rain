"""T-07's inputs at a cell (scripts/checks/t07.py, R-054 (2) 3, R-052 (B) 6): the price path and its stamp around a launch's
end, the USD row, the cells frame and the stamp refusal, on hand-built launches."""
import math

import numpy as np
import polars as pl
import pytest

from neonrain.harness.market import StampRefused
from neonrain.tokenharness import price as px
from neonrain.tokenharness.market import LABELS, QUOTE_USD, SWAPS, TRANSFERS, VENUES, TokenMarket
from scripts.checks import t07


def trade(time: int, price: float) -> px.Trade:
    return px.Trade(time, time + 1, 7, "a", "buy", 1.0, price, "v", price, True)


def launch(end: int | None = None, kind: str = "dead", venues: tuple = (px.Venue(0, "v", "SOL"),)) -> px.Launch:
    return px.Launch("sol", "L", 0, end, kind, 100_000, list(venues), [])


def test_from_the_end_on_the_path_is_the_death_price() -> None:
    rug = launch(500, "rugged")
    assert [t07.path(rug, [100], [4.0], s) for s in (99, 499, 500, 501)] == [None, 4.0, 0.0, 0.0]
    assert t07.path(launch(500), [100, 600], [4.0, 9.0], 700) == 4.0  # dead: P(end), whatever prints follow


def test_momentum_takes_prices_under_one_and_none_at_zero() -> None:
    assert t07.momentum(launch(), [100, 4000], [0.2, 0.4], 4000) == pytest.approx(math.log(2.0))
    assert t07.momentum(launch(), [100, 4000], [0.0, 0.4], 4000) is None


def test_the_price_s_stamp_is_its_print_s_place_or_the_end() -> None:
    kept = [trade(100, 2.0), trade(300, 3.0)]
    assert t07.price_place(launch(), kept, 99) == (None, None, None, None)
    assert t07.price_place(launch(), kept, 100) == (2.0, 100, 101, 7)
    assert t07.price_place(launch(), kept, 299) == (2.0, 100, 101, 7)
    assert t07.price_place(launch(), kept, 300) == (3.0, 300, 301, 7)
    assert t07.price_place(launch(400), kept, 399) == (3.0, 300, 301, 7)
    assert t07.price_place(launch(400), kept, 400) == (3.0, 400, None, None)
    assert t07.price_place(launch(400, "rugged"), kept, 450) == (0.0, 400, None, None)
    assert t07.price_place(launch(50), kept, 60) == (None, None, None, None)  # dead before any print


def test_the_usd_row_is_the_active_venue_s_last_at_or_before_the_cell() -> None:
    series = px.UsdSeries({"SOL": [10, 20, 30]}, {"SOL": [1.0, 2.0, 3.0]})
    assert [t07.usd_place(launch(), series, t) for t in (9, 10, 29, 30)] == [
        (None, None), (1.0, 10), (2.0, 20), (3.0, 30)]
    assert t07.usd_place(launch(venues=(px.Venue(15, "v", "SOL"),)), series, 12) == (None, None)  # no venue yet
    assert t07.usd_place(launch(venues=(px.Venue(0, "v", "USDC"),)), series, 12) == (None, None)  # no series


def market() -> TokenMarket:
    """L1 has two buys, L2 none asked for; the first cell is before any print, so its price columns begin null."""
    launches = pl.DataFrame({"chain": ["sol"] * 2, "launch_id": ["L1", "L2"], "created": [0, 0],
                             "end": pl.Series([None, None], dtype=pl.Int64), "end_kind": ["alive"] * 2,
                             "observed_until": [90_000] * 2})
    venues = pl.DataFrame([("sol", ln, f"{ln}-v", "curve", 0, 0, "SOL") for ln in ("L1", "L2")], schema=VENUES, orient="row")
    swaps = pl.DataFrame([("sol", ln, t, t, 0, who, "buy", 100.0, q, f"{ln}-v") for ln, t, who, q in (
        ("L1", 100, "a", 50.0), ("L1", 200, "b", 100.0), ("L2", 100, "a", 50.0))], schema=SWAPS, orient="row")
    quote = pl.DataFrame([("SOL", 0, 100.0), ("SOL", 150, 200.0)], schema=QUOTE_USD, orient="row")
    return TokenMarket(launches, venues, swaps, pl.DataFrame(schema=TRANSFERS), pl.DataFrame(schema=LABELS), quote, 90_000)


CELLS = pl.DataFrame([("sol", "L1", t) for t in (50, 100, 200)], schema={"chain": pl.String, "launch_id": pl.String,
                                                                        "t": pl.Int64}, orient="row")


def test_the_cells_frame_holds_the_asked_cells_with_price_and_usd() -> None:
    frame, moved = t07.cells_frame(market(), CELLS)
    assert frame.rows() == [("sol", "L1", 50, 0, None, None, None, None, 100.0, 0),
                            ("sol", "L1", 100, 0, 50.0, 100, 100, 0, 100.0, 0),
                            ("sol", "L1", 200, 0, 200.0, 200, 200, 0, 200.0, 150)]
    assert moved["momentum"].to_list() == [None, 0.0, pytest.approx(math.log(4.0))]


def test_an_input_stamped_after_its_cell_is_refused_and_at_its_cell_is_not(monkeypatch: pytest.MonkeyPatch) -> None:
    assert t07.features(market(), CELLS)["new_money"].null_count() < 3  # stamped at the cell's own second
    real = t07.aggregates
    monkeypatch.setattr(t07, "aggregates", lambda *a: real(*a).with_columns(
        new_money_stamp_time=pl.when(pl.col("t") >= 100).then(pl.col("t") + 1)))
    with pytest.raises(StampRefused, match=r"^T-07: new_money at \('sol', 'L1', 100\) is stamped after its cell"):
        t07.features(market(), CELLS)


def test_a_cell_the_aggregates_do_not_give_keeps_its_momentum(monkeypatch: pytest.MonkeyPatch) -> None:
    real = t07.aggregates
    monkeypatch.setattr(t07, "aggregates", lambda *a: real(*a).filter(pl.col("t") != 200))
    found = t07.features(market(), CELLS)
    assert found["t"].to_list() == [50, 100, 200] and found["new_money"][2] is None and found["momentum"][2] is not None


def test_no_input_gives_no_indicator_column_and_no_cell_no_fit() -> None:
    assert t07.indicators(pl.DataFrame({"t": [1, 2, 3]}), [], {}).shape == (3, 0)
    with pytest.raises(ValueError, match="^T-07: a fit on no training cell$"):
        t07.fit(np.zeros((0, 2)), np.zeros(0))
