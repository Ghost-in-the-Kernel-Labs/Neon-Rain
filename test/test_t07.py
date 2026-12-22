"""T-07's models (R-054 (2); docs/RESULTS.md's "T-07"): crypto momentum and its first-print fallback, the quintile
edges and their 100-cell floor, the indicators, the ridge logistic fit (the intercept unpenalised), the null rules
and the per-cell floor. Hand-built numbers only; the lines are test_t07_lines.py's, the probe's rule
test_t07_probe.py's, a run on the synthetic market test_t07_synthetic.py's (slow)."""
import math

import numpy as np
import polars as pl
import pytest

from neonrain.actors.aggregates import FEATURES
from neonrain.tokenharness import price as px
from scripts.checks import t07

INPUTS = t07.INPUTS["aggregate"]


def launch(end: int | None = None, kind: str = "dead") -> px.Launch:
    return px.Launch("solana", "L", 0, end, kind, 100_000, [], [])


# P_t at 4000 is the print at 4000 (8); P(400), the path at that second, is the print at 400 (2): ln 4. A lookback
# one second longer would read the print at 100 (1): ln 8.
def test_momentum_reads_the_path_at_t_minus_an_hour() -> None:
    assert t07.momentum(launch(), [100, 400, 4000], [1.0, 2.0, 8.0], 4000) == pytest.approx(math.log(4.0))
    assert t07.momentum(launch(), [100, 400, 4000], [1.0, 2.0, 8.0], 4399) == pytest.approx(math.log(4.0))


# At 2500 there is no print by 2500 − 3600: the first qualifying print (2, at 1000) stands in; P_t is 4: ln 2.
def test_momentum_falls_back_to_the_first_print_when_there_is_none_an_hour_before() -> None:
    assert t07.momentum(launch(), [1000, 2000], [2.0, 4.0], 2500) == pytest.approx(math.log(2.0))


def test_momentum_is_null_with_no_print_or_a_price_of_zero() -> None:
    assert t07.momentum(launch(), [], [], 5000) is None
    assert t07.momentum(launch(), [5000], [1.0], 4000) is None  # no P_t yet
    assert t07.momentum(launch(end=500, kind="rugged"), [100], [1.0], 600) is None  # the death price is 0


def rows(n: int, changes: dict | None = None) -> pl.DataFrame:
    """n design-slice cells, every input defined, but for `changes`."""
    base = {"t": [10 + i for i in range(n)], **{name: [float(i) for i in range(n)] for name in INPUTS}}
    return pl.DataFrame({**base, **(changes or {})})


def test_edges_hold_at_a_hundred_cells_and_are_quintiles_for_every_input() -> None:
    found = t07.edges_of(rows(100), first=0, design=1_000)
    assert set(found) == {"momentum", *FEATURES}
    assert found["new_money"] == pytest.approx([19.8, 39.6, 59.4, 79.2])


@pytest.mark.parametrize("n,changes", [(99, {}), (100, {"cost_distance": [None] + [1.0] * 99}),
                                       (100, {"t": [1_000] + list(range(10, 109))})])
def test_edges_of_raises_below_a_hundred_cells_a_null_or_a_cell_past_the_slice_not_counted(n: int,
                                                                                         changes: dict) -> None:
    with pytest.raises(ValueError, match="has 99 design-slice cells, fewer than 100"):
        t07.edges_of(rows(n, changes), first=0, design=1_000)


# Edges 1, 2, 3, 4: 0.5 is bin 0, 1 (on an edge) bin 1, 9 bin 4; two inputs give two blocks of five.
def test_indicators_are_one_column_per_input_and_bin() -> None:
    frame = pl.DataFrame({"a": [0.5, 1.0, 9.0], "b": [2.5, 2.5, 2.5]})
    found = t07.indicators(frame, ["a", "b"], {"a": [1, 2, 3, 4], "b": [1, 2, 3, 4]})
    assert found.tolist() == [[1, 0, 0, 0, 0, 0, 0, 1, 0, 0], [0, 1, 0, 0, 0, 0, 0, 1, 0, 0],
                              [0, 0, 0, 0, 1, 0, 0, 1, 0, 0]]


# y = 1, 1, 1, 0: with no indicator, the fit is the unpenalised intercept ln(0.75 / 0.25) = ln 3. With one indicator
# that is 1 on every row (collinear with the intercept), the penalty puts it all in the intercept: ln 3 and 0.
def test_the_intercept_is_unpenalised_and_the_indicators_are() -> None:
    y = np.array([1.0, 1.0, 1.0, 0.0])
    assert t07.fit(np.zeros((4, 0)), y)[0] == pytest.approx(math.log(3.0))
    beta = t07.fit(np.ones((4, 1)), y)
    assert beta == pytest.approx([math.log(3.0), 0.0], abs=1e-9)
    assert t07.predict(beta, np.ones((4, 1))) == pytest.approx([0.75] * 4)


# Bin 0 rows: 1 of 5 up; bin 1 rows: 4 of 5. The fit ranks bin 1 above bin 0; the penalty shrinks the weights toward
# 0 (a smaller λ leaves them larger); with λ near 0 the probabilities are the bins' rates, 0.2 and 0.8.
def test_the_fit_gives_the_bins_direction_and_the_penalty_shrinks_it() -> None:
    x = np.array([[1.0, 0.0]] * 5 + [[0.0, 1.0]] * 5)
    y = np.array([1, 0, 0, 0, 0, 1, 1, 1, 1, 0], dtype=float)
    beta = t07.fit(x, y)
    loose = t07.fit(x, y, penalty=1e-6)
    assert beta[2] > beta[1] and abs(beta[2] - beta[1]) < abs(loose[2] - loose[1])
    assert t07.predict(loose, x[[0, 5]]) == pytest.approx([0.2, 0.8], abs=1e-4)
    with pytest.raises(ValueError, match="no training cell"):
        t07.fit(np.zeros((0, 2)), np.zeros(0))


def cells(n: int, launches: int, nulls: dict | None = None) -> pl.DataFrame:
    """n cells over `launches` launches, inputs cycling over five values, y_top 1 on the upper half of momentum."""
    base = {"chain": ["solana"] * n, "launch_id": [f"L{i % launches}" for i in range(n)], "t": list(range(n)),
            "y_top": [int(i % 5 >= 3) for i in range(n)], "y_bot": [int(i % 5 < 2) for i in range(n)],
            **{name: [float(i % 5) for i in range(n)] for name in INPUTS}}
    return pl.DataFrame({**base, **(nulls or {})})


EDGES = {name: [0.5, 1.5, 2.5, 3.5] for name in INPUTS}


# The third test cell has null momentum: climatology's 0.3 in both. The fourth has a null cost distance: (a)'s
# probability in both. Every other cell has its own (a) and (b).
def test_a_null_momentum_takes_climatology_and_a_null_feature_takes_a_in_both() -> None:
    test = cells(5, 1, {"momentum": [0.0, 1.0, None, 3.0, 4.0], "cost_distance": [0.0, 1.0, 2.0, None, 4.0]})
    a, b, nulls = t07.probabilities(cells(50, 5), test, EDGES, "y_top", 0.3)
    assert a[2] == b[2] == 0.3
    assert b[3] == a[3] != 0.3
    assert a[4] > a[0] and b[4] != a[4] and nulls == {"null_momentum": 1, "null_aggregate": 1, "equal_labels": 0}


# Training cells with a null input of (b) are left out of both fits: the same rows for (a) and (b).
def test_both_models_fit_on_the_cells_with_every_input_of_b() -> None:
    train = cells(50, 5)
    flipped = pl.concat([train, cells(50, 5, {"y_top": [1 - int(i % 5 >= 3) for i in range(50)],
                                              "unknown_basis_share": [None] * 50})])
    assert t07.probabilities(flipped, cells(5, 1), EDGES, "y_top", 0.3)[:2] == \
        t07.probabilities(train, cells(5, 1), EDGES, "y_top", 0.3)[:2]
    other = train.with_columns(S_top=pl.lit(None))  # a null label column drops no cell
    assert t07.probabilities(other, cells(5, 1), EDGES, "y_top", 0.3) == \
        t07.probabilities(train, cells(5, 1), EDGES, "y_top", 0.3)


# TKH-21's min_launches (10) per cell, not T-08's 2: 9 launches leave the cell undefined; a perfect (a) too.
def test_the_statistic_needs_ten_launches_and_a_brier_of_a_above_zero() -> None:
    y = [int(i % 5 >= 3) for i in range(20)]
    a, b = [0.5] * 20, [0.9 if v else 0.1 for v in y]
    assert t07.statistic(cells(20, 9), a, b, "y_top") is None
    assert t07.statistic(cells(20, 10), a, b, "y_top") == pytest.approx(1 - 0.01 / 0.25)
    assert t07.statistic(cells(20, 10), [float(v) for v in y], b, "y_top") is None
    assert t07.statistic(cells(20, 2), a, b, "y_top", floor=2) == pytest.approx(1 - 0.01 / 0.25)  # the probe's
    assert t07.statistic(cells(20, 1), a, b, "y_top", floor=2) is None


# Training labels all 0 (or all 1): the fit's unpenalised intercept would run off and the Hessian go singular, so
# both models hand climatology's probability on every test cell, the (fold, group) cell counted once as equal_labels.
@pytest.mark.parametrize("value", [0, 1])
def test_training_labels_all_equal_give_climatology_in_both_and_are_counted(value: int) -> None:
    train = cells(50, 5, {"y_top": [value] * 50})
    a, b, nulls = t07.probabilities(train, cells(5, 1), EDGES, "y_top", 0.3)
    assert a == b == [0.3] * 5
    assert nulls == {"null_momentum": 0, "null_aggregate": 0, "equal_labels": 1}
    assert t07.probabilities(cells(50, 5), cells(5, 1), EDGES, "y_top", 0.3)[2]["equal_labels"] == 0
