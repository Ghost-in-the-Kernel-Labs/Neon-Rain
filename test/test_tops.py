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


# Heights far from seconds, supplies under one token, a holder the moment does not know and one with received tokens
def test_a_moment_in_small_amounts_reads_seconds_not_heights() -> None:
    def at(t: int, who: str, side: str, tokens: float, quote: float) -> tuple:
        return ("sol", "L", t, t + 5_000, 0, who, side, tokens, quote, "L-curve")
    swaps = pl.DataFrame([at(10, "a", "buy", 0.2, 0.2), at(30, "a", "sell", 0.1, 0.2), at(40, "late", "buy", 9, 9),
                          at(45, "late", "sell", 9, 9), at(50, "a", "sell", 0.05, 0.01), at(60, "g", "sell", 0.1, 0.1)],
                         schema=SWAPS, orient="row")
    gift = pl.DataFrame([("sol", "L", 20, 5_020, 0, "x", "g", 0.2)], schema=TRANSFERS, orient="row")
    held = costbasis.positions(swaps, gift, pl.DataFrame(schema=LABELS))
    found = tops.moves(swaps, held)
    own = tops.balances(held, (20, 5_020, 0))
    assert own == {"a": 0.2, "g": 0.2}
    assert [pytest.approx(row) for row in tops.after(found, (20, 5_020, 0), own, 100)] == [
        (10, 0.1, 0.0, 0.0), (30, 0.0, 0.05, 0.0), (40, 0.0, 0.0, 0.1)]
    got = tops.moment(found, held, (20, 5_020, 0), 100)
    assert got is not None and got["half"] == 40 and got["bought_before_60"] == pytest.approx(0.5)
    assert tops.balances(held, (45, 5_045, 0)) == {"a": pytest.approx(0.1), "g": 0.2}  # one that sold out is no holder
    assert tops.after(found, (30, 5_030, 0), {"a": 0.1}, 100) == [pytest.approx((20, 0.0, 0.05, 0.0))]  # its own print is not after it


def test_the_seconds_before_a_moment_are_read_not_the_heights() -> None:
    one = tops.Move((10, 9_000, 0), "a", "buy", 5.0, 0.0, 0.0, 0.0)
    held = pl.DataFrame({"time": [200], "height": [9_100], "index": [0], "holder_id": ["a"], "known_qty": [5.0],
                         "unknown_qty": [0.0]})
    got = tops.moment([one], held, (200, 9_100, 0), 300)
    assert got is not None and got["bought_before_60"] == 0 and got["bought_before_300"] == 1.0


def test_a_capped_sale_keeps_its_split() -> None:
    sale = tops.Move((50, 50, 0), "a", "sell", 10.0, 2.0, 3.0, 5.0)
    assert tops.after([sale], (20, 20, 0), {"a": 5.0}, 100) == [(30, 1.0, 1.5, 2.5)]


def test_a_launch_s_age_and_its_last_second_are_read() -> None:
    rows, _ = tops.measure(market([1_000]), 200, 3 * DAY)  # the sale is at the last second of the horizon
    top = next(r for r in rows if r["kind"] == "top")
    assert top["age"] == 190 and top["after_60"] == 0.05


def test_a_swap_at_the_slice_s_end_is_not_read(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list = []
    real = costbasis.positions
    monkeypatch.setattr(tops.costbasis, "positions", lambda s, t, labels: seen.append((s, t)) or real(s, t, labels))
    one = market([0])
    one = one._replace(transfers=pl.DataFrame([("sol", "L0", t, t, 5, "x", "y", 1.0) for t in (199, 200)],
                                              schema=TRANSFERS, orient="row"))
    tops.measure(one, 150, 200)
    assert seen[0][0]["time"].max() == 190 and seen[0][1]["time"].to_list() == [199]


def test_the_summary_rounds_and_leaves_an_empty_kind_blank() -> None:
    row = {"launch_id": "A", "kind": "top", "half": 1.0, **{f"after_{w}": 0.123456 for w in tops.WINDOWS}}
    rows = [row, {**row, "launch_id": "B"}, {**row, "launch_id": "C", "half": None}]
    found = tops.summary(rows, 3)
    assert found["top"]["after_60"] == [0.1235] * 3 and found["top"]["half_reached"] == 0.6667
    assert found["levels"][60][0.1] == [1.0, None]
    mixed = [{**row, "after_60": v, "launch_id": n} for n, v in (("A", 0.9), ("B", 0.0), ("C", 0.0))]
    assert tops.summary(mixed, 3)["levels"][60][0.5] == [0.3333, None]
    assert tops.summary(rows[:1], 1)["top"]["half_reached"] == 1.0
