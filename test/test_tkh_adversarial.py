"""TKH-26: the token harness's adversarial tests, each red on its break and green on the honest input, on the
synthetic token market (TKH-25). Item 8 is test/test_tkh_mirror.py (TKH-27), item 13 test/test_tkh_targets.py. The
bands left to measurement were measured on this market at TODO 9.6, written beside each test; slow tests are `slow`."""
import functools
import hashlib
from collections.abc import Callable

import numpy as np
import polars as pl
import pytest

from neonrain.harness.dispersion import Dispersion, dispersion
from neonrain.harness.market import LayoutRefused, StampRefused
from neonrain.tokenharness import price as px
from neonrain.tokenharness import scoring, split
from neonrain.tokenharness import synthetic as sy
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket, check_token_market, check_token_stamps, strictly_earlier
from neonrain.tokenharness.scoring import Climatology, Forecast, Frames
from tkh_frames import market as hand_market
from tkh_frames import swap

DAY = sy.DAY
TARGET = tg.TargetConfig(H=21_600, w=0.1, grid_step=3_600)  # six hours; J = 49
SMALL = sy.TokenMarketConfig(launches=60, actors=80, span=12 * DAY, age=2 * DAY, participants=(8, 16),
                             patience=(TARGET.H / 2, 1.0))  # 8.6 launches an actor
J = tg.last_bin(TARGET)
SPANS = {"design": 2 * DAY, "min_train": 2 * DAY, "step": 2 * DAY}
CELL = ["chain", "launch_id", "t"]
HOLDER = [*CELL, "holder_id"]
KEY = pl.format("{}:{}", "chain", "launch_id")
Labelled = tuple[TokenMarket, tg.Labels, sy.Truth]
Fit = Callable[[Frames, Frames], dict[str, float | None]]


@functools.cache
def small(seed: int, pi_stable: float = 0.5) -> Labelled:
    market, truth = sy.build(sy.TokenMarketConfig(**{**SMALL.__dict__, "pi_stable": pi_stable}), seed)
    return market, tg.labels(market, TARGET), truth


@functools.cache
def golden() -> Labelled:
    market, truth = sy.build(sy.TokenMarketConfig(), sy.GOLDENS_SEED)
    return market, tg.labels(market), truth


def answer(test: Frames, clim: Climatology, p_top: list[float] | None = None,
           p_sell: list[float] | None = None) -> Frames:
    """The frames a model hands (TKH-16): the climatology for every part, but p_top_now or p_sell when given (in
    key order)."""
    n, m, vector = test.cells.height, test.holders.height, pl.List(pl.Float64)
    cells = test.cells.sort(CELL).select(CELL).with_columns(
        pl.Series("p_top_now", p_top or [clim.p_top] * n, pl.Float64), pl.lit(clim.p_bot).alias("p_bot_now"),
        pl.Series("top_dist", [clim.top] * n, vector), pl.Series("bot_dist", [clim.bot] * n, vector),
        pl.Series("sell_top", [clim.sell_top] * n, vector), pl.Series("sell_bot", [clim.sell_bot] * n, vector))
    holders = test.holders.sort(HOLDER).select(HOLDER).with_columns(
        pl.Series("p_sell", p_sell or [clim.p_sell] * m, pl.Float64))
    return Frames(cells, holders)


def grid(labelled: Labelled, fit: Fit, groups: int, spans: dict | None = None) -> dict[tuple[int, int], dict]:
    """`fit(train, test)` on every (fold, group) cell of the grid (TKH-13, TKH-14): its metrics by cell."""
    market, labels, _ = labelled
    keys = split.launch_groups(market.launches, groups)
    found = {}
    for fold in split.folds(split.first_created(market.launches), split.last_observed(market.launches), TARGET.H,
                            **(SPANS if spans is None else spans)):
        for group in range(groups):
            train, test = zip(*(split.cell(f, fold, TARGET.H, keys, group) for f in (labels.cells, labels.holders)))
            found[(fold.number, group)] = fit(Frames(*train), Frames(*test))
    return found


def spread(cells: dict[tuple[int, int], dict[str, float | None]], metric: str) -> Dispersion:
    return dispersion({cell: values[metric] for cell, values in cells.items()})


# --- 1. Today's valuation (TKH-05, TKH-15) ---------------------------------------------------------------------

def inputs(cells: pl.DataFrame, stamp: pl.Expr, start: pl.Expr) -> pl.DataFrame:
    """One input, a comparable's market capitalization, stamped (time, null, null: another launch's data)."""
    return cells.select(CELL).with_columns(pl.lit(1.0).alias("cap"), stamp.alias("cap_stamp_time"),
                                           pl.lit(None, pl.Int64).alias("cap_stamp_height"),
                                           pl.lit(None, pl.Int64).alias("cap_stamp_index"), start.alias("cap_stamp_from"))


def test_todays_valuation_and_a_position_before_the_lookback_are_refused() -> None:
    market, labels, _ = small(0)
    t, lookback = pl.col("t"), 15_811_200
    check_token_stamps(inputs(labels.cells, t, t - lookback))  # honest: as of t, reading back L at most
    with pytest.raises(StampRefused, match="is not strictly earlier"):
        check_token_stamps(inputs(labels.cells, pl.lit(market.observed_until, pl.Int64), t - lookback))
    with pytest.raises(StampRefused, match="is before the lookback"):
        check_token_stamps(inputs(labels.cells, t, t - lookback - 1))


# --- 2. The dead removed (F-17) ----------------------------------------------------------------------------------

BOTTOM_RISE = 0.05  # TKH-26.2, carried from HAR-10; measured 0.064 (0.656 → 0.720, 21 of 40 launches removed)
RANDOM_MOVE = 0.02  # the mean absolute move over 20 removals at random; measured 0.0198 (max 0.044): at the edge


def test_a_universe_without_its_dead_and_rugged_launches_shows_fewer_bottoms_passed() -> None:
    market, labels, _ = golden()
    keys = market.launches.select(KEY.alias("k"), "end_kind")
    gone = keys.filter(pl.col("end_kind") != "alive")["k"].to_list()
    kept = [f.filter(~KEY.is_in(gone)) for f in market[:4]]
    biased = tg.labels(TokenMarket(*kept, market.labels, market.quote_usd, int(kept[0]["observed_until"].max())))
    rate = float(labels.cells["y_bot"].mean())  # type: ignore[arg-type]
    assert float(biased.cells["y_bot"].mean()) - rate >= BOTTOM_RISE  # type: ignore[arg-type]
    assert biased.counts["died_in_window"] == 0 < labels.counts["died_in_window"]  # the alarm
    moves = []
    for draw in range(20):  # one draw alone can move it by 0.05 when it takes several rugs at once
        random = np.random.default_rng(draw).choice(sorted(keys["k"]), size=len(gone), replace=False).tolist()
        moves.append(abs(float(labels.cells.filter(~KEY.is_in(random))["y_bot"].mean()) - rate))  # type: ignore[arg-type]
    assert float(np.mean(moves)) < RANDOM_MOVE


# --- 3. A label across the embargo (TKH-13, TKH-15) --------------------------------------------------------------

def crossing(cells: pl.DataFrame, fold: split.Fold, horizon: int) -> int:
    """By brute force over integer seconds: training cells whose window (t, t + H] reaches b, or that start before a."""
    found = 0
    for t in cells["t"].to_list():
        window = np.arange(t + 1, t + horizon + 1)
        found += bool((window >= fold.train_end).any()) or t < fold.train_start
    return found


def test_a_label_across_the_embargo_is_caught_and_the_purged_grid_is_clean() -> None:
    market, labels, _ = small(0)
    first, last = split.first_created(market.launches), split.last_observed(market.launches)
    folds = split.folds(first, last, TARGET.H, **SPANS)
    unpurged = [labels.cells.filter((pl.col("t") >= f.train_start) & (pl.col("t") < f.train_end)) for f in folds]
    assert sum(crossing(rows, f, TARGET.H) for rows, f in zip(unpurged, folds)) > 0
    assert all(crossing(split.training(labels.cells, f, TARGET.H), f, TARGET.H) == 0 for f in folds)
    with pytest.raises(ValueError, match="embargo"):
        split.folds(first, last, TARGET.H, embargo=TARGET.H - 1, **SPANS)
    split.check_fit(folds[0].train_end - 1, None, folds[0], 0)
    with pytest.raises(StampRefused, match="fit stamp"):
        split.check_fit(folds[0].train_end, None, folds[0], 0)


# --- 4. A launch memorizer (HAR-08, R-014) -----------------------------------------------------------------------

MEMORIZER_SEEDS = range(6)  # measured: flagged on 4 of 6 with 3 buckets (2 with 10, 3 with 20 or 40: noise)
BUCKETS = 3  # its held-out BSS is −0.13 to −0.40; its group sd 1.35× to 4× the age stand-in's (BSS 0.45 to 0.53)


def memorizer(train: Frames, test: Frames) -> dict[str, float | None]:
    """Launch key → its training mean of y_top; an unseen launch gets its hash bucket's mean of those means."""
    clim = scoring.climatology(train, J)
    table = dict(train.cells.group_by(KEY.alias("k")).agg(pl.col("y_top").mean()).iter_rows())
    bucket = {k: int(hashlib.sha256(k.encode()).hexdigest(), 16) % BUCKETS for k in sy_keys(train, test)}
    means = {b: [v for k, v in table.items() if bucket[k] == b] for b in range(BUCKETS)}
    shared = {b: float(np.mean(v)) if v else clim.p_top for b, v in means.items()}
    keys = test.cells.sort(CELL).select(KEY).to_series().to_list()
    p_top = [min(max(table.get(k, shared[bucket[k]]), 0.0), 1.0) for k in keys]
    return scoring.scores(test, answer(test, clim, p_top), train, J, min_launches=2)


def sy_keys(train: Frames, test: Frames) -> set[str]:
    return set(pl.concat([train.cells.select(KEY), test.cells.select(KEY)]).to_series().to_list())


AGES = [3600, 3 * 3600, 6 * 3600, 12 * 3600, DAY]


def by_age(train: Frames, test: Frames) -> dict[str, float | None]:
    """The honest pooled stand-in: the training rate of y_top by the cell's age since creation, pooled."""
    clim = scoring.climatology(train, J)
    age = pl.sum_horizontal(*((pl.col("t") - pl.col("created") >= a).cast(pl.Int64) for a in AGES)).alias("age")
    rates = dict(train.cells.group_by(age).agg(pl.col("y_top").mean()).iter_rows())
    ages = test.cells.sort(CELL).select(age).to_series().to_list()
    return scoring.scores(test, answer(test, clim, [rates.get(a, clim.p_top) for a in ages]), train, J, 2)


@pytest.mark.slow
def test_a_launch_memorizer_shows_the_group_signature_and_the_pooled_stand_in_does_not() -> None:
    flagged = 0
    for seed in MEMORIZER_SEEDS:
        memorized = spread(grid(small(seed), memorizer, split.GROUPS), "BSS_top_now")
        honest = spread(grid(small(seed), by_age, split.GROUPS), "BSS_top_now")
        assert honest.groups is not None and honest.groups.mean > 0 and not honest.fits_names
        assert memorized.groups is not None and memorized.groups.sd > 1.2 * honest.groups.sd  # type: ignore[operator]
        flagged += memorized.fits_names
    assert flagged >= len(MEMORIZER_SEEDS) / 2


# --- 6. No skill (T-06) ------------------------------------------------------------------------------------------

# Measured (fold-axis means over 100 seeds, mean ± SE): BSS top −0.031 ± 0.005, bot −0.034 ± 0.005; LSS top
# −0.140 ± 0.004, bot −0.083 ± 0.003; RPSS top −0.672 ± 0.016, bot −0.205 ± 0.010. Against 0.5 or uniform: BSS bot
# +0.029 ± 0.007 (the weakest), the rest +0.31 to +0.90. The band is the document's: at most two SE above 0.
T06_SEEDS = range(100)
T06_SPANS = {"design": 3 * DAY, "min_train": 3 * DAY, "step": 2 * DAY}  # a 2-day first fold can train on one launch
T06 = ("BSS_top_now", "BSS_bot_now", "LSS_top_dist", "LSS_bot_dist", "RPSS_top_dist", "RPSS_bot_dist")


def half_climatology(seed: int) -> Fit:
    """Climatology fitted on a seeded random half of each cell's training launches; its skill against TKH-17's
    climatology, and (broken_) against 0.5 and a uniform vector."""
    def fit(train: Frames, test: Frames) -> dict[str, float | None]:
        launches = sorted(train.cells.select(KEY).to_series().unique())
        rng = np.random.default_rng([seed, train.cells.height, test.cells.height])
        half = rng.choice(launches, size=len(launches) // 2, replace=False).tolist()
        model = answer(test, scoring.climatology(Frames(*(f.filter(KEY.is_in(half)) for f in train)), J))
        honest = scoring.scores(test, model, train, J, min_launches=3)
        n, uniform = test.cells.height, [1 / (J + 1)] * (J + 1)
        naive = Forecast([0.5] * n, [0.5] * n, [uniform] * n, [uniform] * n, [], [], [0.5] * test.holders.height)
        own, against = scoring.raw_scores(test, scoring.model_forecast(model)), scoring.raw_scores(test, naive)
        broken = {f"broken_{m}": scoring.skill(own[scoring.SKILL_OF[m]], against[scoring.SKILL_OF[m]]) for m in T06}
        return honest | {m: v if honest[m[7:]] is not None else None for m, v in broken.items()}
    return fit


@pytest.mark.slow
def test_a_no_skill_forecaster_shows_no_skill_against_climatology_and_skill_against_a_constant() -> None:
    means: dict[str, list[float]] = {}
    for seed in T06_SEEDS:
        cells = grid(small(seed), half_climatology(seed), 2, spans=T06_SPANS)
        for metric in [*T06, *(f"broken_{m}" for m in T06)]:
            folds = spread(cells, metric).folds
            means.setdefault(metric, []).extend([] if folds is None else [folds.mean])
    for metric in T06:
        honest, broken = np.array(means[metric]), np.array(means[f"broken_{metric}"])
        assert honest.mean() <= 2 * honest.std(ddof=1) / np.sqrt(len(honest)), metric
        assert broken.mean() > 2 * broken.std(ddof=1) / np.sqrt(len(broken)), metric  # red on the wrong reference


# --- 9. Chain shapes (R-042) -------------------------------------------------------------------------------------

def test_chain_shapes_are_ordered_by_key_and_a_falling_time_or_another_chains_second_is_refused() -> None:
    market, _, truth = small(0)
    fast = market.swaps.filter(pl.col("chain") == "fast").sort("height", "index")
    assert fast["time"].is_sorted() and fast.select("time").is_duplicated().any()  # same-second events, by key
    assert golden()[2].corrected["fast"] > 0 and truth.corrected["slow"] == 0  # missing and backward, counted
    broken = fast.with_columns(pl.when(pl.int_range(pl.len()) == 10).then(pl.col("time") + DAY)
                               .otherwise(pl.col("time")).alias("time"))
    swaps = pl.concat([broken, market.swaps.filter(pl.col("chain") != "fast")])
    with pytest.raises(LayoutRefused, match="time decreases as the key increases"):
        check_token_market(market._replace(swaps=swaps))
    assert strictly_earlier(500, ("fast", 9, 1), 500, ("fast", 9, 2))
    assert not strictly_earlier(500, ("slow", 1, 0), 500, ("fast", 9, 2))  # two chains' same second: no order


# --- 10. Migration -----------------------------------------------------------------------------------------------

def test_a_top_on_the_curve_and_a_top_in_the_pool_give_the_hand_computed_top() -> None:
    """Launch A peaks on its curve at 0.02 USD, B in its pool at 0.03; A's curve swap at 1.0 USD after the migration
    (its venue no longer active) moves no price. The cell is created + 60 = 1060, H = 3600."""
    venues = [(c, launch, f"{launch}{v}", kind, n, start, "SOL") for launch in ("A", "B")
              for c, v, kind, n, start in (("solana", "C", "curve", 0, 1000), ("solana", "P", "pool", 1, 1500))]
    rows = [(1050, 0, "h1", "buy", 10000.0, 1.0, "AC", "A"), (1100, 0, "h2", "buy", 10000.0, 2.0, "AC", "A"),
            (1600, 0, "h1", "sell", 10000.0, 1.5, "AP", "A"), (1700, 0, "h3", "buy", 1000.0, 10.0, "AC", "A"),
            (1050, 1, "h1", "buy", 10000.0, 1.0, "BC", "B"), (1600, 1, "h2", "buy", 10000.0, 1.2, "BP", "B"),
            (1700, 1, "h3", "buy", 10000.0, 3.0, "BP", "B")]
    made = hand_market([("solana", n, 1000, None, "alive", 5000) for n in ("A", "B")], venues,
                       [swap(*row) for row in rows], quote_usd=[("SOL", 0, 100.0)])
    check_token_market(made)
    cells = tg.labels(made, tg.TargetConfig(H=3600, grid_early=(60,), grid_step=100_000)).cells
    # P_t = 0.01 for both; U = 0.02 (A, curve) and 0.03 (B, pool): j* = ⌊ln 2 / ln 1.01⌋ = 69, ⌊ln 3 / ln 1.01⌋ = 110.
    assert cells["j_star"].to_list() == [69, 110] and cells["y_top"].to_list() == [0, 0]
    a = px.launches(made)[0]
    assert px.price_at(a, 1650) == px.price_at(a, 1700) == pytest.approx(0.015)  # the inactive curve's 1.0: no price


# --- 11. Dust (TKH-06) -------------------------------------------------------------------------------------------

def test_dust_prints_change_no_label_and_the_rule_removed_lowers_the_top_now_rate() -> None:
    market, labels, _ = small(0)
    clean = market._replace(swaps=market.swaps.filter(pl.col("quote_amount") != SMALL.dust[1]))
    honest = tg.labels(clean, TARGET)
    assert honest.cells.equals(labels.cells) and honest.holders.equals(labels.holders)
    assert tg.labels(market, TARGET._replace(q_min=0.0)).cells["y_top"].mean() < labels.cells["y_top"].mean()


# --- 12. Relabelled heights --------------------------------------------------------------------------------------

def climatology_scores(train: Frames, test: Frames) -> dict[str, float | None]:
    return scoring.scores(test, answer(test, scoring.climatology(train, J), [0.5] * test.cells.height), train, J, 2)


@pytest.mark.parametrize("height", [pl.col("height") * 7 + 1_000_003, pl.col("height") ** 2 + pl.col("height")])
def test_heights_relabelled_by_a_strictly_increasing_map_change_nothing(height: pl.Expr) -> None:
    market, labels, truth = small(0)
    moved = market._replace(swaps=market.swaps.with_columns(height.alias("height")),
                            transfers=market.transfers.with_columns(height.alias("height")))
    check_token_market(moved)
    again = tg.labels(moved, TARGET)
    assert again.cells.equals(labels.cells) and again.holders.equals(labels.holders) and again.counts == labels.counts
    assert grid((moved, again, truth), climatology_scores, 2) == grid(small(0), climatology_scores, 2)
