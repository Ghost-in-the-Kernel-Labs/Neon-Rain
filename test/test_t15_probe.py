"""T-15's power probe (scripts/checks/t15_probe.py, R-066 (5)): the stand-ins, the ladder and the rule, on hand-made
numbers and a small made universe. No real data."""
import numpy as np
import polars as pl
import pytest

from neonrain.actors.aggregates import FEATURES
from scripts.checks import t15, t15_probe
from scripts.checks.t15 import Numbers
from test_t15 import DAY, SPANS, universe

TOP, BOT = t15.TARGETS


def bare(n: int = 40) -> pl.DataFrame:
    return pl.DataFrame({"y_turn_top": [k % 2 for k in range(n)], "y_turn_bot": [int(k % 5 == 0) for k in range(n)]})


def test_the_rule_is_the_one_written() -> None:
    assert t15_probe.CALIBRATION_SEEDS == (0, 1, 2) and t15_probe.PROBE_SEEDS == tuple(range(3, 13))
    assert t15_probe.SD_LADDER == (1.0, 1.5, 2.0, 3.0, 4.0, 6.0) and t15_probe.CEILING == 0.04


def test_the_absent_arm_is_seeded_noise_and_a_planted_arm_carries_its_label() -> None:
    absent = t15_probe.stand_ins(bare(), "absent", 3, 9.0)
    noise = np.random.default_rng([3, 0]).standard_normal((40, 5))
    for i, name in enumerate(FEATURES):
        assert absent[name].to_list() == noise[:, i].tolist()
    for stream, metric in ((1, TOP), (2, BOT)):
        planted, own = (t15_probe.stand_ins(bare(), metric, 3, sd) for sd in (2.0, 0.0))
        noise = np.random.default_rng([3, stream]).standard_normal((40, 5))
        label = bare()[t15.TARGETS[metric]].to_numpy()
        for i, name in enumerate(FEATURES):
            expected = label + 2.0 * noise[:, i] if name == "supply_in_profit" else noise[:, i]
            assert planted[name].to_list() == pytest.approx(expected.tolist())
        assert own["supply_in_profit"].to_list() == label.tolist()


def test_a_real_holder_input_is_refused() -> None:
    with pytest.raises(ValueError, match=r"T-15: the probe was given real holder inputs: \['new_money'\]"):
        t15_probe.stand_ins(bare().with_columns(new_money=pl.lit(1.0)), "absent", 3, 1.0)


def test_the_sd_is_the_smallest_rung_at_or_below_the_ceiling() -> None:
    assert t15_probe.chosen({3.0: 0.01, 1.0: 0.2, 2.0: 0.04, 1.5: None}) == 2.0
    assert t15_probe.chosen({1.0: 0.2, 6.0: 0.05, 2.0: 0.1}) == 6.0


GOOD = Numbers(0.03, 0.01, 0.02, 5, 5, 11, 1_000, 100)
NULL = GOOD._replace(s=-0.01, above=1)


def test_the_power_counts_the_planted_seeds_that_read_something_or_weak() -> None:
    weak, unknown = GOOD._replace(s=0.015), GOOD._replace(s=None)
    late = GOOD._replace(s=0.0101)  # just beyond its sd of 0.01
    found = t15_probe.evaluate([GOOD, weak, NULL, unknown], [late, late, NULL])
    assert found["power"] == 2 and found["passes"] and found["absent_beyond_sd"] == 2
    assert found["mean_s"] == {"planted": pytest.approx(0.035 / 3), "absent": pytest.approx(0.0102 / 3)}
    assert found["readings"] == {
        "planted": {"adds something": 1, "weak": 1, "adds nothing": 1, "undecided": 1},
        "absent": {"adds something": 0, "weak": 2, "adds nothing": 1, "undecided": 0}}


def test_a_target_fails_on_three_absent_seeds_or_a_planted_mean_no_higher() -> None:
    assert not t15_probe.evaluate([GOOD._replace(s=0.9)], [GOOD] * 3)["passes"]
    assert not t15_probe.evaluate([GOOD], [GOOD])["passes"]
    assert not t15_probe.evaluate([GOOD._replace(s=None)], [NULL])["passes"]
    level = GOOD._replace(s=0.01)  # at its sd: not beyond
    assert t15_probe.evaluate([GOOD], [level] * 5)["absent_beyond_sd"] == 0


def test_the_run_is_allowed_with_power_on_one_target_and_never_on_a_failure() -> None:
    def target(power: int, passes: bool = True) -> dict:
        return {"power": power, "passes": passes}
    found = t15_probe.verdict({TOP: target(5), BOT: target(4)})
    assert found == {"passes": True, "power": {TOP: 5, BOT: 4}, "run_allowed": True, "null_closes_nothing": [BOT]}
    assert not t15_probe.verdict({TOP: target(4), BOT: target(4)})["run_allowed"]
    failed = t15_probe.verdict({TOP: target(9), BOT: target(9, False)})
    assert not failed["passes"] and not failed["run_allowed"]


def test_the_probe_calibrates_then_reads_each_arm_on_its_own_target(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list = []

    def fake(rows: str, launches: str, horizon: int, spans: dict, arm: str, seed: int, sd: float) -> dict:
        assert (rows, launches, horizon, spans) == ("rows", "launches", 1, {"design": 2})
        calls.append((arm, seed, sd))
        top = 0.1 / sd if arm != "absent" else -0.01  # at or below 0.04 from sd 3 on
        return {m: GOOD._replace(s=top if m == arm or arm == "absent" else 9.0) for m in (TOP, BOT)}
    monkeypatch.setattr(t15_probe, "measured", fake)
    found = t15_probe.probe("rows", "launches", 1, {"design": 2})  # type: ignore[arg-type]
    assert [found["calibration"][m]["sd"] for m in (TOP, BOT)] == [3.0, 3.0]
    assert found["calibration"][TOP]["means"][1.0] == pytest.approx(0.1)
    assert {c[1] for c in calls[:36]} == {0, 1, 2} and len(calls) == 36 + 30
    assert [c for c in calls[36:]] == [(arm, s, sd) for arm, sd in (("absent", 0.0), (TOP, 3.0), (BOT, 3.0))
                                       for s in range(3, 13)]
    assert found["passes"] and found["power"] == {TOP: 10, BOT: 10} and found["run_allowed"]
    assert found["seeds"][TOP]["planted"][0]["s"] == pytest.approx(0.1 / 3)
    assert found["targets"][BOT]["readings"]["planted"]["adds something"] == 10
    assert found["seeds"][BOT]["absent"][9]["s"] == -0.01


def test_measured_runs_the_stand_ins_on_the_rows() -> None:
    launches, held = universe(per_day=60, days=14)
    bare_rows = held.drop(FEATURES)
    found = t15_probe.measured(bare_rows, launches, DAY, SPANS, TOP, 3, 0.1)
    same = t15.run(t15_probe.stand_ins(bare_rows, TOP, 3, 0.1), launches, DAY, SPANS)
    assert found == {m: t15.numbers(same, m) for m in (TOP, BOT)}
    assert found[TOP].s is not None and found[TOP].s > 0.5
