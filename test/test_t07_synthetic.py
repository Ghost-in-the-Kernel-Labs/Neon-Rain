"""T-07 end to end on the synthetic market (T-08's setup, R-054 (2)), on seed 99: neither a calibration seed (0 to 2)
nor a probe seed (3 to 12), so no number here informs the noise's sd or the rule. The real arm (the market's own
features, built through `features`) runs whole; its lines pass `check_file`. Slow: one run, about 12 s."""
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from neonrain.actors.aggregates import FEATURES
from neonrain.harness.trials import check_file
from neonrain.tokenharness import scoring
from neonrain.tokenharness import targets as tg
from scripts.checks import t07
from scripts.checks import t07_probe as tp
from scripts.checks import t08_synthetic as ts

pytestmark = pytest.mark.slow
SEED = 99


def test_the_real_arm_runs_whole_and_writes_its_lines(tmp_path: Path) -> None:
    [(arm, found, manifest)] = tp.measured(SEED, None, ("real",))
    assert arm == "real" and found.folds >= 4
    assert found.nulls["null_momentum"] == 0  # every kept cell has P_t, so momentum is defined
    assert set(found.statistic[(0, 0)]) == {"BSS_top_agg", "BSS_bot_agg"}
    path = tmp_path / "trials.tsv"
    tp.write_seed(path, found, manifest, date(2026, 11, 14))
    text = path.read_text()
    check_file(text)
    rows = [line.split("\t") for line in text.splitlines()[1:]]
    assert [r[3] for r in rows[-2:]] == ["BSS_top_agg", "BSS_bot_agg"]
    assert len(rows) == 2 * len(scoring.METRICS) + 2


def test_the_cells_frame_feeds_every_feature_on_the_synthetic_market() -> None:
    market = ts.synthetic(SEED).market
    labels = tg.labels(market, ts.SYNTHETIC_TARGET)
    found = t07.features(market, labels.cells)
    assert found.height == labels.cells.height
    assert all(found[name].drop_nulls().len() > 0 for name in ("momentum", *FEATURES))
    assert found.filter(pl.col("momentum").is_null()).height == 0
