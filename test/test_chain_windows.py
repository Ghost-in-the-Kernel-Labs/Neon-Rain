"""R-045 (a) and (b): the windows' balance, bounds, determinism and pinned values; the holder hash."""
from collections import Counter
from datetime import UTC, datetime

import polars as pl

from neonrain.chain import windows as w

FRAME = w.windows()


def test_shape_and_schema() -> None:
    assert FRAME.height == 183
    assert FRAME.schema == {"day_index": pl.Int64, "day": pl.String, "start": pl.Int64, "end": pl.Int64,
                            "hour": pl.Int64, "even": pl.Boolean, "holder_window": pl.Boolean}
    assert FRAME["day_index"].to_list() == list(range(183))
    assert FRAME["day"][0] == "2026-05-06" and FRAME["day"][182] == "2026-11-04"
    assert (FRAME["end"] - FRAME["start"]).unique().to_list() == [64]


def test_hours_are_balanced() -> None:
    counts = Counter(FRAME["hour"].to_list())
    assert sorted(counts) == list(range(24))
    assert set(counts.values()) == {7, 8}
    assert sum(1 for n in counts.values() if n == 8) == 183 - 7 * 24


def test_balance_in_general() -> None:
    for days in (24, 25, 100, 365):
        counts = Counter(w.windows(days=days)["hour"].to_list())
        assert len(counts) == 24
        assert set(counts.values()) <= {days // 24, days // 24 + 1}


def test_no_window_crosses_a_day_boundary() -> None:
    for row in FRAME.iter_rows(named=True):
        midnight = row["start"] - row["start"] % 86400
        assert row["start"] // 3600 % 24 == row["hour"]
        assert midnight <= row["start"] and row["end"] <= midnight + 86400
        assert row["start"] % 3600 <= 3600 - 64
    assert (w.windows(width=3600)["start"] % 3600 == 0).all()


def test_each_window_is_on_its_own_day() -> None:
    days = [datetime.fromtimestamp(s, UTC).date().isoformat() for s in FRAME["start"]]
    assert days == FRAME["day"].to_list()


def test_determinism() -> None:
    assert w.windows().equals(FRAME)
    assert not w.windows(seed="another seed").equals(FRAME)


def test_first_three_starts_are_pinned() -> None:
    assert FRAME["start"].head(3).to_list() == [1778062215, 1778177544, 1778221336]
    assert FRAME["hour"].head(3).to_list() == [10, 18, 6]


def test_even_and_holder_flags() -> None:
    assert FRAME["even"].to_list() == [i % 2 == 0 for i in range(183)]
    # R-045 (b) as amended 2026-11-13: every fourth window, 46 of them, all even (all in the half fetched first)
    holders = FRAME.filter(pl.col("holder_window"))["day_index"].to_list()
    assert holders == list(range(0, 183, 4)) and len(holders) == 46 and all(d % 2 == 0 for d in holders)


def test_holder_sampled_is_about_a_quarter() -> None:
    hits = sum(w.holder_sampled(f"address-{n}") for n in range(10000))
    assert 2300 < hits < 2700
    assert sum(w.holder_sampled(f"address-{n}", seed="x") for n in range(10000)) != hits


def test_holder_sampled_pinned() -> None:
    assert w.holder_sampled("addr-1") is True
    assert w.holder_sampled("addr-2") is False
