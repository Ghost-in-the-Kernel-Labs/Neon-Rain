"""T-08's pieces (scripts/checks/t08.py, Precisions 11 and 12, R-052, R-053): the exit rule, the stamp check, the
edges' floor, the curve shuffles and LSD, and the CLI's scratch path. The run on the synthetic market is
test/test_t08_synthetic.py (slow)."""
import random
from pathlib import Path

import polars as pl
import pytest

from neonrain.harness.market import StampRefused
from scripts.checks import t08
from scripts.checks.t08_probe import scratch


def trade(token: str, time: int, side: str, amount: float) -> tuple:
    return (token, time, time, 0, side, amount)


def test_a_sell_of_delta_of_the_balance_closes_the_position() -> None:
    assert t08.past_positions([trade("A", 0, "buy", 100.0), trade("A", 10, "sell", 1.0)], 50) == [("A", 10.0, True)]


def test_a_sell_under_delta_is_no_event_and_lowers_the_balance_the_next_is_read_against() -> None:
    # 0.9 lowers the balance to 99.1, so 0.995 is at least δ of it (it would not be of 100)
    found = t08.past_positions([trade("A", 0, "buy", 100.0), trade("A", 1, "sell", 0.9),
                                trade("A", 2, "sell", 0.995)], 50)
    assert found == [("A", 2.0, True)]
    assert t08.past_positions([trade("A", 0, "buy", 100.0), trade("A", 1, "sell", 0.99)], 50) == [("A", 50.0, False)]


def test_an_open_position_is_censored_at_the_first_buy_here() -> None:
    assert t08.past_positions([trade("A", 5, "buy", 10.0), trade("A", 7, "buy", 10.0)], 50) == [("A", 45.0, False)]


def test_a_sell_with_no_buy_before_it_is_ignored() -> None:
    assert t08.past_positions([trade("A", 0, "sell", 5.0)], 50) == []
    found = t08.past_positions([trade("B", 0, "sell", 50.0), trade("B", 5, "buy", 100.0), trade("B", 6, "sell", 0.5)],
                               50)
    assert found == [("B", 45.0, False)]


def test_a_position_is_opened_once_and_a_rebuy_after_its_event_is_ignored() -> None:
    found = t08.past_positions([trade("A", 0, "buy", 100.0), trade("A", 10, "sell", 50.0),
                                trade("A", 20, "buy", 100.0)], 90)
    assert found == [("A", 10.0, True)]  # not reopened at 20 and censored at 90


def test_each_other_token_is_one_position_in_token_order() -> None:
    found = t08.past_positions([trade("B", 0, "buy", 1.0), trade("A", 1, "buy", 1.0), trade("A", 3, "sell", 1.0)], 9)
    assert found == [("A", 2.0, True), ("B", 9.0, False)]


def test_the_kaplan_meier_curve_and_the_own_chance() -> None:
    curve = t08.km([("a", 1.0, True), ("b", 2.0, False), ("c", 3.0, True), ("d", 3.0, False)])
    assert curve == ([1.0, 3.0], [0.75, 0.75 * 0.5])
    assert t08.surviving(curve, 0.5) == 1.0
    assert t08.own_chance(curve, 1.0, 2) == pytest.approx(1 - 0.375 / 0.75)
    assert t08.own_chance(([1.0], [0.0]), 5.0, 2) == 1.0  # S(τ) = 0


KEY = ("solana", "L1", "h1")
FIRST = (100, 5, 2)


@pytest.mark.parametrize("latest", [None, (99, 9, 9), (100, 5, 1), (100, 4, 7)])
def test_a_history_row_strictly_before_the_first_buy_and_the_cell_passes(latest: tuple | None) -> None:
    t08.check_stamp(KEY, 200, FIRST, latest)


@pytest.mark.parametrize("latest,t", [((100, 5, 2), 200), ((100, 6, 0), 200), ((150, 0, 0), 200),
                                      ((95, 0, 0), 90)])
def test_a_planted_late_history_row_is_refused(latest: tuple, t: int) -> None:
    with pytest.raises(StampRefused):
        t08.check_stamp(KEY, t, FIRST, latest)


def rows(n: int, changes: dict | None = None) -> pl.DataFrame:
    """n design-slice cells of scored entries under (iv), every coordinate defined, but for `changes`."""
    base = {"t": [10 + i for i in range(n)], "past": [3] * n, "ends_in_window": [False] * n,
            "multiple": [float(i) for i in range(n)], "held": [1.0] * n, "share": [0.5] * n, "age": [2.0] * n}
    return pl.DataFrame({**base, **(changes or {})})


def test_edges_hold_at_a_hundred_cells_and_are_quintiles() -> None:
    found = t08.edges_of(rows(100), first=0, design=1_000)
    assert found["multiple"] == pytest.approx([19.8, 39.6, 59.4, 79.2])


def test_edges_of_raises_below_a_hundred_cells() -> None:
    with pytest.raises(ValueError, match="fewer than 100"):
        t08.edges_of(rows(99), first=0, design=1_000)


@pytest.mark.parametrize("changes", [{"multiple": [None] + [1.0] * 99}, {"past": [2] + [3] * 99},
                                     {"ends_in_window": [True] + [False] * 99},
                                     {"t": [1_000] + list(range(10, 109))}])
def test_a_null_an_unscored_entry_a_launch_ending_or_a_cell_past_the_slice_is_not_counted(changes: dict) -> None:
    with pytest.raises(ValueError, match="has 99 design-slice cells"):
        t08.edges_of(rows(100, changes), first=0, design=1_000)


def test_lsd_is_s_minus_the_mean_of_the_shuffles() -> None:
    assert t08.lsd(0.1, [0.0] * 10 + [0.2] * 10) == (pytest.approx(0.0), pytest.approx(0.1))
    assert t08.lsd(0.3, [0.1] * 20) == (pytest.approx(0.2), pytest.approx(0.1))
    assert t08.lsd(None, [0.1] * 20) == (None, None)
    assert t08.lsd(0.3, [0.1] * 19 + [None]) == (None, None)


def test_twenty_curve_shuffles_each_a_permutation_of_the_scored_entries_by_its_seed() -> None:
    frame = pl.DataFrame({"chain": ["s"] * 6, "launch_id": ["L1", "L1", "L2", "L2", "L3", "L3"], "t": [0] * 6,
                          "holder_id": ["a", "b", "a", "c", "d", "e"], "past": [3, 3, 5, 3, 2, 3]})
    keys = sorted([("s", "L1", "a"), ("s", "L1", "b"), ("s", "L2", "a"), ("s", "L2", "c"), ("s", "L3", "e")])
    found = t08.mappings(frame)
    assert len(found) == 20 == len(t08.SHUFFLE_SEEDS)
    for seed, mapping in enumerate(found):
        shuffled = keys[:]
        random.Random(seed).shuffle(shuffled)
        assert mapping == dict(zip(keys, shuffled))


def test_the_largest_wallets_share() -> None:
    assert t08.largest_share([{"holder_id": h} for h in "aabca"]) == pytest.approx(0.6)
    assert t08.largest_share([]) is None


def test_a_rehearsal_never_writes_under_harness(tmp_path: Path) -> None:
    for path in (tmp_path / "harness" / "trials.tsv", tmp_path / "harness" / "token_trials.tsv",
                 tmp_path / "harness" / "goldens" / "x.tsv"):
        with pytest.raises(ValueError, match="scratch trials path"):
            scratch(path, tmp_path)
    assert scratch(tmp_path / "scratch.tsv", tmp_path) == (tmp_path / "scratch.tsv").resolve()


# The sweep's edges (R-057 (5)): each test below holds one line of scripts/checks/t08.py at its boundary.
def test_every_buy_while_open_adds_to_the_balance() -> None:
    # 200 bought: 1.5 is under δ of it (2), so no event; were the second buy dropped it would be (1 of 100)
    found = t08.past_positions([trade("A", 0, "buy", 100.0), trade("A", 1, "buy", 100.0),
                                trade("A", 2, "sell", 1.5)], 50)
    assert found == [("A", 50.0, False)]
    # 150 bought: 1.0 is under 1.5
    found = t08.past_positions([trade("A", 0, "buy", 100.0), trade("A", 1, "buy", 50.0),
                                trade("A", 2, "sell", 1.0)], 50)
    assert found == [("A", 50.0, False)]


def test_a_small_sell_lowers_the_balance_by_its_amount() -> None:
    # 100, sell 0.5 (no event, 99.5 left), sell 0.9 (under 0.995): still open
    found = t08.past_positions([trade("A", 0, "buy", 100.0), trade("A", 1, "sell", 0.5),
                                trade("A", 2, "sell", 0.9)], 50)
    assert found == [("A", 50.0, False)]


def test_the_kaplan_meier_curve_reads_the_values_in_order_whatever_the_tokens() -> None:
    assert t08.km([("a", 5.0, True), ("b", 1.0, True)]) == ([1.0, 5.0], [0.5, 0.0])


def test_the_first_buy_is_by_time_then_height_then_index() -> None:
    rows = [("s", "L", 3, 9, 2, "A", "buy", 1.0, 1.0, "v"), ("s", "L", 3, 8, 7, "A", "buy", 1.0, 1.0, "v"),
            ("s", "L", 3, 8, 7, "B", "buy", 1.0, 1.0, "v"), ("s", "L", 3, 8, 1, "B", "buy", 1.0, 1.0, "v"),
            ("s", "L", 5, 1, 0, "C", "buy", 1.0, 1.0, "v"), ("s", "L", 3, 9, 0, "C", "buy", 1.0, 1.0, "v")]
    from neonrain.tokenharness.market import SWAPS
    found = t08.first_buys(pl.DataFrame(rows, schema=SWAPS, orient="row"))
    assert found == {("s", "L", "A"): (3, 8, 7), ("s", "L", "B"): (3, 8, 1), ("s", "L", "C"): (3, 9, 0)}


def test_a_refused_history_row_names_the_rule() -> None:
    with pytest.raises(StampRefused, match=r"\('solana', 'L1', 'h1'\) at 200: a history row at \(100, 5, 2\) .*R-052 \(C\) 2"):
        t08.check_stamp(KEY, 200, FIRST, (100, 5, 2))


# Decision: J-125, the coordinator's ruling 1 (the unstable sort a defect): rows of one entry at one place are read in
# a fixed order, token then side ("buy" before "sell") then amount, whatever order they came in.
def test_a_buy_and_a_sell_at_one_place_are_read_buy_first_whatever_their_order() -> None:
    rows = [("s", "L", "h", "A", 5, 1, 0, "sell", 50.0), ("s", "L", "h", "A", 5, 1, 0, "buy", 100.0),
            ("s", "L", "h", "B", 5, 1, 0, "buy", 10.0), ("s", "L", "h", "A", 4, 1, 0, "buy", 1.0)]
    schema = {"chain": pl.String, "launch_id": pl.String, "holder_id": pl.String, "token": pl.String, "time": pl.Int64,
              "height": pl.Int64, "index": pl.Int64, "side": pl.String, "token_amount": pl.Float64}
    for order in (rows, rows[::-1], [rows[1], rows[3], rows[0], rows[2]]):
        found = t08.histories(t08.Inputs(None, None, pl.DataFrame(order, schema=schema, orient="row"), {}))  # type: ignore[arg-type]
        assert found == {("s", "L", "h"): [("A", 4, 1, 0, "buy", 1.0), ("A", 5, 1, 0, "buy", 100.0),
                                          ("A", 5, 1, 0, "sell", 50.0), ("B", 5, 1, 0, "buy", 10.0)]}


def test_a_null_coordinate_is_its_own_bin_after_the_others() -> None:
    edges = {n: [1.0, 2.0, 3.0, 4.0] for n in t08.BASE}
    assert t08.bins({"multiple": None, "held": 2.5, "share": 0.0, "age": 9.0}, edges) == (5, 2, 0, 4)


def test_the_stratum_holds_both_its_ends_and_two_launches_are_enough() -> None:
    rows = [{"chain": "s", "launch_id": f"L{k}", "past": 3, "capped": False, "ends_in_window": False, "y_h": k}
            for k in (0, 1)]
    s, kept = t08.statistic(rows, [(0.05, 0.5), (0.95, 0.5)], (False,))
    assert len(kept) == 2 and s is not None


def test_the_history_is_read_in_place_order_by_time_then_height_then_index() -> None:
    schema = {"chain": pl.String, "launch_id": pl.String, "holder_id": pl.String, "token": pl.String, "time": pl.Int64,
              "height": pl.Int64, "index": pl.Int64, "side": pl.String, "token_amount": pl.Float64}
    rows = [("s", "L", "h", "A", 5, 1, 0, "buy", 1.0), ("s", "L", "h", "A", 4, 9, 0, "buy", 1.0),
            ("s", "L", "h", "A", 4, 2, 5, "buy", 1.0), ("s", "L", "h", "B", 4, 2, 1, "buy", 1.0)]
    found = t08.histories(t08.Inputs(None, None, pl.DataFrame(rows, schema=schema, orient="row"), {}))  # type: ignore[arg-type]
    assert [r[1:4] for r in found[("s", "L", "h")]] == [(4, 2, 1), (4, 2, 5), (4, 9, 0), (5, 1, 0)]


def test_an_entrys_curve_leaves_out_its_own_token_and_keeps_its_latest_place() -> None:
    schema = {"chain": pl.String, "launch_id": pl.String, "holder_id": pl.String, "token": pl.String, "time": pl.Int64,
              "height": pl.Int64, "index": pl.Int64, "side": pl.String, "token_amount": pl.Float64}
    rows = [("s", "L", "h", "L", 1, 1, 0, "buy", 1.0), ("s", "L", "h", "A", 3, 1, 0, "buy", 1.0)]
    inputs = t08.Inputs(None, None, pl.DataFrame(rows, schema=schema, orient="row"), {})  # type: ignore[arg-type]
    curves, counts, latest = t08.entry_curves(inputs, {("s", "L", "h"): False}, {("s", "L", "h"): (10, 1, 0)})
    assert counts == {("s", "L", "h"): 1} and latest == {("s", "L", "h"): (3, 1, 0)}


def test_the_answer_keeps_its_types_with_no_cells_and_falls_back_to_climatology() -> None:
    from neonrain.tokenharness import scoring
    clim = scoring.Climatology(0.1, 0.2, [0.5, 0.5], [0.5, 0.5], [0.5, 0.5], [0.5, 0.5], 0.3)
    cells = pl.DataFrame(schema={"chain": pl.String, "launch_id": pl.String, "t": pl.Int64})
    holders = pl.DataFrame(schema={"chain": pl.String, "launch_id": pl.String, "t": pl.Int64, "holder_id": pl.String})
    empty = t08.answer(scoring.Frames(cells, holders), clim, {})
    vector = pl.List(pl.Float64)
    assert [empty.cells.schema[n] for n in ("top_dist", "bot_dist", "sell_top", "sell_bot")] == [vector] * 4
    assert empty.holders.schema["p_sell"] == pl.Float64
    one = pl.DataFrame([("s", "L", 1, "h"), ("s", "L", 1, "g")], schema=holders.schema, orient="row")
    found = t08.answer(scoring.Frames(one.select("chain", "launch_id", "t").unique(), one), clim, {("s", "L", 1, "g"): 0.9})
    assert found.holders["p_sell"].to_list() == [0.9, 0.3]


def test_the_own_note_counts_launches_and_episodes_by_chain_and_says_thin_folds_below_four() -> None:
    from neonrain.tokenharness import split
    from scripts.checks.t08_lines import own_note
    rows = pl.DataFrame({"chain": ["a", "b", "b"], "launch_id": ["L", "L", "L"], "age": [10.0, 10.0, 5000.0],
                         "holder_id": ["h", "h", "g"]})
    assert own_note(rows, 3600, split.FEW_FOLDS) == "launches=2; episodes=3; holders=3; wallets=2"
    assert own_note(rows, 3600, split.FEW_FOLDS - 1).endswith("; thin_folds=3")
