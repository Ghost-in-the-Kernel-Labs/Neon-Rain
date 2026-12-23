"""T-16's frozen fit, its grid and its reading (scripts/checks/t16.py, R-067), and its probe. Hand-made rows."""
import numpy as np
import polars as pl
import pytest

from neonrain.tokenharness import scoring, split
from scripts.checks import t07, t15, t15_probe, t16, t16_probe
from test_t15 import rows

NAMES = t15.INPUTS["holders"]
NEW, HIGH = t16.METRICS
DAY = 86400


def noisy(n: int, launches: int, seed: int = 0) -> pl.DataFrame:
    """`rows` with every input drawn, the age whole hours, and the target following new_money."""
    draw = np.random.default_rng(seed).standard_normal((n, len(NAMES)))
    made = {name: draw[:, i].tolist() for i, name in enumerate(NAMES)}
    made["age"] = [float(i % 200) for i in range(n)]
    return rows(n, launches, {**made, "y_turn_top": (draw[:, NAMES.index("new_money")] > 0.3).astype(int).tolist()})


def test_the_constants_are_the_rules() -> None:
    assert t16.FIRST_NEW == 1_793_836_800 and t16.WEEK == 604_800  # 2026-11-05 00:00 UTC
    assert t16.AGE_QUANTILES == pytest.approx([0.05 * k for k in range(1, 20)])
    assert (t16.MIN_LAUNCHES, t16.MIN_POSITIVE, t16.MIN_WEEKS, t16.MIN_GROUPS_ABOVE) == (700, 100, 4, 4)
    assert (t16.THETA, t16.HIGH, t16.TARGET) == (0.02, 0.8, "y_turn_top")


def test_the_fit_reads_only_cells_whose_label_ends_before_the_new_days() -> None:
    old = noisy(400, 20)
    found = t16.freeze(old, 0, 10, 310)  # t + 10 < 310: the cells 0 to 299
    train = old.head(300)
    edges = {**t15.edges_of(train, 0, split.DESIGN),
             "age": sorted({float(q) for q in np.quantile(train["age"].to_numpy(), t16.AGE_QUANTILES)})}
    assert found.edges == edges and len(found.edges["age"]) == 19 and len(found.edges["new_money"]) == 4
    assert found.cells == 300 and found.rate == pytest.approx(train["y_turn_top"].mean())
    y = train["y_turn_top"].to_numpy().astype(float)
    for beta, names in ((found.activity, t15.INPUTS["activity"]), (found.holders, NAMES)):
        assert np.array_equal(beta, t07.fit(t07.indicators(train, names, edges), y))


def test_a_cell_missing_a_holder_input_is_not_fitted_on_and_equal_labels_are_refused() -> None:
    old = noisy(400, 20).with_columns(new_money=pl.when(pl.col("t") > 5).then(pl.col("new_money")),
                                      beside=pl.lit(None, pl.Float64))  # a null in no input leaves no cell out
    found = t16.freeze(old, 0, 10, 1_000)
    assert found.cells == 394 and found.rate == pytest.approx(old["y_turn_top"].mean())
    for equal in (0, 1):
        with pytest.raises(ValueError, match="^T-16: the training labels are all equal, or there is none$"):
            t16.freeze(old.with_columns(y_turn_top=pl.lit(equal)), 0, 10, 1_000)
    apart = old.with_columns(new_money=pl.when(pl.col("t") > 199).then(pl.col("new_money")),
                             cost_distance=pl.when(pl.col("t") < 200).then(pl.col("cost_distance")))
    with pytest.raises(ValueError, match="or there is none$"):
        t16.freeze(apart, 0, 10, 1_000)


FIRST = 5_000_000


def launches_of(n: int) -> pl.DataFrame:
    return pl.DataFrame({"chain": ["sol"] * n, "launch_id": [f"L{i}" for i in range(n)],
                         "created": [FIRST + (i % 2) * t16.WEEK for i in range(n)]})


def test_a_null_holder_input_takes_the_activity_models_probability() -> None:
    frozen = t16.freeze(noisy(400, 20), 0, 10, 1_000)
    new = noisy(30, 5, 1).with_columns(new_money=pl.when(pl.col("t") != 3).then(pl.col("new_money")))
    found = t16.predictions(frozen, new)
    assert found["null_holders"].to_list() == [t == 3 for t in range(30)]
    assert found["p_a"].to_list() == t07.predicted(frozen.activity, new, t15.INPUTS["activity"], frozen.edges)
    b = t07.predicted(frozen.holders, new, NAMES, frozen.edges)
    assert found["p_b"].to_list() == [a if p is None else p for a, p in zip(found["p_a"], b)] and b[3] is None


def test_a_cell_scores_b_over_a_and_a_over_the_training_rate() -> None:
    test = pl.DataFrame({"chain": ["sol"] * 4, "launch_id": ["A", "A", "B", "C"], "p_a": [0.5, 0.5, 0.2, 0.4],
                         "p_b": [0.9, 0.6, 0.1, 0.3], "y_turn_top": [1, 1, 0, 0],
                         "null_holders": [True, False, True, False]})
    found = t16.cell(test, 0.3, 3)
    bs = [sum((p - y) ** 2 for p, y in zip(ps, [1, 1, 0, 0])) for ps in (test["p_a"], test["p_b"], [0.3] * 4)]
    assert found.s == pytest.approx(1 - bs[1] / bs[0]) and found.skill_a == pytest.approx(1 - bs[0] / bs[2])
    rel = [scoring.reliability(test[p].to_list(), [1, 1, 0, 0]).rel for p in ("p_a", "p_b")]  # type: ignore[union-attr]
    assert [found.rel_a, found.rel_b] == rel and (found.null_holders, found.equal_labels) == (2, 0)
    assert t16.cell(test, 0.3, 4) == t15.Cell(None, None, None, None, 2, 0)


def test_the_grid_is_creation_week_by_the_new_launches_own_groups() -> None:
    frozen = t16.freeze(noisy(400, 20), 0, 10, 1_000)
    new = noisy(120, 12, 2).with_columns(of_high=pl.Series([0.8 if i % 12 < 8 else 0.79 for i in range(120)]))
    launches = launches_of(12)
    found = t16.run(frozen, new, launches, FIRST, 2, 1)
    assert list(found) == [NEW, HIGH] and NEW == "BSS_turn_top_new" and HIGH == "BSS_turn_top_high"
    keys = split.launch_groups(launches, 2)
    read = t16.predictions(frozen, new)
    for (week, group), value in found[NEW].grid[NEW].items():
        ids = [f"L{i}" for i in range(12) if i % 2 == week and keys[f"sol:L{i}"] == group]
        assert value == t16.cell(read.filter(pl.col("launch_id").is_in(ids)), frozen.rate, 1)
    assert (found[NEW].folds, found[NEW].groups, found[NEW].scored.height) == (2, 2, 120)
    assert found[HIGH].scored.height == 80 and set(found[HIGH].scored["of_high"]) == {0.8}


def test_a_cell_under_the_floor_is_not_scored_and_its_week_not_counted() -> None:
    frozen = t16.freeze(noisy(400, 20), 0, 10, 1_000)
    launches = launches_of(30).with_columns(created=pl.Series([FIRST + 604_799] * 29 + [FIRST + 604_800]))
    new = noisy(300, 30, 2).with_columns(of_high=pl.lit(0.0))
    found = t16.run(frozen, new, launches, FIRST, 1)  # the floor not given: TKH-21's 10
    assert found[NEW].grid[NEW][(1, 0)].s is None and found[NEW].grid[NEW][(0, 0)].s is not None
    assert found[NEW].folds == 1 and scoring.launches_in(found[NEW].scored) == 29
    assert found[HIGH].grid[HIGH] == {} and found[HIGH].scored.height == 0 and found[HIGH].folds == 0
    n = t16.numbers(found[HIGH], HIGH)
    assert n == t15.Numbers(None, None, None, 0, 0, 0, 0, 0) and t16.reading(n) == "undecided"


def test_a_cell_of_an_unknown_launch_is_kept_unplaced() -> None:
    found = t16.placed(rows(3, 3), launches_of(2), FIRST, 1)
    assert found["week"].to_list() == [0, 1, None] and found["group"].to_list() == [0, 0, None]


def test_the_numbers_are_the_grids() -> None:
    cells = {(w, g): t15.Cell(0.1 * g + 0.01 * (w - 1), 0.5, 0.1, 0.2, 0, 0) for w in (0, 1, 2) for g in (0, 1)}
    found = t16.numbers(t15.Run({NEW: cells}, rows(10, 4, {"y_turn_top": [0, 1, 0, 1] + [0] * 6}), 3, 2), NEW)
    assert found.s == pytest.approx(0.05) and found.s_folds == pytest.approx(0.05)
    assert found.s_sd == pytest.approx(0.1 / 2 ** 0.5)
    assert (found.groups, found.above, found.folds, found.launches, found.positive) == (2, 1, 3, 4, 2)


GOOD = t15.Numbers(0.02, 0.019, 0.001, 5, 4, 4, 700, 100)


@pytest.mark.parametrize(("change", "want"), [
    ({}, "confirmed"), ({"launches": 699}, "undecided"), ({"positive": 99}, "undecided"), ({"folds": 3}, "undecided"),
    ({"groups": 4}, "undecided"), ({"s": None}, "undecided"), ({"s_sd": None}, "undecided"),
    ({"s_folds": None}, "undecided"), ({"s": 0.0199}, "not confirmed"), ({"s_sd": 0.02}, "not confirmed"),
    ({"above": 3}, "not confirmed"), ({"s_folds": 0.0}, "not confirmed"), ({"s": -0.5}, "not confirmed")])
def test_the_reading_at_each_of_its_edges(change: dict, want: str) -> None:
    assert t16.reading(GOOD._replace(**change)) == want


def old_sample() -> tuple[pl.DataFrame, pl.DataFrame]:
    """160 launches, one a day; four live cells each, with (a)'s inputs and the turns only."""
    launches = pl.DataFrame({"chain": ["sol"] * 160, "launch_id": [f"L{i}" for i in range(160)],
                             "created": [i * DAY for i in range(160)]})
    draw = np.random.default_rng(3).standard_normal((640, 5))
    cells = pl.DataFrame({"chain": ["sol"] * 640, "launch_id": [f"L{i // 4}" for i in range(640)],
                          "t": [i // 4 * DAY + i % 4 for i in range(640)],
                          **{n: draw[:, i].tolist() for i, n in enumerate(t15.ACTIVITY)},
                          "y_turn_top": [int(i % 3 == 0) for i in range(640)], "y_turn_bot": [0] * 640})
    return cells, launches


def test_the_draw_names_each_copy_and_takes_only_later_launches_with_a_row() -> None:
    cells, launches = old_sample()
    cells = cells.filter(pl.col("launch_id") != "L155")
    held, made = t16_probe.drawn(cells, launches, 150 * DAY, 90, 1)
    assert made.height == 90 == made["launch_id"].n_unique() and held.height == 360
    assert set(made.columns) == set(launches.columns)
    mixed = t16_probe.drawn(cells.reverse(), launches.reverse(), 150 * DAY, 90, 1)
    assert mixed[0].equals(held) and mixed[1].equals(made)  # a seed's draw does not turn on the rows' order
    assert set(held["launch_id"]) == set(made["launch_id"])
    source = {name.split("#")[0] for name in made["launch_id"]}
    assert source == {f"L{i}" for i in range(150, 160) if i != 155}
    assert held.equals(held.sort("launch_id", "t"))
    joined = held.join(made, on=["chain", "launch_id"]).sort("launch_id", "t")
    assert (joined["t"] - joined["created"]).to_list() == [0, 1, 2, 3] * 90
    assert not made.equals(t16_probe.drawn(cells, launches, 150 * DAY, 90, 2)[1])


def test_the_probe_freezes_before_the_cut_and_reads_after_it(monkeypatch: pytest.MonkeyPatch) -> None:
    cells, launches = old_sample()
    seen: list = []
    real = t16.freeze
    monkeypatch.setattr(t16, "freeze", lambda *a: seen.append(a) or real(*a))
    arms, read = [], []
    stand_ins, run = t15_probe.stand_ins, t16.run
    monkeypatch.setattr(t15_probe, "stand_ins", lambda *a: arms.append(a[1:]) or stand_ins(*a))
    monkeypatch.setattr(t16, "run", lambda *a: read.append(a) or run(*a))
    quiet = t16_probe.one(cells, launches, DAY, None, 200, 0)
    loud = t16_probe.one(cells, launches, DAY, 0.1, 200, 0)
    assert quiet["s"] < 0.02 < 0.5 < loud["s"] and quiet["reading"] == loud["reading"] == "undecided"
    assert arms == [("absent", 0, 0.0), ("BSS_turn_top", 0, 0.1)]
    assert len(read[0]) == 4 and read[0][3] == 148 * DAY and set(read[0][1]["of_high"]) == {1.0}
    given, first, horizon, until = seen[0]
    assert (first, horizon, until) == (0, DAY, 148 * DAY) and given["t"].max() < 147 * DAY and given.height == 588
    assert loud["launches"] == 200 and loud["folds"] == 2  # days 148 to 159: two creation weeks


def test_the_probe_counts_each_reading_over_the_seeds(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list = []

    def one(rows: str, launches: str, horizon: int, sd: float | None, size: int, seed: int) -> dict:
        asked.append((rows, launches, horizon, sd, size, seed))
        return {"s": float(seed), "reading": "confirmed" if seed else "undecided"}

    monkeypatch.setattr(t16_probe, "one", one)
    found = t16_probe.probe("r", "l", DAY, (0, 1, 2))  # type: ignore[arg-type]
    assert found[1] == {"size": 700, "sd": 2.0, "mean_s": 1.0, "confirmed": 2, "not confirmed": 0, "undecided": 1}
    assert [(f["size"], f["sd"]) for f in found] == [(n, sd) for n in (700, 1400) for sd in (None, 2.0, 1.75, 1.5)]
    assert asked[0] == ("r", "l", DAY, None, 700, 0) and len(asked) == 24
    assert [a[3] for a in asked[:12]] == [sd for sd in (None, 2.0, 1.75, 1.5) for _ in range(3)]
    assert t16_probe.SEEDS == tuple(range(40)) and t16_probe.PLANTED in t15_probe.TARGETS
