"""TKH-22 and TKH-23 by hand: the token config hash of the document's defaults, its rules, the metric names, the note,
and a run's lines appended through the equity append_trial."""
import hashlib
from datetime import date
from pathlib import Path

import pytest

from neonrain.harness import trials as equity
from neonrain.harness.dispersion import dispersion
from neonrain.tokenharness import trials
from neonrain.tokenharness.scoring import METRICS

TARGET = {"H": 86400, "epsilon": 0.05, "w": 0.01, "M": 100.0, "q_min": 20.0, "grid_early": [60, 300, 900, 1800],
          "grid_step": 3600, "m_h": 1e-05, "delta": 0.01}
SPLIT = {"E": 86400, "D": 2592000, "min_train": 2592000, "step": 1209600, "window": None, "k": 5, "seed": 0,
         "min_launches": 10, "L": 15811200}
CANONICAL = (
    '{"data_manifest":{"swaps":"abc"},"harness":"token","harness_version":"1","inputs":["a","b"],'
    '"model":{"hyperparameters":{"depth":3},"name":"clim"},'
    '"split":{"D":2592000,"E":86400,"L":15811200,"k":5,"min_launches":10,"min_train":2592000,"seed":0,'
    '"step":1209600,"window":null},'
    '"target":{"H":86400,"M":100.0,"delta":0.01,"epsilon":0.05,"grid_early":[60,300,900,1800],"grid_step":3600,'
    '"m_h":1e-05,"q_min":20.0,"w":0.01}}'
)


def run_hash(inputs: list[str], target: dict = TARGET) -> str:
    return trials.config_hash(inputs=inputs, target=target, split=SPLIT, model_name="clim",
                              hyperparameters={"depth": 3}, data_manifest={"swaps": "abc"})


def test_the_hash_of_the_documents_defaults_by_hand() -> None:
    assert run_hash(["b", "a"]) == hashlib.sha256(CANONICAL.encode()).hexdigest()[:16]


def test_the_order_of_inputs_does_not_matter_and_an_input_twice_is_refused() -> None:
    assert run_hash(["a", "b"]) == run_hash(["b", "a"])
    with pytest.raises(ValueError, match="twice"):
        run_hash(["a", "a"])


def test_an_int_and_a_float_are_distinct_and_nan_is_refused() -> None:
    assert run_hash(["a"]) != run_hash(["a"], {**TARGET, "H": 86400.0})
    with pytest.raises(ValueError):
        run_hash(["a"], {**TARGET, "epsilon": float("nan")})


def test_a_token_hash_never_equals_an_equity_hash_of_the_same_parts() -> None:
    found = equity.config_hash(feature_columns=["a"], target=TARGET, split=SPLIT, cost={}, model_name="clim",
                               hyperparameters={"depth": 3}, data_manifest={"swaps": "abc"})
    assert found != run_hash(["a"]) and trials.HARNESS_VERSION == "1"


def test_the_metric_names_are_the_documents() -> None:
    assert METRICS == (
        "BS_top_now", "BSS_top_now", "REL_top_now", "BS_bot_now", "BSS_bot_now", "REL_bot_now",
        "LS_top_dist", "LSS_top_dist", "RPS_top_dist", "RPSS_top_dist",
        "LS_bot_dist", "LSS_bot_dist", "RPS_bot_dist", "RPSS_bot_dist", "SE_sell", "SES_sell",
        "BS_holder", "LS_holder", "LSS_holder", "REL_holder", "LS_holder_rugged")
    assert trials.TOKEN_TRIALS == Path("harness/token_trials.tsv")


COUNTS = {"launches": 12, "episodes": 30, "cells": 400, "holders": 900, "dropped_no_price": 3,
          "dropped_no_quote": 0, "dropped_no_holders": 2, "dropped_dust_holders": 51, "died_in_window": 7,
          "rugged_in_window": 1}
TEXT = ("launches=12; episodes=30; cells=400; holders=900; dropped_no_price=3; dropped_no_quote=0; "
        "dropped_no_holders=2; dropped_dust_holders=51; died_in_window=7; rugged_in_window=1")


def test_the_note_by_hand() -> None:
    assert trials.note(COUNTS, 10) == TEXT
    assert trials.note(COUNTS, 4) == TEXT
    assert trials.note(COUNTS, 3) == TEXT + "; thin_folds=3"
    assert trials.note(COUNTS, 10, "fold 2 refused") == TEXT + "; fold 2 refused"
    for name in ("holders", "dropped_no_holders", "died_in_window", "rugged_in_window"):
        with pytest.raises(ValueError, match=name):
            trials.note({k: v for k, v in COUNTS.items() if k != name}, 10)


def found_of(value: float = 0.2) -> dict:
    """Every metric defined over two folds, but LS_holder_rugged and SE_sell undefined."""
    found = {metric: dispersion({(0, 0): value, (1, 0): 0.4}) for metric in METRICS} | {"LS_holder_rugged": None}
    found["SE_sell"] = dispersion({(0, 0): None})
    return found


REASONS = {"LS_holder_rugged": "no holder cell rugged in its window", "SE_sell": "every grid cell undefined"}


def write(path: Path, run: str, found: dict, text: str = TEXT) -> list[int]:
    return trials.write_run(path, run=run, day=date(2026, 11, 12), horizon=86400, found=found, text=text,
                            reasons=REASONS)


def test_a_run_appends_one_line_per_metric_through_append_trial(tmp_path: Path) -> None:
    path = tmp_path / "token_trials.tsv"
    assert write(path, "0123456789abcdef", found_of()) == [0] * len(METRICS)
    lines = path.read_text().splitlines()
    assert lines[0] == equity.HEADER and len(lines) == 1 + len(METRICS)
    first = lines[1].split("\t")
    assert first[:5] == ["0123456789abcdef", "2026-11-12", "86400", "BS_top_now", "0.30000000000000004"]
    assert first[5].startswith("folds: 0.30000000000000004 ± ") and first[7] == TEXT
    assert [line.split("\t")[3] for line in lines[1:]] == list(METRICS)
    assert lines[METRICS.index("SE_sell") + 1].split("\t")[4:] == ["", "", "0", TEXT + "; undefined: every grid cell undefined"]
    assert lines[-1].split("\t")[4:] == ["", "", "0", TEXT + "; undefined: no holder cell rugged in its window"]
    assert write(path, "fedcba9876543210", found_of()) == [1] * len(METRICS)


def test_an_undefined_metric_without_its_reason_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="SE_sell is undefined"):
        trials.write_run(tmp_path / "t.tsv", run="r", day=date(2026, 11, 12), horizon=86400, found=found_of(),
                         text=TEXT, reasons={"LS_holder_rugged": "none"})
    assert not (tmp_path / "t.tsv").exists()


def test_a_conflict_on_any_line_writes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "token_trials.tsv"
    write(path, "0123456789abcdef", found_of())
    before = path.read_bytes()
    with pytest.raises(equity.TrialConflict, match="nothing was written"):
        write(path, "0123456789abcdef", found_of(0.25))
    assert path.read_bytes() == before
    assert write(path, "0123456789abcdef", found_of()) == [1] * len(METRICS)  # the same numbers repeat freely


def test_a_run_missing_a_metric_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="LS_holder_rugged"):
        trials.write_run(tmp_path / "t.tsv", run="r", day=date(2026, 11, 12), horizon=86400,
                         found=dict.fromkeys(METRICS[:-1]), text="x")
    assert not (tmp_path / "t.tsv").exists()


def test_an_input_named_twice_is_refused_in_the_documents_words() -> None:
    with pytest.raises(ValueError, match=r"^an input is named twice \(TKH-22\)$"):
        run_hash(["a", "b", "a"])


def test_a_conflict_names_each_metric_whose_number_differs(tmp_path: Path) -> None:
    path = tmp_path / "token_trials.tsv"
    write(path, "0123456789abcdef", found_of())
    clashing = [metric for metric in METRICS if metric not in ("SE_sell", "LS_holder_rugged")]
    with pytest.raises(equity.TrialConflict) as caught:
        write(path, "0123456789abcdef", found_of(0.25))
    assert str(caught.value) == ("0123456789abcdef 86400: numbers differ from an earlier line with this config hash "
                                 f"for {clashing}; nothing was written (TKH-23)")
