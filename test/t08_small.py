"""The small synthetic market T-08's fast pins run on (test/test_t08_pins.py, test/test_t08_rows.py): seed 0, an
8-day warm-up, two groups, a fold step of 8 days, every other entry marked capped so both strata are scored. One
module so both files run the same market, and so `small_measured` is importable by name by a spawned worker."""
import hashlib
import math
from datetime import date

import polars as pl

from neonrain.tokenharness import synthetic as sy
from scripts.checks import t08
from scripts.checks import t08_synthetic as ts

SPANS = {"design": 8 * sy.DAY, "min_train": 2 * sy.DAY, "step": 8 * sy.DAY}
GROUPS = 2
DAY = date(2026, 11, 16)


def canon(x: object) -> object:
    """A rendering that compares floats to 10 digits and orders every mapping."""
    if isinstance(x, float):
        return "nan" if math.isnan(x) else round(x, 10)
    if isinstance(x, pl.DataFrame):
        return (x.columns, [canon(r) for r in x.rows()])
    if isinstance(x, dict):
        return sorted((repr(k), canon(v)) for k, v in x.items())
    if isinstance(x, tuple) and hasattr(x, "_fields"):
        return (type(x).__name__, [canon(v) for v in x])
    if isinstance(x, (list, tuple)):
        return [canon(v) for v in x]
    return x


def digest(x: object) -> str:
    return hashlib.sha256(repr(canon(x)).encode()).hexdigest()[:16]


def small_inputs(seed: int = 0, pi: float = 0.5) -> t08.Inputs:
    inputs = ts.synthetic(seed, warmup_days=8, pi_stable=pi)
    entries = inputs.entries.sort("chain", "launch_id", "holder_id").with_row_index("n").with_columns(
        capped=pl.col("n") % 2 == 1).drop("n")
    return inputs._replace(entries=entries)


def small_run() -> tuple[t08.Inputs, t08.Run]:
    """The small market's inputs and its run: each test file's module fixture."""
    inputs = small_inputs()
    return inputs, t08.run(inputs, ts.SYNTHETIC_TARGET, SPANS, groups=GROUPS)


def small_measured(seed: int, pi: float) -> tuple[t08.Run, dict[str, str]]:
    """`t08_probe.measured` on the small market of these pins: importable by name, so a spawned worker can run it."""
    inputs = small_inputs(seed, pi)
    return t08.run(inputs, ts.SYNTHETIC_TARGET, SPANS, groups=GROUPS), inputs.manifest
