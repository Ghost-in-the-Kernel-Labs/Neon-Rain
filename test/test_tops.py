"""What a top looked like (scripts/checks/tops.py, ROADMAP 10.6), on hand-worked launches; no real data."""
import polars as pl
import pytest

from neonrain.actors import costbasis
from neonrain.tokenharness import price as px
from neonrain.tokenharness.market import LABELS, QUOTE_USD, SWAPS, TRANSFERS, VENUES, TokenMarket
from scripts.checks import tops

DAY = 86_400


def swap(t: int, who: str, side: str, tokens: float, quote: float, launch: str = "L") -> tuple:
    return ("sol", launch, t, t, 0, who, side, tokens, quote, f"{launch}-curve")


def held_of(rows: list[tuple]) -> tuple[pl.DataFrame, pl.DataFrame]:
    swaps = pl.DataFrame(rows, schema=SWAPS, orient="row")
    return swaps, costbasis.positions(swaps, pl.DataFrame(schema=TRANSFERS), pl.DataFrame(schema=LABELS))


# a buys 100 at 1, b buys 100 at 3 (the top); then a sells 60 at 2 (profit), b sells 100 at 1 (loss), and a, having
# bought 50 more at 1, sells 90: 40 of it is what it held at the top
ROWS = [swap(10, "a", "buy", 100, 100), swap(20, "b", "buy", 100, 300), swap(50, "a", "sell", 60, 120),
        swap(100, "b", "sell", 100, 100), swap(150, "a", "buy", 50, 50), swap(400, "a", "sell", 90, 180)]


def test_a_sale_is_split_by_the_sellers_cost_just_before_it() -> None:
    found = tops.moves(*held_of(ROWS))
    assert [(m.holder, m.side, m.profit, m.loss, m.unknown) for m in found if m.side == "sell"] == [
        ("a", "sell", 60, 0, 0), ("b", "sell", 0, 100, 0), ("a", "sell", 90, 0, 0)]
    assert [m.place[0] for m in found] == [10, 20, 50, 100, 150, 400]
    assert [(m.profit, m.loss, m.unknown) for m in found if m.side == "buy"] == [(0, 0, 0)] * 3


def test_a_sale_at_cost_is_no_profit_and_tokens_never_bought_are_unknown() -> None:
    swaps, held = held_of([swap(10, "a", "buy", 100, 100), swap(20, "a", "sell", 150, 150), swap(30, "z", "sell", 5, 5)])
    sales = [m for m in tops.moves(swaps, held) if m.side == "sell"]
    assert [(m.profit, m.loss, m.unknown) for m in sales] == [(0, 100, 50), (0, 0, 5)]


def test_received_tokens_split_a_sale_pro_rata() -> None:
    swaps = pl.DataFrame([swap(10, "a", "buy", 100, 100), swap(30, "a", "sell", 40, 80)], schema=SWAPS, orient="row")
    gift = pl.DataFrame([("sol", "L", 20, 20, 0, "x", "a", 300.0)], schema=TRANSFERS, orient="row")
    held = costbasis.positions(swaps, gift, pl.DataFrame(schema=LABELS))
    assert [(m.profit, m.loss, m.unknown) for m in tops.moves(swaps, held) if m.side == "sell"] == [(10, 0, 30)]


def test_the_moment_counts_each_holder_to_what_it_held_and_splits_the_windows() -> None:
    swaps, held = held_of(ROWS)
    got = tops.moment(tops.moves(swaps, held), held, (20, 20, 0), 1_000)
    assert got is not None
    assert (got["after_60"], got["profit_60"], got["loss_60"], got["unknown_60"]) == (0.3, 0.3, 0, 0)
    assert (got["after_300"], got["profit_300"], got["loss_300"]) == (0.8, 0.3, 0.5)
    assert got["after_3600"] == pytest.approx(1.0) and got["profit_3600"] == pytest.approx(0.5)
    assert (got["sold_before_60"], got["bought_before_60"]) == (0, 1.0)
    assert got["half"] == 80 and got["holders"] == 2
    late = tops.moment(tops.moves(swaps, held), held, (100, 100, 0), 1_000)
    assert late is not None and late["sold_before_60"] == 4.0 and late["sold_before_300"] == 4.0  # 160 sold over 40 held
    assert tops.moment(tops.moves(swaps, held), held, (20, 20, 0), 99)["half"] is None  # type: ignore[index]


def test_the_window_edges() -> None:
    rows = [swap(10, "a", "buy", 100, 100), swap(70, "b", "buy", 100, 100), swap(130, "a", "sell", 100, 100)]
    swaps, held = held_of(rows)
    got = tops.moment(tops.moves(swaps, held), held, (70, 70, 0), 130)
    assert got is not None and got["after_60"] == 0.5 and got["half"] == 60  # W and `until` are included
    assert got["bought_before_60"] == 0.5  # the second W before the moment is not


def test_with_nothing_held_there_is_no_moment() -> None:
    swaps, held = held_of([swap(10, "a", "buy", 1, 1), swap(20, "a", "sell", 1, 1)])
    assert tops.moment(tops.moves(swaps, held), held, (20, 20, 0), 100) is None


def prints(prices: list[float]) -> list[px.Trade]:
    return [px.Trade(k, k, 0, "a", "buy", 1.0, p, "v", p, True) for k, p in enumerate(prices)]


def test_the_top_is_the_first_highest_and_the_bottom_the_first_lowest_after_it() -> None:
    assert tops.picks(prints([1, 5, 5, 2, 2, 3]))["top"] == [1]
    assert tops.picks(prints([1, 5, 5, 2, 2, 3]))["bottom"] == [3]
    assert tops.picks(prints([1, 2, 3]))["bottom"] == []
    found = tops.picks(prints([1.0] * 5 + [9.0] + [5.0] * 4 + [0.5] + [2.0] * 12))
    assert found == {"top": [5], "bottom": [10], "control": [2, 4, 6, 8, 12, 14, 16, 18, 20]}


def market(created: list[int], count: int = 20) -> TokenMarket:
    names = [f"L{k}" for k in range(len(created))]
    rows = [swap(c + 10 * k, f"h{k}", "buy", 100, 100.0 + k, ln) for c, ln in zip(created, names) for k in range(count)]
    rows += [swap(c + 10 * count, "h0", "sell", 100, 50, ln) for c, ln in zip(created, names)]
    launches = pl.DataFrame({"chain": ["sol"] * len(names), "launch_id": names, "created": created,
                             "end": pl.Series([None] * len(names), dtype=pl.Int64), "end_kind": ["alive"] * len(names),
                             "observed_until": [c + 7 * DAY for c in created]})
    venues = pl.DataFrame([("sol", ln, f"{ln}-curve", "curve", 0, c, "SOL") for c, ln in zip(created, names)],
                          schema=VENUES, orient="row")
    quote = pl.DataFrame([("SOL", 0, 100.0)], schema=QUOTE_USD, orient="row")
    return TokenMarket(launches, venues, pl.DataFrame(rows, schema=SWAPS, orient="row"),
                       pl.DataFrame(schema=TRANSFERS), pl.DataFrame(schema=LABELS), quote, max(created) + 7 * DAY)


def test_only_launches_whose_horizon_is_inside_the_design_slice_are_read() -> None:
    rows, eligible = tops.measure(market([0, 2 * DAY - 1, 2 * DAY]), DAY, 3 * DAY)
    assert eligible == 2 and {r["launch_id"] for r in rows} == {"L0", "L1"}
    top = next(r for r in rows if r["kind"] == "top")
    assert top["age"] == 190 and top["after_60"] == 0.05 and top["loss_60"] == 0.05
    assert sum(r["kind"] == "bottom" for r in rows) == 2


def test_prints_past_the_horizon_are_not_read_and_a_thin_launch_is_left_out() -> None:
    assert tops.measure(market([0], 18), DAY, 3 * DAY) == ([], 1)  # 19 prints
    assert tops.measure(market([0], 19), DAY, 3 * DAY)[0] != []
    rows, _ = tops.measure(market([0], 25), 190, 3 * DAY)  # prints at 0 to 190: the twentieth is the top, and last
    assert {r["kind"] for r in rows} == {"top", "control"}
    assert all(r["bought_before_3600"] <= 1.0 + 1e-9 for r in rows if r["kind"] == "top")
    assert next(r for r in rows if r["kind"] == "top")["after_60"] == 0  # the sale at 250 is past the horizon


def test_the_summary_takes_one_number_a_launch() -> None:
    blank = {f"{n}_{w}": 0.0 for n in ("after", "profit") for w in tops.WINDOWS}
    rows = [{"launch_id": ln, "kind": kind, "half": half, **blank, "after_60": v} for ln, kind, half, v in (
        ("A", "top", 5.0, 0.5), ("B", "top", None, 0.1), ("A", "control", None, 0.0), ("A", "control", None, 0.2),
        ("A", "control", None, 0.9))]
    found = tops.summary(rows, 7)
    assert (found["eligible"], found["read"]) == (7, 2)
    assert found["top"]["moments"] == 2 and found["top"]["after_60"] == [0.2, 0.3, 0.4]
    assert found["top"]["half"] == [5.0, 5.0, 5.0] and found["top"]["half_reached"] == 0.5
    assert found["control"]["after_60"] == [0.2, 0.2, 0.2] and found["control"]["half"] is None
    assert found["bottom"] == {"moments": 0, "half_reached": None}
    assert found["levels"][60][0.1] == [1.0, 1.0] and found["levels"][60][0.5] == [0.5, 0.0]
