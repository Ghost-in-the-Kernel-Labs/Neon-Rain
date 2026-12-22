"""The seeds 3 to 12 probe's rule (R-053 as amended, items 1 and 5 to 7; scripts/checks/t08_probe.py), on hand-made
per-seed numbers: P1, P2, A1, A2, G, the undefined-seed rule, the one-sided sd, the readings and their counts."""
import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.checks import t08_probe
from scripts.checks.t08_probe import Seed, beyond, evaluate, reading


def seed(s: float | None = 0.05, s_sd: float | None = 0.1, d: float | None = 0.05, d_sd: float | None = 0.1,
         s_folds: float | None = 0.05, launches: int = 100) -> Seed:
    return Seed(s, s_sd, d, d_sd, s_folds, 5, 8, launches)


def good_planted() -> list[Seed]:
    return [seed(s=0.05, d=0.05)] * 10


def good_absent() -> list[Seed]:
    return [seed(s=-0.03, d=0.0)] * 10


def checks(planted: list[Seed], absent: list[Seed]) -> dict[str, bool]:
    return evaluate(planted, absent, 5)["checks"]


def test_beyond_is_one_sided_and_strict() -> None:
    assert beyond(0.2, 0.1)
    assert not beyond(0.1, 0.1)
    assert not beyond(-0.5, 0.1)  # beyond in size, below in sign: not beyond
    assert not beyond(None, 0.1) and not beyond(0.2, None)


def test_a_good_probe_passes_and_keeps_the_guard() -> None:
    found = evaluate(good_planted(), good_absent(), 5)
    assert found["checks"] == {"P1": True, "P2": True, "A1": True, "A2": True, "G": True}
    assert found["passes"] and not found["guard_dropped"] and not found["returns_to_ruling_tier"]


def test_p1_needs_lsd_above_0_on_8_of_10_planted_seeds() -> None:
    assert checks([seed(d=0.01)] * 8 + [seed(d=0.0)] * 2, good_absent())["P1"]
    assert not checks([seed(d=0.01)] * 7 + [seed(d=0.0)] * 3, good_absent())["P1"]


def test_an_undefined_seed_counts_against_p1() -> None:
    found = evaluate([seed(d=0.01)] * 8 + [seed(d=None)] * 2, good_absent(), 5)
    assert found["checks"]["P1"]
    assert not checks([seed(d=0.01)] * 7 + [seed(d=None)] + [seed(d=0.0)] * 2, good_absent())["P1"]
    assert found["undefined_seeds"] == {"planted": 2, "absent": 0}


def test_p2_needs_the_planted_mean_of_s_above_0() -> None:
    assert checks([seed(s=0.03)] * 5 + [seed(s=-0.02)] * 5, good_absent())["P2"]
    assert not checks([seed(s=0.02)] * 5 + [seed(s=-0.02)] * 5, good_absent())["P2"]


def test_a1_allows_at_most_2_absent_seeds_beyond_their_sd() -> None:
    assert checks(good_planted(), [seed(s=0.2, s_sd=0.1)] * 2 + good_absent()[:8])["A1"]
    assert not checks(good_planted(), [seed(s=0.2, s_sd=0.1)] * 3 + good_absent()[:7])["A1"]


def test_a1_is_one_sided_an_undefined_seed_is_not_beyond() -> None:
    absent = [seed(s=-0.5, s_sd=0.1)] * 5 + [seed(s=0.2, s_sd=None)] * 5
    assert checks(good_planted(), absent)["A1"]
    assert not checks(good_planted(), [seed(s=0.11, s_sd=0.1)] * 3 + good_absent()[:7])["A1"]
    assert checks(good_planted(), [seed(s=0.1, s_sd=0.1)] * 10)["A1"]  # equal is not beyond


def test_a2_needs_the_absent_mean_below_the_planted() -> None:
    assert checks([seed(s=0.05)] * 10, [seed(s=0.049)] * 10)["A2"]
    assert not checks([seed(s=0.05)] * 10, [seed(s=0.05)] * 10)["A2"]


def test_g_allows_at_most_1_absent_seed_with_lsd_above_0_and_its_sd() -> None:
    assert checks(good_planted(), [seed(d=0.2, d_sd=0.1)] + good_absent()[:9])["G"]
    found = evaluate(good_planted(), [seed(d=0.2, d_sd=0.1)] * 2 + good_absent()[:8], 5)
    assert not found["checks"]["G"]
    assert found["passes"] and found["guard_dropped"] and found["returns_to_ruling_tier"]


def test_g_is_one_sided_an_undefined_seed_is_not_beyond() -> None:
    absent = [seed(d=0.11, d_sd=0.1)] + [seed(d=-0.5, d_sd=0.1)] * 4 + [seed(d=0.2, d_sd=None)] * 2 + \
        good_absent()[:3]
    assert checks(good_planted(), absent)["G"]


def test_a_failed_rule_returns_to_the_ruling_tier() -> None:
    found = evaluate([seed(s=-0.01, d=0.05)] * 10, [seed(s=-0.05)] * 10, 5)
    assert not found["checks"]["P2"]
    assert not found["passes"] and found["returns_to_ruling_tier"]


def test_more_than_2_undefined_seeds_in_an_arm_returns_to_the_ruling_tier() -> None:
    two = evaluate(good_planted(), [seed(s=None)] * 2 + good_absent()[:8], 5)
    assert two["passes"] and not two["returns_to_ruling_tier"]
    three = evaluate(good_planted(), [seed(s_sd=None)] * 3 + good_absent()[:7], 5)
    assert three["passes"] and three["returns_to_ruling_tier"]
    assert three["undefined_seeds"] == {"planted": 0, "absent": 3}


def test_r051s_reading_as_amended() -> None:
    assert reading(seed(s=0.05, s_sd=0.04), 5) == "adds something"
    assert reading(seed(s=0.05, s_sd=0.04, s_folds=0.0), 5) == "weak"  # the fold-axis mean must be above 0
    assert reading(seed(s=0.015, s_sd=0.01), 5) == "weak"  # under 0.02
    assert reading(seed(s=0.05, s_sd=0.06, d=0.05, d_sd=0.06), 5) == "adds nothing"
    assert reading(seed(s=-0.01, s_sd=0.01, d=0.05, d_sd=0.05), 5) == "adds nothing"  # LSD at its sd
    assert reading(seed(s=-0.01, s_sd=0.01, d=0.05, d_sd=0.04), 5) == "weak"  # LSD beyond: a null does not close
    assert reading(seed(launches=79), 5) == "undecided"
    assert reading(seed(launches=79), 5, launch_floor=0) != "undecided"
    assert reading(Seed(0.05, 0.04, 0.05, 0.04, 0.05, 4, 8, 100), 5) == "undecided"  # a group with no cell
    assert reading(Seed(0.05, 0.04, 0.05, 0.04, 0.05, 5, 3, 100), 5) == "undecided"  # fewer than 4 folds


def test_the_findings_counts_and_the_power_of_a_null() -> None:
    planted = [seed(s=0.05, s_sd=0.04)] * 3 + [seed(s=0.01, s_sd=0.0)] + [seed(s=-0.01, d=0.0)] * 5 + \
        [seed(launches=50, d=0.2, d_sd=0.1)]
    found = evaluate(planted, good_absent(), 5)
    assert found["counts"]["with_launch_floor"]["planted"] == {"adds something": 3, "weak": 1, "adds nothing": 5,
                                                               "undecided": 1}
    assert found["power"] == {"with_launch_floor": 4, "without_launch_floor": 5}
    assert found["null_closes_by_itself"] == {"with_launch_floor": False, "without_launch_floor": True}
    assert found["counts"]["without_launch_floor"]["absent"]["adds nothing"] == 10
    assert found["planted_l_beyond_sd"] == 1


def test_the_fourth_round_few_folds_or_a_missing_group_is_an_undefined_seed() -> None:
    few_folds = Seed(0.05, 0.1, 0.05, 0.1, 0.05, 5, 3, 100)
    no_group = Seed(0.2, 0.1, 0.2, 0.1, 0.05, 4, 8, 100)
    p1 = evaluate([seed(d=0.01)] * 7 + [few_folds] + [seed(d=0.0)] * 2, good_absent(), 5)
    assert not p1["checks"]["P1"]  # an undefined seed counts against P1, though its L̄ is above 0
    assert p1["undefined_seeds"] == {"planted": 1, "absent": 0}
    absent = [no_group] * 3 + good_absent()[:7]  # S̄ and L̄ beyond their sd, but undefined: not beyond for A1 and G
    found = evaluate(good_planted(), absent, 5)
    assert found["checks"]["A1"] and found["checks"]["G"]
    assert found["undefined_seeds"] == {"planted": 0, "absent": 3} and found["returns_to_ruling_tier"]


def test_the_fourth_round_item7_reads_the_counts_without_the_launch_floor() -> None:
    planted = [seed(s=0.05, s_sd=0.04, launches=50)] * 5 + [seed(s=-0.01, d=0.0, launches=120)] * 5
    found = evaluate(planted, good_absent(), 5)
    assert found["item7_reads"] == "without_launch_floor"
    assert found["power"] == {"with_launch_floor": 0, "without_launch_floor": 5}
    assert found["item7_null_closes_by_itself"]
    assert found["launches"]["planted"] == [50] * 5 + [120] * 5 and found["launches"]["absent"] == [100] * 10


def test_the_fourth_round_p2_and_a2_average_the_defined_seeds_and_say_how_many() -> None:
    found = evaluate([seed(s=0.04)] * 7 + [seed(s=None)] * 3, [seed(s=-0.02)] * 9 + [seed(s=None)], 5)
    assert found["mean_s"]["planted"] == pytest.approx(0.04) and found["mean_s"]["absent"] == pytest.approx(-0.02)
    assert found["seeds_averaged"] == {"planted": 7, "absent": 9}
    assert found["checks"]["P2"] and found["checks"]["A2"]


# The sweep's edges (R-057 (5)): each test below holds one line of scripts/checks/t08_probe.py at its boundary.
def test_four_folds_and_eighty_launches_are_enough() -> None:
    from scripts.checks.t08_probe import Seed
    four = Seed(0.05, 0.1, 0.05, 0.1, 0.05, 5, 4, 100)
    assert evaluate([four] * 10, good_absent(), 5)["undefined_seeds"]["planted"] == 0
    assert reading(four, 5) == "adds nothing"
    assert reading(seed(launches=80), 5) == "adds nothing"


def test_s_exactly_at_the_threshold_adds_something() -> None:
    assert reading(seed(s=0.02, s_sd=0.01, s_folds=0.01), 5) == "adds something"


def test_the_mean_of_nothing_is_none() -> None:
    from scripts.checks.t08_probe import mean_of
    assert mean_of([None]) is None and mean_of([]) is None


def test_the_guard_counts_only_an_absent_lsd_above_0_and_beyond_its_sd() -> None:
    assert checks(good_planted(), [seed(s=-0.03, d=0.05, d_sd=0.1)] * 10)["G"]


def test_without_the_floor_a_seed_of_no_launches_is_still_read() -> None:
    found = evaluate([seed(launches=0)] * 10, good_absent(), 5)
    assert found["readings"]["without_launch_floor"]["planted"] == ["adds nothing"] * 10
    assert found["readings"]["with_launch_floor"]["planted"] == ["undecided"] * 10


def test_the_result_carries_each_seeds_numbers_by_arm() -> None:
    found = evaluate(good_planted(), good_absent(), 5)
    assert found["seeds"] == {"planted": [x._asdict() for x in good_planted()],
                              "absent": [x._asdict() for x in good_absent()]}


@pytest.mark.parametrize(("second", "seeds", "warmup"), [(False, range(3, 13), 24), (True, range(13, 23), 96)])
def test_the_second_probe_changes_the_seeds_and_the_warm_up_alone(
        second: bool, seeds: range, warmup: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list = []

    def faked(pairs: list, workers: int) -> list:
        asked.extend(pairs)
        return [(pair[1], {}) for pair in pairs]
    monkeypatch.setattr(t08_probe, "measured_all", faked)
    monkeypatch.setattr(t08_probe, "write_seed", lambda path, found, manifest, day: [])
    monkeypatch.setattr(t08_probe, "numbers", lambda pi, groups: seed(s=pi, d=pi))
    found = t08_probe.probe(tmp_path / "t.tsv", tmp_path / "o.json", date(2026, 1, 1), 1, second)
    assert asked == [(s, pi, warmup) for pi in (0.5, 0.0) for s in seeds]
    assert found["mean_s"] == {"planted": 0.5, "absent": 0.0}
    written = json.loads((tmp_path / "o.json").read_text())
    assert written["warmup_days"] == warmup and len(written["seeds"]["planted"]) == 10


@pytest.mark.parametrize(("asked", "warmup"), [((), 24), ((96,), 96)])
def test_a_seed_is_measured_at_the_warm_up_asked(asked: tuple, warmup: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(t08_probe.t08, "run", lambda inputs, target, spans: inputs.entries.height)
    monkeypatch.setattr(t08_probe.ts, "synthetic",
                        lambda s, days, pi: SimpleNamespace(entries=SimpleNamespace(height=(s, days, pi)), manifest={}))
    assert t08_probe.measured(4, 0.5, *asked) == ((4, warmup, 0.5), {})
