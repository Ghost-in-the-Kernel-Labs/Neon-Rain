"""T-08 on the synthetic market (R-053 (4), as amended): the slow test on seeds 0 to 2, a run's trials lines written
to a scratch file, and the time held on the rows a run scores. Slow: six runs side by side, about 20 s."""
from datetime import date
from pathlib import Path
from statistics import fmean

import polars as pl
import pytest

from neonrain.harness.trials import TrialConflict, check_file
from neonrain.tokenharness import split
from neonrain.tokenharness import targets as tg
from scripts.checks import t08
from scripts.checks import t08_synthetic as ts
from scripts.checks.t08_probe import ARMS, beyond, measured_all, numbers, write_seed

pytestmark = pytest.mark.slow
SEEDS = (0, 1, 2)  # spent: the probe's are 3 to 12, never run here
DAY = date(2026, 11, 14)


@pytest.fixture(scope="module")
def runs() -> dict[tuple[int, float], tuple[t08.Run, dict[str, str]]]:
    pairs = [(seed, pi) for pi in ARMS.values() for seed in SEEDS]
    return dict(zip(pairs, measured_all(pairs, workers=len(pairs))))


# Decision: R-053 as amended, item 4. This rule was chosen after measuring seeds 0 to 2 (planted LSD 0.115, 0.010,
# 0.113; planted S mean over seeds 0.054; absent, none beyond its sd): a regression pin, not evidence. The evidence
# is the probe on seeds 3 to 12 (`scripts/t08.py probe`), under a rule written before they were measured.
def test_seeds_0_to_2_planted_and_absent_as_measured(runs: dict) -> None:
    planted = [numbers(runs[(s, ARMS["planted"])][0], split.GROUPS) for s in SEEDS]
    absent = [numbers(runs[(s, ARMS["absent"])][0], split.GROUPS) for s in SEEDS]
    assert all(x.d is not None and x.d > 0 for x in planted), planted
    assert fmean(x.s for x in planted) > 0, planted  # type: ignore[misc]
    assert not any(beyond(x.s, x.s_sd) for x in absent), absent
    assert not any(beyond(x.d, x.d_sd) for x in absent), absent
    assert fmean(x.d for x in planted) > fmean(x.d for x in absent)  # type: ignore[misc]


def test_a_written_file_passes_check_file_and_a_clash_leaves_it_byte_identical(runs: dict, tmp_path: Path) -> None:
    found, manifest = runs[(0, ARMS["planted"])]
    path = tmp_path / "trials.tsv"
    counted = write_seed(path, found, manifest, DAY)
    text = path.read_text()
    check_file(text)
    metrics = [line.split("\t")[3] for line in text.splitlines()[1:]]
    assert metrics[-5:] == ["LSS_holder_own", "LSS_holder_own_capped", "LSS_holder_own_all", t08.LSD, t08.MOVED]
    assert len({line.split("\t")[0] for line in text.splitlines()[1:]}) == 2  # (a)'s and (b)'s config hashes
    assert len(counted) == sum(1 for line in text.splitlines()[1:] if line.startswith(text.splitlines()[-1][:16]))
    before = path.read_bytes()
    moved = {cell: {**values, "LSS_holder_own": None if values["LSS_holder_own"] is None
                    else values["LSS_holder_own"] + 0.01} for cell, values in found.statistic.items()}
    with pytest.raises(TrialConflict, match="nothing was written"):
        write_seed(path, found._replace(statistic=moved), manifest, DAY)
    assert path.read_bytes() == before


def test_time_held_is_from_the_first_buy_here_never_reset(tmp_path: Path) -> None:
    inputs = ts.synthetic(0)
    rows, _ = t08.coordinates(inputs, tg.labels(inputs.market, ts.SYNTHETIC_TARGET), ts.SYNTHETIC_TARGET.H)
    firsts = t08.first_buys(inputs.market.swaps)
    starts = pl.DataFrame([(*k, v[0]) for k, v in firsts.items()], schema=["chain", "launch_id", "holder_id",
                                                                          "first"], orient="row")
    joined = rows.join(starts, on=["chain", "launch_id", "holder_id"])
    assert joined.height == rows.height > 0
    assert (joined["held"] == (joined["t"] - joined["first"]).cast(pl.Float64)).all()
    buys = inputs.market.swaps.filter(pl.col("side") == "buy").group_by("chain", "launch_id", "holder_id").agg(
        pl.col("time").max().alias("last_buy"))
    rebought = joined.join(buys, on=["chain", "launch_id", "holder_id"]).filter(
        (pl.col("last_buy") > pl.col("first")) & (pl.col("last_buy") <= pl.col("t")))
    assert rebought.height > 0  # a later buy before the cell: the time held is still from the first
