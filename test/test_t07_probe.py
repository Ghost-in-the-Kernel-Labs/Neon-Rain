"""T-07's power probe (R-054 (2)): the reading of a seed (θ 0.02, one-sided "beyond its sd", the floors of 80
launches, 4 folds and every group), the rule per target on hand-made numbers (at most 2 of 10 absent seeds beyond
their sd; the planted mean above the absent mean; the power counted without the launch floor), the arms' inputs,
and the probe's refusal to run before the noise's sd is calibrated. No seed of the probe runs here."""
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from neonrain.actors.aggregates import FEATURES
from scripts.checks import t07_probe as tp
from scripts.checks.t07_probe import Seed

G = 5


def seed(s: float | None = 0.03, sd: float | None = 0.01, folds_mean: float | None = 0.01, groups: int = G,
         folds: int = 8, launches: int = 90) -> Seed:
    return Seed(s, sd, folds_mean, groups, folds, launches)


@pytest.mark.parametrize("given,read", [
    (seed(), "adds something"), (seed(s=0.02), "adds something"), (seed(s=0.019), "weak"),
    (seed(folds_mean=0.0), "weak"), (seed(s=0.0, sd=-1.0), "adds nothing"), (seed(sd=0.03), "adds nothing"),
    (seed(sd=None), "adds nothing"), (seed(launches=79), "undecided"), (seed(folds=3), "undecided"),
    (seed(groups=4), "undecided"), (seed(s=None), "undecided")])
def test_a_seeds_reading(given: Seed, read: str) -> None:
    assert tp.reading(given, G) == read


def test_the_launch_floor_is_dropped_for_the_power_count_and_nothing_else() -> None:
    assert tp.reading(seed(launches=10), G, launch_floor=0) == "adds something"
    assert tp.reading(seed(launches=10, folds=3), G, launch_floor=0) == "undecided"


def absent(beyond: int, undefined: int = 0) -> list[Seed]:
    """Ten absent seeds: `beyond` with S̄ > sd, `undefined` with S̄ > sd but only 3 folds, the rest a null."""
    return [seed(s=0.01, sd=0.005)] * beyond + [seed(s=0.01, sd=0.005, folds=3)] * undefined + \
        [seed(s=-0.02, sd=0.03)] * (10 - beyond - undefined)


def test_at_most_two_absent_seeds_beyond_their_sd() -> None:
    planted = [seed()] * 10
    assert tp.evaluate_target(planted, absent(2), G)["checks"]["A"]
    assert not tp.evaluate_target(planted, absent(3), G)["checks"]["A"]
    assert tp.evaluate_target(planted, absent(2, undefined=3), G)["checks"]["A"]  # an undefined seed is not beyond


def test_the_planted_mean_must_be_above_the_absent_mean_over_the_defined_seeds() -> None:
    found = tp.evaluate_target([seed(s=0.01)] * 9 + [seed(s=None)], [seed(s=0.0)] * 10, G)
    assert found["checks"]["P"] and found["seeds_averaged"] == {"planted": 9, "absent": 10}
    assert not tp.evaluate_target([seed(s=0.0)] * 10, [seed(s=0.0)] * 10, G)["checks"]["P"]
    assert not tp.evaluate_target([seed(s=None)] * 10, [seed(s=0.0)] * 10, G)["checks"]["P"]


# Planted: 1 adds something, 3 weak (θ not reached), 6 nothing; on 50 launches each, under the 80 floor: the power
# is 4 without the floor (a real null goes to Ghost), every seed "undecided" with it.
def test_the_power_counts_adds_something_and_weak_without_the_launch_floor() -> None:
    planted = [seed(launches=50)] + [seed(s=0.015, sd=0.01, launches=50)] * 3 + [seed(s=-0.01, launches=50)] * 6
    found = tp.evaluate_target(planted, absent(0), G)
    assert found["counts"]["planted"]["without_launch_floor"] == {"adds something": 1, "weak": 3, "adds nothing": 6,
                                                                 "undecided": 0}
    assert found["counts"]["planted"]["with_launch_floor"]["undecided"] == 10
    assert found["power"] == 4 and not found["null_closes_by_itself"]
    assert tp.evaluate_target(planted[:1] * 2 + planted[1:9], absent(0), G)["null_closes_by_itself"]


def test_the_probe_passes_only_when_the_rule_holds_on_both_targets() -> None:
    good = {"planted": {"BSS_top_agg": [seed()] * 10, "BSS_bot_agg": [seed()] * 10},
            "absent": {"BSS_top_agg": absent(0), "BSS_bot_agg": absent(0)},
            "real": {"BSS_top_agg": [seed()] * 10, "BSS_bot_agg": [seed()] * 10}}
    assert tp.evaluate(good, G)["passes"]
    bad = {**good, "absent": {"BSS_top_agg": absent(0), "BSS_bot_agg": absent(3)}}
    found = tp.evaluate(bad, G)
    assert not found["passes"] and found["returns_to_ruling_tier"]
    assert found["real"]["BSS_top_agg"]["with_launch_floor"]["adds something"] == 10  # reported, never in the rule


def frames() -> tuple[pl.DataFrame, pl.DataFrame]:
    keys = {"chain": ["solana"] * 4, "launch_id": ["L"] * 4, "t": [1, 2, 3, 4]}
    cells = pl.DataFrame({**keys, "y_top": [1, 0, 1, 0], "y_bot": [0, 0, 1, 1]})
    real = pl.DataFrame({**keys, "momentum": [0.1, 0.2, 0.3, 0.4], **{n: [9.0] * 4 for n in FEATURES}})
    return cells, real


def test_the_arms_inputs() -> None:
    cells, real = frames()
    assert tp.arm_inputs(real, cells, "real", 3, None) is real
    absent = tp.arm_inputs(real, cells, "absent", 3, None)
    assert absent["momentum"].to_list() == [0.1, 0.2, 0.3, 0.4] and absent.columns == real.columns
    assert absent.equals(tp.arm_inputs(real, cells, "absent", 3, None))  # seeded
    assert not absent.equals(tp.arm_inputs(real, cells, "absent", 4, None))
    noise = np.random.default_rng([3, tp.STREAMS["planted_bot"]]).standard_normal((4, len(FEATURES)))
    planted = tp.arm_inputs(real, cells, "planted_bot", 3, 0.5)
    assert planted["supply_in_profit"].to_list() == pytest.approx([0, 0, 1, 1] + 0.5 * noise[:, 0])
    assert planted["new_money"].to_list() == pytest.approx(noise[:, FEATURES.index("new_money")])
    with pytest.raises(ValueError, match="sd"):
        tp.arm_inputs(real, cells, "planted_top", 3, None)


def test_the_probe_refuses_to_run_before_the_noise_sd_is_calibrated(tmp_path: Path,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    for top, bot in ((None, None), (1.0, None), (None, 1.0)):  # both arms' sds must be set
        monkeypatch.setattr(tp, "PLANTED_NOISE_SD_TOP", top)
        monkeypatch.setattr(tp, "PLANTED_NOISE_SD_BOT", bot)
        with pytest.raises(ValueError, match="not calibrated"):
            tp.probe(tmp_path / "trials.tsv", tmp_path / "out.json", date(2026, 11, 14), 1)
    assert not (tmp_path / "trials.tsv").exists()


def test_each_planted_arm_has_its_own_sd_and_the_probe_floor_is_two() -> None:
    assert set(tp.planted_sd()) == set(tp.LABEL) == set(tp.PLANTED.values())
    assert tp.FLOOR == 2 and tp.SD_LADDER == (0.5, 1.0, 1.25, 1.5, 1.75, 2.0, 4.0, 8.0, 16.0, 32.0)


# The rung nearest 0.03 is taken when it lies in [0.01, 0.06], ends included; a tie takes the larger sd; a nearest
# rung outside the band gives None even when a farther one is inside (then a midpoint is measured).
def test_the_calibration_takes_the_rung_nearest_the_aim_inside_the_band() -> None:
    assert tp.chosen({0.5: 0.20, 1.0: 0.05, 2.0: 0.025, 4.0: 0.004}) == 2.0
    assert tp.chosen({1.0: 0.045, 2.0: 0.02}) == 2.0
    assert tp.chosen({1.0: None, 2.0: 0.06}) == 2.0 and tp.chosen({1.0: 0.01}) == 1.0
    assert tp.chosen({1.0: 0.059, 2.0: 0.005}) is None  # 0.005 is nearer, and outside
    assert tp.chosen({0.5: 0.07, 1.0: 0.005, 2.0: None}) is None and tp.chosen({1.0: None}) is None


# The next rung is the midpoint of the neighbours whose means straddle 0.03 (the first 0.069 / 0.0085 pair here).
def test_the_midpoint_is_between_the_neighbours_that_straddle_the_aim() -> None:
    assert tp.midpoint({0.5: 0.30, 1.0: 0.069, 2.0: 0.0085, 4.0: -0.005}) == 1.5
    assert tp.midpoint({1.0: 0.069, 1.5: None, 2.0: 0.0085}) == 1.5
    assert tp.midpoint({1.0: 0.005, 2.0: -0.01}) is None and tp.midpoint({}) is None


# Equal distances to the aim take the larger sd (an aim of 0.5 here, so the distances are exact in binary).
def test_a_tie_takes_the_larger_sd(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tp, "CALIBRATION_AIM", 0.5)
    assert tp.nearest({1.0: 0.75, 2.0: 0.25}) == 2.0 and tp.nearest({1.0: 0.25, 2.0: 0.75}) == 2.0
