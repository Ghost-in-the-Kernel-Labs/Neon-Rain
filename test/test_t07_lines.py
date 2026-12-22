"""T-07's trials lines (R-054 (2) 7, Precision 13): a hand-made run's lines written to a scratch file pass `check_file`
with BSS_top_agg and BSS_bot_agg last under (b)'s hash; a clash on either run's lines writes nothing (the file
byte-identical); a rehearsal never writes under harness/."""
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from neonrain.harness.trials import TrialConflict, check_file
from neonrain.tokenharness import scoring
from neonrain.tokenharness import targets as tg
from scripts.checks import t07, t07_lines

DAY = date(2026, 11, 14)
SPANS = {"design": 691_200, "min_train": 172_800, "step": 172_800}
CELLS = [(f, g) for f in range(2) for g in range(2)]


def grid(base: float) -> dict[tuple[int, int], dict[str, float | None]]:
    return {(f, g): {m: base + 0.01 * f + 0.001 * g for m in scoring.METRICS} for f, g in CELLS}


def hand_run() -> t07.Run:
    """Two folds by two groups; BSS_top_agg defined on every cell, BSS_bot_agg on none."""
    tested = scoring.Frames(
        pl.DataFrame({"chain": ["solana"] * 3, "launch_id": ["L1", "L2", "L2"], "t": [60, 60, 3600],
                      "created": [0, 0, 0]}),
        pl.DataFrame({"chain": ["solana"], "launch_id": ["L1"], "t": [60], "holder_id": ["h"]}))
    statistic = {cell: {"BSS_top_agg": 0.02 + 0.001 * cell[1], "BSS_bot_agg": None} for cell in CELLS}
    return t07.Run(grid(0.1), grid(0.2), statistic, tested, 2, dict.fromkeys(tg.COUNTS, 0),
                   {"null_momentum": 1, "null_aggregate": 2})


def rows_of(path: Path) -> list[list[str]]:
    return [line.split("\t") for line in path.read_text().splitlines()[1:]]


def written(path: Path, found: t07.Run) -> list[int]:
    runs = t07_lines.hashes(tg.DEFAULTS, SPANS, 5, {"synthetic": "hand"})
    return t07_lines.write(path, found, day=DAY, horizon=tg.DEFAULTS.H, runs=runs)


def test_a_written_file_passes_check_file_with_the_two_metrics_last_under_bs_hash(tmp_path: Path) -> None:
    path = tmp_path / "trials.tsv"
    counted = written(path, hand_run())
    check_file(path.read_text())
    lines = rows_of(path)
    a, b = t07_lines.hashes(tg.DEFAULTS, SPANS, 5, {"synthetic": "hand"})
    assert a != b and [line[0] for line in lines] == [a] * len(scoring.METRICS) + [b] * (len(scoring.METRICS) + 2)
    assert [line[3] for line in lines[-2:]] == ["BSS_top_agg", "BSS_bot_agg"]
    assert "null_momentum=1; null_aggregate=2" in lines[-2][-1] and "equal_labels" not in path.read_text()
    assert "undefined: no (fold, group) cell defined (Precision 13)" in lines[-1][-1]
    assert counted == [1] * len(scoring.METRICS) + [0, 0]  # (a) wrote each TKH-23 metric first; the criterion is at 0


@pytest.mark.parametrize("field", ["statistic", "momentum"])
def test_a_clash_on_either_run_writes_nothing_and_leaves_the_file_byte_identical(tmp_path: Path, field: str) -> None:
    path = tmp_path / "trials.tsv"
    found = hand_run()
    written(path, found)
    before = path.read_bytes()
    moved = {cell: {m: None if v is None else v + 0.5 for m, v in values.items()}
             for cell, values in getattr(found, field).items()}
    with pytest.raises(TrialConflict, match="nothing was written"):
        written(path, found._replace(**{field: moved}))
    assert path.read_bytes() == before


def test_the_hashes_hold_the_runs_constants_and_the_manifest() -> None:
    first = t07_lines.hashes(tg.DEFAULTS, SPANS, 5, {"synthetic": "hand"})
    assert t07_lines.hashes(tg.DEFAULTS, SPANS, 5, {"synthetic": "other"}) != first
    assert t07_lines.hashes(tg.DEFAULTS, SPANS, 4, {"synthetic": "hand"}) != first


def test_a_rehearsal_never_writes_under_harness(tmp_path: Path, root: Path) -> None:
    with pytest.raises(ValueError, match="under harness/"):
        t07_lines.scratch(root / "harness" / "token_trials.tsv", root)
    with pytest.raises(ValueError, match="under harness/"):
        t07_lines.scratch(tmp_path / "harness" / "x.tsv", tmp_path)
    assert t07_lines.scratch(tmp_path / "x.tsv", tmp_path) == (tmp_path / "x.tsv").resolve()


# The equal-labels count is said on its own target's line, only when it happened (R-054 amended, 4); the run's floor
# is in both hashes, so the probe's floor-2 lines never share a trial with the real run's.
def test_the_equal_labels_count_is_said_on_its_targets_line_and_the_floor_is_hashed(tmp_path: Path) -> None:
    found = hand_run()._replace(nulls={"null_momentum": 1, "null_aggregate": 2, "equal_labels_BSS_top_agg": 0,
                                       "equal_labels_BSS_bot_agg": 7})
    built = t07_lines.lines(found, tg.DEFAULTS.H).aggregate
    assert "equal_labels" not in built[-2][-1] and "null_aggregate=2; equal_labels=7" in built[-1][-1]
    base = t07_lines.hashes(tg.DEFAULTS, SPANS, 5, {"synthetic": "hand"})
    assert base == t07_lines.hashes(tg.DEFAULTS, SPANS, 5, {"synthetic": "hand"}, 10)
    assert set(base).isdisjoint(t07_lines.hashes(tg.DEFAULTS, SPANS, 5, {"synthetic": "hand"}, 2))


# The real run's key ends every note of both runs, before any `undefined:`; with none, the notes stand as before
def test_the_real_runs_key_ends_every_note_before_undefined(tmp_path: Path) -> None:
    found = hand_run()
    plain, keyed = (t07_lines.lines(found, tg.DEFAULTS.H, extra) for extra in ((), ("incomplete_transfers=19",)))
    assert keyed.text == plain.text + "; incomplete_transfers=19"
    for before, after in zip(plain.momentum + plain.aggregate, keyed.momentum + keyed.aggregate, strict=True):
        head, cut, reason = before[3].partition("; undefined: ")
        assert after[:3] == before[:3] and after[3] == head + "; incomplete_transfers=19" + cut + reason
    path = tmp_path / "trials.tsv"
    t07_lines.write(path, found, day=DAY, horizon=tg.DEFAULTS.H, runs=("a" * 16, "b" * 16),
                    extra=("incomplete_transfers=19",))
    assert all("incomplete_transfers=19" in line[-1] for line in rows_of(path))
