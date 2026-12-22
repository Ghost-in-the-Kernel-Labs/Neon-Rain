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
from neonrain.tokenharness.market import TokenMarket
from scripts.checks import t07
from scripts.checks import t07_probe as tp
from scripts.checks import t08_synthetic as ts
from scripts.checks.t07_real import truncated

pytestmark = pytest.mark.slow
SEED = 99


def test_the_real_arm_runs_whole_and_writes_its_lines(tmp_path: Path) -> None:
    [(arm, found, manifest)] = tp.measured(SEED, {}, ("real",))
    assert arm == "real" and found.folds >= 4 and found.floor == 2
    assert found.nulls["null_momentum"] == 0  # every kept cell has P_t, so momentum is defined
    assert set(found.statistic[(0, 0)]) == {"BSS_top_agg", "BSS_bot_agg"}
    path = tmp_path / "trials.tsv"
    tp.write_seed(path, found, manifest, date(2026, 11, 14))
    text = path.read_text()
    check_file(text)
    rows = [line.split("\t") for line in text.splitlines()[1:]]
    assert [r[3] for r in rows[-2:]] == ["BSS_top_agg", "BSS_bot_agg"]
    assert len(rows) == 2 * len(scoring.METRICS) + 2


@pytest.fixture(scope="module")
def built() -> tuple[TokenMarket, tg.Labels, pl.DataFrame]:
    """Seed 99's market, its labels and every input of (b) at each label cell, built once for the module."""
    market = ts.synthetic(SEED).market
    labels = tg.labels(market, ts.SYNTHETIC_TARGET)
    return market, labels, t07.features(market, labels.cells)


def test_the_cells_frame_feeds_every_feature_on_the_synthetic_market(built: tuple) -> None:
    _, labels, found = built
    assert found.height == labels.cells.height
    assert all(found[name].drop_nulls().len() > 0 for name in ("momentum", *FEATURES))
    assert found.filter(pl.col("momentum").is_null()).height == 0


# The truncation check (R-054 amended, 2 (i)): at a sample of cell seconds spread over the sample, every input of (b)
# rebuilt from the market cut to events with time ≤ t is identical to the one built from the whole market. A
# difference is a leak: it blocks the real run.
def test_every_input_rebuilt_from_the_market_cut_at_t_is_identical(built: tuple) -> None:
    market, labels, whole = built
    seconds = sorted(labels.cells["t"].unique().to_list())
    sample = [seconds[int(q * (len(seconds) - 1))] for q in (0.1, 0.3, 0.5, 0.7, 0.9)]
    for t in sample:
        cells = labels.cells.filter(pl.col("t") == t)
        cut = t07.features(truncated(market, t), cells)
        expected = whole.filter(pl.col("t") == t)
        assert cells.height > 0 and cut.height == expected.height
        assert cut.equals(expected), f"T-07: an input at t={t} differs when the market is cut at t (a leak)"
