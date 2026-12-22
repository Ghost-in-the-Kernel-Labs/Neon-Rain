"""T-15's rows, targets, models and reading (scripts/checks/t15.py, R-066), on hand-made launches. No real data."""
import numpy as np
import polars as pl
import pytest

from neonrain.tokenharness import scoring
from neonrain.tokenharness.market import SWAPS, TokenMarket
from scripts.checks import t07, t15
from test_t08_real import CREATED, UNTIL, frames, quote

KEYS = {"chain": pl.String, "launch_id": pl.String, "t": pl.Int64}
NAMES = t15.INPUTS["holders"]


@pytest.fixture(scope="module")
def market() -> TokenMarket:
    """L1: buys of 100 tokens at 1, 2 and 3 SOL (150 USD each) at 30, 60 and 4,000 s; L2: one at 30 s."""
    plain = frames()
    made = [("L1", 30, 1.0), ("L1", 60, 2.0), ("L1", 4_000, 3.0), ("L2", 30, 1.0)]
    rows = [("sol", ln, CREATED + s, CREATED + s, 0, f"h{s}", "buy", 100.0, 100.0 * p, f"{ln}-curve") for ln, s, p in made]
    launches = plain.launches.with_columns(end=pl.lit(None, pl.Int64), end_kind=pl.lit("alive"))
    return TokenMarket(launches, plain.venues, pl.DataFrame(rows, schema=SWAPS, orient="row"),
                       plain.transfers.clear(), plain.labels, quote(), UNTIL)


def at(seconds: dict[str, list[int]]) -> pl.DataFrame:
    return pl.DataFrame([("sol", ln, CREATED + s) for ln, many in seconds.items() for s in many], schema=KEYS, orient="row")


# Worked by hand. L1 at 100 s: two prints, 100 × 150 + 100 × 300 = 45,000 USD, the last 40 s ago. At 3,630 s the print of
# 30 s is exactly an hour old and out, the one of 60 s in. At 4,000 s its own print counts, 0 s ago.
def test_activity_counts_the_prints_of_the_last_hour(market: TokenMarket) -> None:
    found = t15.activity(market, at({"L1": [100, 3_630, 4_000], "L2": [3_629]}))
    assert found.columns == ["chain", "launch_id", "t", "momentum", "prints", "volume", "since", "age"]
    rows = {(ln, t - CREATED): rest for _, ln, t, _, *rest in found.iter_rows()}
    assert rows == {("L1", 100): [2.0, pytest.approx(45_000.0), 40.0, 100.0],
                    ("L1", 3_630): [1.0, pytest.approx(30_000.0), 3_570.0, 3_630.0],
                    ("L1", 4_000): [1.0, pytest.approx(45_000.0), 0.0, 4_000.0],
                    ("L2", 3_629): [1.0, pytest.approx(15_000.0), 3_599.0, 3_629.0]}
    assert found.dtypes == [pl.String, pl.String, pl.Int64] + [pl.Float64] * 5
    assert found["momentum"].to_list() == pytest.approx([np.log(2), np.log(2), np.log(1.5), 0.0])


def test_a_launch_with_no_cell_asked_for_has_no_row(market: TokenMarket) -> None:
    assert t15.activity(market, at({"L1": [100]}))["launch_id"].to_list() == ["L1"]


def test_a_cell_with_no_print_in_the_hour_is_not_live(market: TokenMarket) -> None:
    assert t15.LIVE == 3_600
    assert t15.activity(market, at({"L1": [10, 3_660, 7_600], "L2": [3_630]})).height == 0  # each print an hour old


def test_a_turn_is_one_label_without_the_other_and_a_flat_price_is_neither() -> None:
    cells = at({"L": [0, 1, 2, 3]}).with_columns(y_top=pl.Series([1, 1, 0, 0]), y_bot=pl.Series([1, 0, 1, 0]))
    found = t15.turns(cells)
    assert found["y_turn_top"].to_list() == [0, 1, 0, 0] and found["y_turn_bot"].to_list() == [0, 0, 1, 0]


def test_the_live_rows_carry_the_turns_in_key_order_and_refuse_a_null() -> None:
    keys = at({"B": [1], "A": [2, 1]})
    cells = keys.with_columns(y_top=pl.Series([1, 0, 1]), y_bot=pl.Series([0, 1, 1]))
    live = keys.filter(pl.col("t") > CREATED).head(3).with_columns([pl.lit(1.0).alias(n) for n in t15.ACTIVITY])
    found = t15.live_rows(cells, live.head(2))
    assert found.select("launch_id", "y_turn_top", "y_turn_bot").rows() == [("A", 0, 1), ("B", 1, 0)]
    with pytest.raises(ValueError, match=r"T-15: null \['momentum'\] on a live cell"):
        t15.live_rows(cells, live.with_columns(momentum=pl.lit(None, pl.Float64)))
    with pytest.raises(ValueError, match="y_turn_top"):
        t15.live_rows(cells.head(1), live)


def rows(n: int, launches: int, changes: dict | None = None) -> pl.DataFrame:
    """n cells over `launches` launches, every input cycling over five values, turn top 1 on the upper two."""
    base = {"chain": ["sol"] * n, "launch_id": [f"L{i % launches}" for i in range(n)], "t": list(range(n)),
            "y_turn_top": [int(i % 5 >= 3) for i in range(n)], "y_turn_bot": [int(i % 5 == 0) for i in range(n)],
            **{name: [float(i % 5) for i in range(n)] for name in NAMES}}
    return pl.DataFrame({**base, **(changes or {})})


EDGES = {name: [0.5, 1.5, 2.5, 3.5] for name in NAMES}


def test_the_edges_are_quintiles_of_every_input_and_need_a_hundred_cells() -> None:
    many = rows(101, 3, {"new_money": [None] + [float(i) for i in range(100)]})
    found = t15.edges_of(many, 0, 101)
    assert list(found) == NAMES and found["new_money"] == pytest.approx([19.8, 39.6, 59.4, 79.2])
    with pytest.raises(ValueError, match="T-15: new_money has 99 design-slice cells, fewer than 100"):
        t15.edges_of(many, 0, 100)


def by_hand(train: pl.DataFrame, test: pl.DataFrame, model: str) -> list[float]:
    names = t15.INPUTS[model]
    beta = t07.fit(t07.indicators(train, names, EDGES), train["y_turn_top"].to_numpy().astype(float))
    return t07.predicted(beta, test, names, EDGES)


def test_the_statistic_is_bs_of_b_over_bs_of_a_on_the_same_cells() -> None:
    noisy = [float((i * i) % 5) for i in range(60)]
    train = rows(60, 6, dict.fromkeys(t15.ACTIVITY, noisy))
    test = train.head(23)
    y = test["y_turn_top"].to_list()
    a, b = by_hand(train, test, "activity"), by_hand(train, test, "holders")
    found = t15.grid_cell(train, test, EDGES, "y_turn_top", 6)
    bs = [sum((p - v) ** 2 for p, v in zip(probs, y)) for probs in (a, b, [0.4] * 23)]
    assert found.s == pytest.approx(1 - bs[1] / bs[0]) and found.s > 0
    assert found.skill_a == pytest.approx(1 - bs[0] / bs[2])
    assert found.rel_a == pytest.approx(scoring.reliability(a, y).rel)  # type: ignore[union-attr]
    assert found.rel_b == pytest.approx(scoring.reliability(b, y).rel)  # type: ignore[union-attr]
    assert (found.null_holders, found.equal_labels) == (0, 0)
    beside = train.with_columns(other=pl.lit(None, pl.Float64))  # a null in no input leaves no training cell out
    assert t15.grid_cell(beside, test, EDGES, "y_turn_top", 6) == found


def test_a_null_holder_input_takes_as_probability_and_its_training_cells_are_left_out_of_both() -> None:
    noisy = [float((i * i) % 5) for i in range(60)]
    train = rows(60, 6, {**dict.fromkeys(t15.ACTIVITY, noisy), "new_money": [None] * 7 + [float(i % 5) for i in range(7, 60)]})
    test = train.head(20)
    kept = train.drop_nulls()
    a, given = by_hand(kept, test, "activity"), by_hand(kept, test, "holders")
    b, y = [*a[:7], *given[7:]], test["y_turn_top"].to_list()
    assert given[:7] == [None] * 7
    found = t15.grid_cell(train, test, EDGES, "y_turn_top", 2)
    assert found.null_holders == 7
    assert found.s == pytest.approx(1 - scoring.brier(b, y) / scoring.brier(a, y))  # type: ignore[operator]


@pytest.mark.parametrize("changes", [{"y_turn_top": [1] * 9 + [0] * 21, "new_money": [None] * 9 + [1.0] * 21},
                                     {"y_turn_top": [1] * 9 + [0] * 21, "new_money": [None] * 30}])
def test_equal_training_labels_give_the_whole_training_rate_in_both(changes: dict) -> None:
    train = rows(30, 3, changes)  # the kept labels are all 0, or there is none; the rate over all 30 is 0.3
    found = t15.grid_cell(train, train, EDGES, "y_turn_top", 2)
    assert (found.s, found.skill_a, found.null_holders, found.equal_labels) == (0.0, 0.0, 0, 1)
    assert found.rel_a == found.rel_b == pytest.approx(0.0)


def test_a_cell_under_the_launch_floor_is_undefined() -> None:
    train = rows(60, 6, dict.fromkeys(t15.ACTIVITY, [float((i * i) % 5) for i in range(60)]))
    assert t15.grid_cell(train, train.head(5), EDGES, "y_turn_top", 6) == (None, None, None, None, 0, 0)
    assert t15.grid_cell(train, train.head(5), EDGES, "y_turn_top", 5).s is not None


DAY = 86_400
SPANS = {"design": 10 * DAY, "min_train": 10 * DAY, "step": 2 * DAY}


def universe(per_day: int = 12, days: int = 20) -> tuple[pl.DataFrame, pl.DataFrame]:
    """`per_day` launches a day, one live cell each an hour after its creation: the launches and the rows."""
    n = per_day * days
    launches = pl.DataFrame({"chain": ["sol"] * n, "launch_id": [f"L{k:03d}" for k in range(n)],
                             "created": [k // per_day * DAY for k in range(n)]}).with_columns(
                                 observed_until=pl.col("created") + DAY)
    noise = np.random.default_rng(0).standard_normal((n, len(NAMES)))
    inputs = {name: noise[:, i] for i, name in enumerate(NAMES)}
    label = [k % 3 == 0 for k in range(n)]
    held = launches.select("chain", "launch_id", t=pl.col("created") + 3_600).with_columns(
        y_turn_top=pl.Series(label, dtype=pl.Int64), y_turn_bot=pl.Series([k % 4 == 1 for k in range(n)], dtype=pl.Int64),
        **{name: pl.Series(v) for name, v in inputs.items()})
    return launches, held.with_columns(supply_in_profit=pl.col("y_turn_top") * 4.0 + pl.col("supply_in_profit"))


@pytest.fixture(scope="module")
def ran() -> tuple[pl.DataFrame, t15.Run]:
    launches, held = universe()
    return held, t15.run(held, launches, DAY, SPANS, groups=2, floor=2)


def test_the_run_fills_the_grid_and_reads_a_planted_input(ran: tuple[pl.DataFrame, t15.Run]) -> None:
    held, found = ran
    assert list(found.grid) == ["BSS_turn_top", "BSS_turn_bot"] and found.groups == 2 and found.folds >= 3
    for cells in found.grid.values():
        assert set(cells) == {(f, g) for f in range(found.folds) for g in (0, 1)}
    top, bot = t15.numbers(found, "BSS_turn_top"), t15.numbers(found, "BSS_turn_bot")
    assert top.s is not None and top.s > 0.3 and bot.s is not None and bot.s < 0.05
    assert found.scored.select(scoring.CELL_KEY).is_unique().all() and 0 < found.scored.height < held.height
    folds = t15.split.folds(0, 20 * DAY, DAY, **SPANS)
    assert found.scored.height == sum(t15.split.testing(held, fold).height for fold in folds)  # both groups of each
    assert top.launches == found.scored.height  # one cell a launch
    assert top.positive == found.scored["y_turn_top"].sum() and bot.positive == found.scored["y_turn_bot"].sum()


def test_a_cell_at_the_floor_is_scored() -> None:
    launches, held = universe()
    keys = t15.split.launch_groups(launches, 2)
    fold = t15.split.folds(0, 20 * DAY, DAY, **SPANS)[0]
    sizes = [t15.split.cell(held, fold, DAY, keys, g)[1].height for g in (0, 1)]
    found = t15.run(held, launches, DAY, SPANS, groups=2, floor=max(sizes))
    at_floor = held.join(t15.split.cell(held, fold, DAY, keys, sizes.index(max(sizes)))[1], on=scoring.CELL_KEY, how="semi")
    assert found.scored.join(at_floor, on=scoring.CELL_KEY, how="semi").height == max(sizes)


def test_a_run_under_the_floor_scores_nothing() -> None:
    launches, held = universe()
    found = t15.run(held, launches, DAY, SPANS, groups=2, floor=1_000)
    assert found.scored.height == 0 and t15.numbers(found, "BSS_turn_top")[:5] == (None, None, None, 0, 0)


# Two folds by three groups: group 0 has 0.1 and 0.3, group 1 one defined cell at −0.2, group 2 none.
def test_the_numbers_are_over_the_groups_means() -> None:
    values = {(0, 0): 0.1, (1, 0): 0.3, (0, 1): -0.2, (1, 1): None, (0, 2): None, (1, 2): None}
    cells = {k: t15.Cell(v, None, None, None, 0, 0) for k, v in values.items()}
    found = t15.Run({"BSS_turn_top": cells}, rows(10, 5), 2, 3)
    assert t15.group_means(found, "BSS_turn_top") == {0: pytest.approx(0.2), 1: -0.2}
    n = t15.numbers(found, "BSS_turn_top")
    assert n.s == pytest.approx(0.0) and n.s_sd == pytest.approx(0.4 / 2**0.5)
    assert n.s_folds == pytest.approx((-0.05 + 0.3) / 2) and (n.groups, n.above, n.folds, n.launches) == (2, 1, 2, 5)
    assert n.positive == 2  # launches 3 and 4 hold every 1
    level = t15.Run({"BSS_turn_top": {(0, 0): cells[(0, 0)], (0, 1): cells[(0, 0)]._replace(s=0.0)}}, rows(10, 5), 1, 2)
    assert t15.numbers(level, "BSS_turn_top").above == 1  # a group at 0 is not above it


GOOD = t15.Numbers(0.02, 0.019, 0.001, 5, 4, 4, 80, 30)


@pytest.mark.parametrize("changes,expected", [
    ({}, "adds something"), ({"s": 0.0199}, "weak"), ({"s_folds": 0.0}, "weak"), ({"above": 3}, "weak"),
    ({"s_sd": 0.02}, "adds nothing"), ({"s": 0.0, "s_sd": -1.0}, "adds nothing"), ({"s": -0.1}, "adds nothing"),
    ({"folds": 3}, "undecided"), ({"groups": 4}, "undecided"), ({"launches": 79}, "undecided"),
    ({"positive": 29}, "undecided"), ({"s": None}, "undecided"), ({"s_sd": None}, "undecided"),
    ({"s_folds": None}, "undecided"), ({"s": -0.1, "positive": 29}, "undecided")])
def test_the_reading_is_t15s_words_in_their_order(changes: dict, expected: str) -> None:
    assert t15.reading(GOOD._replace(**changes)) == expected and expected in t15.READINGS
