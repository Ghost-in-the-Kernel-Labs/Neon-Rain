"""TKH-16 to TKH-21 by hand (R-015d): the model's frames refused, climatology from training, each proper score on a
case computed by hand, the skills, the min_launches floor, and the memorization flag read on skills only."""
import math
import re

import polars as pl
import pytest

from neonrain.tokenharness import scoring
from neonrain.tokenharness.scoring import Frames, ProbabilityRefused

VECTOR = pl.List(pl.Float64)
CELLS = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64}
# The label frames of the document's Precisions, item 7.
LABELS = {**CELLS, "created": pl.Int64, "y_top": pl.Int64, "y_bot": pl.Int64, "j_star": pl.Int64, "k_star": pl.Int64,
          "S_top": VECTOR, "S_bot": VECTOR, "rugged_in_window": pl.Boolean}
FORECAST = {**CELLS, "p_top_now": pl.Float64, "p_bot_now": pl.Float64, "top_dist": VECTOR, "bot_dist": VECTOR,
            "sell_top": VECTOR, "sell_bot": VECTOR}
HOLDERS = {**CELLS, "holder_id": pl.String}
HOLDER_LABELS = {**HOLDERS, "y_h": pl.Int64, "rugged_in_window": pl.Boolean}
J = 1  # two bins: the hand cases stay small


def frame(rows: list[tuple], schema: dict) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=schema, orient="row")


def train() -> Frames:
    cells = frame([("solana", "a", 10, 0, 1, 0, 0, 0, [0.1, None], [0.0, None], False),
                   ("solana", "b", 10, 0, 0, 0, 1, 0, [0.2, 0.3], [0.4, None], False)], LABELS)
    # The rugged holder cell (y_h = 1) is in no climatology: p̄_h = 1/4.
    holders = frame([("solana", "a", 10, f"h{n}", y, False) for n, y in enumerate([1, 0, 0, 0])]
                    + [("solana", "b", 10, "h9", 1, True)], HOLDER_LABELS)
    return Frames(cells, holders)


def held_out() -> Frames:
    cells = frame([("solana", "c", 100, 50, 1, 1, 0, 1, [0.5, None], [0.1, 0.1], False),
                   ("solana", "d", 100, 50, 0, 0, 1, 0, [0.0, 0.2], None, True)], LABELS)
    holders = frame([("solana", "c", 100, "h1", 1, False), ("solana", "d", 100, "h2", 0, True)], HOLDER_LABELS)
    return Frames(cells, holders)


def model() -> Frames:
    cells = frame([("solana", "c", 100, 0.8, 0.6, [0.7, 0.3], [0.5, 0.5], [0.4, 0.0], [0.1, 0.2]),
                   ("solana", "d", 100, 0.4, 0.2, [0.4, 0.6], [0.9, 0.1], [0.1, 0.3], [0.5, 0.5])], FORECAST)
    holders = frame([("solana", "c", 100, "h1", 0.7), ("solana", "d", 100, "h2", 0.4)], {**HOLDERS, "p_sell": pl.Float64})
    return Frames(cells, holders)




def test_brier_and_the_binary_log_score_by_hand() -> None:
    assert scoring.brier([0.2, 0.9], [0, 1]) == pytest.approx((0.04 + 0.01) / 2)
    assert scoring.log_score([0.5, 0.8], [1, 0]) == pytest.approx(-(math.log(0.5) + math.log(0.2)) / 2)
    assert scoring.brier([], []) is None and scoring.log_score([], []) is None


def test_reliability_by_hand() -> None:
    # Bin 0: 0.05 (y 0); bin 1: 0.15, 0.15 (y 1, 0); bin 9: 1.0, 0.95 (y 1, 0).
    found = scoring.reliability([0.05, 0.15, 0.15, 1.0, 0.95], [0, 1, 0, 1, 0])
    assert found.rel == pytest.approx((1 * 0.05**2 + 2 * 0.35**2 + 2 * 0.475**2) / 5)
    assert found.curve[0] == (1, 0.05, 0.0) and found.curve[1][0] == 2 and found.curve[9][0] == 2
    assert found.curve[5] == (0, None, None) and len(found.curve) == 10


def test_reliability_bin_edges() -> None:
    counts = [n for n, _, _ in scoring.reliability([0.0, 0.1, 0.3, 0.9, 1.0], [0] * 5).curve]
    assert counts == [1, 1, 0, 1, 0, 0, 0, 0, 0, 2]


def test_level_log_score_and_rps_by_hand() -> None:
    assert scoring.level_log_score([[0.1, 0.2, 0.3, 0.4]], [2]) == pytest.approx(-math.log(0.3))
    # F = 0.1, 0.3, 0.6, 1.0 against O = 0, 1, 1, 1: 0.01 + 0.49 + 0.16 + 0.
    assert scoring.ranked_probability_score([[0.1, 0.2, 0.3, 0.4]], [1]) == pytest.approx(0.66)
    assert scoring.ranked_probability_score([[0.1, 0.2, 0.3, 0.4]], [3]) == pytest.approx(0.01 + 0.09 + 0.36)


def test_squared_error_only_on_defined_reached_bins() -> None:
    found = scoring.squared_errors([[0.1, 0.2, 0.3, 0.4]], [[0.0, 0.5, None, 0.9]], [2])
    assert found == pytest.approx([0.01, 0.09])
    assert scoring.squared_errors([[0.1, 0.2]], [None], [1]) == []


def test_climatology_from_training_by_hand() -> None:
    found = scoring.climatology(train(), J)
    assert (found.p_top, found.p_bot, found.p_sell) == (0.5, 0.0, 0.25)
    assert found.top == [0.5, 0.5] and found.bot == [0.75, 0.25]  # add-one over N + J + 1 = 4
    assert found.sell_top == pytest.approx([0.15, 0.3]) and found.sell_bot == pytest.approx([0.2, 0.0])


def test_climatology_clips_the_holder_rate_and_refuses_empty_training() -> None:
    cells, holders = train()
    assert scoring.climatology(Frames(cells, holders.with_columns(pl.lit(0).alias("y_h"))), J).p_sell == 1e-6
    assert scoring.climatology(Frames(cells, holders.with_columns(pl.lit(1).alias("y_h"))), J).p_sell == 1 - 1e-6
    message = re.escape("an empty training span: climatology needs training cells and holder cells (TKH-17)")
    with pytest.raises(ValueError, match=f"^{message}$"):
        scoring.climatology(Frames(cells.head(0), holders), J)
    with pytest.raises(ValueError, match=f"^{message}$"):
        scoring.climatology(Frames(cells, holders.filter(pl.col("rugged_in_window"))), J)


def test_every_score_and_skill_on_the_hand_case() -> None:
    # d's holder cell is rugged in its window: scored by LS alone, apart; every other holder number is c's alone.
    found = scoring.scores(held_out(), model(), train(), J, min_launches=2)
    assert list(found) == list(scoring.METRICS)
    expected = {
        "BS_top_now": 0.1, "BSS_top_now": 1 - 0.1 / 0.25, "REL_top_now": 0.1,
        "BS_bot_now": 0.1, "BSS_bot_now": 1 - 0.1 / 0.5, "REL_bot_now": 0.1,
        "LS_top_dist": -(math.log(0.7) + math.log(0.6)) / 2,
        "LSS_top_dist": 1 - (-(math.log(0.7) + math.log(0.6)) / 2) / math.log(2),
        "RPS_top_dist": 0.125, "RPSS_top_dist": 0.5,
        "LS_bot_dist": -(math.log(0.5) + math.log(0.9)) / 2,
        "LSS_bot_dist": 1 - (math.log(0.5) + math.log(0.9)) / (math.log(0.25) + math.log(0.75)),
        "RPS_bot_dist": 0.13, "RPSS_bot_dist": 1 - 0.13 / 0.3125,
        "SE_sell": 0.04 / 5, "SES_sell": 1 - 0.04 / 0.175,
        "BS_holder": 0.09, "LS_holder": -math.log(0.7), "LSS_holder": 1 - math.log(0.7) / math.log(0.25),
        "REL_holder": 0.09, "LS_holder_rugged": -math.log(0.6),
    }
    assert found == {metric: pytest.approx(value, rel=1e-12, abs=1e-15) for metric, value in expected.items()}


def test_row_order_changes_no_number() -> None:
    shuffled = Frames(*(f.reverse() for f in held_out()))
    found = scoring.scores(shuffled, Frames(*(f.reverse() for f in model())), train(), J, 2)
    assert found == scoring.scores(held_out(), model(), train(), J, 2)


def test_under_min_launches_every_metric_is_undefined() -> None:
    assert scoring.scores(held_out(), model(), train(), J, min_launches=3) == dict.fromkeys(scoring.METRICS)
    assert scoring.MIN_LAUNCHES == 10


def test_min_launches_counts_each_frames_own_rows() -> None:
    # Holder cells of launch c alone: one launch, under 2, so every holder number is undefined; the cells' stand.
    test, given = held_out(), model()
    found = scoring.scores(Frames(test.cells, test.holders.head(1)), Frames(given.cells, given.holders.head(1)),
                           train(), J, min_launches=2)
    assert {m for m, v in found.items() if v is None} == set(scoring.HOLDER_METRICS)


def test_a_score_over_no_rows_is_undefined() -> None:
    test, given = held_out(), model()
    found = scoring.scores(Frames(test.cells, test.holders.head(1)), Frames(given.cells, given.holders.head(1)),
                           train(), J, min_launches=1)
    assert found["LS_holder_rugged"] is None and found["LS_holder"] == pytest.approx(-math.log(0.7))


def test_a_skill_against_a_zero_reference_is_undefined() -> None:
    assert scoring.skill(0.1, 0.0) is None and scoring.skill(None, 1.0) is None
    assert scoring.skill(0.25, 0.5) == 0.5


def refused(cells: pl.DataFrame | None = None, holders: pl.DataFrame | None = None) -> str:
    given = model()
    with pytest.raises(ProbabilityRefused) as caught:
        scoring.check_model(Frames(given.cells if cells is None else cells,
                                   given.holders if holders is None else holders), held_out(), J)
    return str(caught.value)


def test_the_honest_frames_hold() -> None:
    scoring.check_model(model(), held_out(), J)


def test_a_missing_an_extra_and_a_repeated_row_are_refused() -> None:
    cells = model().cells
    assert "cell frame: row ('solana', 'd', 100) is missing" in refused(cells.head(1))
    assert "row ('solana', 'e', 100) is extra" in refused(pl.concat([cells, cells.tail(1).with_columns(
        pl.lit("e").alias("launch_id"))]))
    assert "row ('solana', 'd', 100) is extra" in refused(pl.concat([cells, cells.tail(1)]))
    assert "holder frame: row ('solana', 'c', 100, 'h1') is missing" in refused(holders=model().holders.tail(1))


@pytest.mark.parametrize(("column", "value"), [
    ("p_top_now", None), ("p_top_now", 1.01), ("p_bot_now", -0.01), ("p_bot_now", float("nan")),
    ("top_dist", [1.0]), ("top_dist", [1.0, 0.0]), ("bot_dist", [0.5, 0.5 + 2e-9]), ("bot_dist", None),
    ("sell_top", [0.1, 1.1]), ("sell_bot", [0.1, None]), ("sell_bot", [0.1, 0.2, 0.3]),
])
def test_a_value_outside_its_range_is_refused_naming_column_and_row(column: str, value: object) -> None:
    cells = model().cells
    broken = cells.with_columns(pl.Series(column, [cells[column][0], value], dtype=cells.schema[column]))
    assert f"cell frame, column '{column}': row ('solana', 'd', 100)" in refused(broken)


def test_a_distribution_within_the_tolerance_holds() -> None:
    cells = model().cells
    scoring.check_model(Frames(cells.with_columns(pl.Series("top_dist", [[0.7, 0.3], [0.4, 0.6 + 5e-10]])),
                               model().holders), held_out(), J)


@pytest.mark.parametrize("value", [0.0, 1.0, None])
def test_a_holder_probability_must_be_strictly_inside(value: float | None) -> None:
    holders = model().holders.with_columns(pl.Series("p_sell", [value, 0.4], dtype=pl.Float64))
    assert "holder frame, column 'p_sell': row ('solana', 'c', 100, 'h1')" in refused(holders=holders)


def test_a_column_of_the_wrong_type_is_refused() -> None:
    assert "column 'p_top_now' is missing or not" in refused(model().cells.drop("p_top_now"))


def test_the_flag_is_read_on_skills_only_and_a_flagged_skill_does_not_beat_climatology() -> None:
    # Groups average 0.1 and −0.05: mean 0.025, sd ≈ 0.106 > 0.025 (HAR-08).
    grid = {(f, g): dict.fromkeys(scoring.METRICS, 0.1 if g == 0 else -0.05) for f in (0, 1) for g in (0, 1)}
    found = scoring.dispersions(grid)
    assert found["BSS_top_now"].fits_names and not found["BS_top_now"].fits_names
    assert {m for m, d in found.items() if d.fits_names} == set(scoring.SKILL_OF)
    assert not scoring.beats_climatology(found["BSS_top_now"])
    steady = scoring.dispersions({(f, g): dict.fromkeys(scoring.METRICS, 0.1) for f in (0, 1) for g in (0, 1)})
    assert scoring.beats_climatology(steady["BSS_top_now"])
    assert found["BSS_top_now"].folds.mean == pytest.approx(0.025)


def test_a_probability_may_be_exactly_zero_or_one_and_a_selling_share_exactly_one() -> None:
    cells = model().cells.with_columns(pl.Series("p_top_now", [0.0, 1.0]), pl.Series("p_bot_now", [1.0, 0.0]),
                                       pl.Series("sell_top", [[0.0, 1.0], [1.0, 0.0]]),
                                       pl.Series("sell_bot", [[1.0, 1.0], [0.0, 0.0]]))
    scoring.check_model(Frames(cells, model().holders), held_out(), J)


def test_a_missing_key_column_is_refused_naming_the_first_in_key_order() -> None:
    cells = model().cells
    assert refused(cells.drop("chain")) == "cell frame: column 'chain' is missing (TKH-16)"
    assert refused(cells.drop("t", "chain")) == "cell frame: column 'chain' is missing (TKH-16)"
    assert refused(holders=model().holders.drop("holder_id")) == "holder frame: column 'holder_id' is missing (TKH-16)"


def test_the_first_offending_row_in_key_order_is_named_when_several_are_bad() -> None:
    cells = model().cells.reverse().with_columns(pl.Series("p_top_now", [None, None], dtype=pl.Float64))
    assert "column 'p_top_now': row ('solana', 'c', 100) is null or out of its range (TKH-16)" in refused(cells)


def test_a_score_over_no_row_is_undefined_in_every_form() -> None:
    nothing = Frames(held_out().cells.head(0), held_out().holders.head(0))
    found = scoring.raw_scores(nothing, scoring.Forecast([], [], [], [], [], [], []))
    assert set(found) == set(scoring.METRICS) - set(scoring.SKILL_OF)
    assert all(value is None for value in found.values())
    assert scoring.level_log_score([], []) is None and scoring.mean_or_none([]) is None
    assert scoring.mean_or_none([1.0, 2.0]) == 1.5


def test_holder_scores_with_every_holder_cell_rugged_leave_the_kept_scores_undefined() -> None:
    found = scoring.holder_scores([0.5, 0.25], [1, 0], [True, True])
    assert found["BS_holder"] is None and found["LS_holder"] is None and found["REL_holder"] is None
    assert found["LS_holder_rugged"] == pytest.approx(-(math.log(0.5) + math.log(0.75)) / 2)


def test_launches_are_counted_by_chain_and_launch_id() -> None:
    rows = pl.DataFrame({"chain": ["solana", "base", "solana", "solana"], "launch_id": ["a", "a", "b", "a"]})
    assert scoring.launches_in(rows) == 3


def test_a_selling_mean_reads_only_the_bins_up_to_the_reach_and_has_one_entry_per_bin() -> None:
    found = scoring.sell_means([[0.2, 0.4, 0.9], [0.4, None, 0.9]], [1, 0], 2)
    assert found == pytest.approx([0.3, 0.4, 0.0])


def test_the_flag_is_cleared_to_false_and_zero_is_not_beating_climatology() -> None:
    found = scoring.dispersions({(f, g): dict.fromkeys(scoring.METRICS, 0.0) for f in (0, 1) for g in (0, 1)})
    assert found["BS_top_now"].fits_names is False
    assert found["BSS_top_now"].folds.mean == 0 and not scoring.beats_climatology(found["BSS_top_now"])
