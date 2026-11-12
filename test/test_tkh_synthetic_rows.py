"""The synthetic token market's row writers on small hand-made inputs (TKH-02, TKH-03, TKH-24, TKH-25):
`stamped` (a chain's raw block times through running_time), `launch_rows` and `quote_rows`."""
import math

import numpy as np

from neonrain.tokenharness.synthetic import (BASE_HEIGHT, FAST, Chain, Run, TokenMarketConfig, launch_rows,
                                             quote_rows, stamped)

B = BASE_HEIGHT


class Draws:
    """A stand-in generator whose `random(n)` gives the draws it was handed (n of them)."""

    def __init__(self, values: list[float]) -> None:
        self.values = values

    def random(self, n: int) -> np.ndarray:
        assert n == len(self.values)
        return np.array(self.values)


def test_stamped_heights_floor_and_origin() -> None:
    chain = Chain("t", 10.0, "q", 0.25, 0.25)
    # before the origin the height floors down (a truncation would merge it with block 0)
    places, count = stamped(chain, [-5.0, 1.0], Draws([0.0, 0.9]), 0)
    assert places == [(-10, B - 1, 0), (0, B, 0)] and count == 0
    # a nonzero origin is subtracted, not added
    places, _ = stamped(chain, [101.0, 111.0], Draws([0.0, 0.9]), 100)
    assert places == [(100, B, 0), (110, B + 1, 0)]
    # the division floors: 1.0 // 0.1 is 9, where 1.0 / 0.1 rounds up to 10
    places, _ = stamped(Chain("t", 0.1, "q", 0.0, 0.0), [1.0], Draws([0.9]), 0)
    assert places[0][1] == B + 9


def test_stamped_missing_backward_and_extra_predecessor() -> None:
    chain = Chain("t", 10.0, "q", 0.25, 0.25)
    # block k of origin 100 starts at 100 + 10k; B7 has no event, so its predecessor row is written for B8
    taus = [101.0, 101.5, 102.0, 111.0, 121.0, 131.0, 141.0, 151.0, 161.0, 181.0]
    # B0 never altered (draw 0), B1 missing, B2 at the missing bound (backward), B3 at the backward bound (normal),
    # B4 normal, B5 backward, B6 missing, B8 missing
    draws = Draws([0.0, 0.1, 0.25, 0.5, 0.9, 0.3, 0.1, 0.1])
    places, count = stamped(chain, taus, draws, 100)
    heights = [B, B, B, B + 1, B + 2, B + 3, B + 4, B + 5, B + 6, B + 8]
    # B2's raw time is B1's start less 1 (109), above the running maximum 100 that B1 (missing) kept; B8 takes the
    # extra B7 row's 170
    times = [100, 100, 100, 100, 109, 130, 140, 140, 140, 170]
    index = [0, 1, 2, 0, 0, 0, 0, 0, 0, 0]
    assert places == list(zip(times, heights, index))
    assert count == 4  # B1, B5, B6, B8 (B2's 109 is its own raw time)


def test_stamped_index_counts_within_a_block_and_resets() -> None:
    chain = Chain("t", 10.0, "q", 0.0, 0.0)
    places, count = stamped(chain, [1.0, 2.0, 3.0, 4.0, 11.0, 12.0, 21.0], Draws([0.9, 0.9, 0.9]), 0)
    assert [p[2] for p in places] == [0, 1, 2, 3, 0, 1, 0]
    assert [p[1] for p in places] == [B, B, B, B, B + 1, B + 1, B + 2] and count == 0


def a_run(fate: str, end: float | None) -> Run:
    run = Run("T000", 10.0, TokenMarketConfig(), FAST, fate)
    run.buy(10.5, "holder", 1.0)
    run.sell(11.0, "holder", 100.0)
    run.end = end
    return run


PLACES = [(10, B, 0), (20, B + 1, 0), (35, B + 2, 0)]


def rows(run: Run, labels: list | None = None) -> dict[str, list]:
    out: dict[str, list] = {name: [] for name in ("launches", "venues", "swaps", "transfers", "labels")}
    out["labels"] = list(labels or [])
    launch_rows(run, PLACES, out)
    return out


def test_launch_rows_end_by_fate() -> None:
    age = TokenMarketConfig().age
    assert len(a_run("alive", None).events) == len(PLACES)
    assert rows(a_run("alive", None))["launches"] == [("fast", "T000", 10, None, "alive", 10 + age)]
    # a rugged launch ends at its last event; a dead one at its end, rounded up, or its last event if later
    assert rows(a_run("rugged", 36.5))["launches"] == [("fast", "T000", 10, 35, "rugged", 10 + age)]
    assert rows(a_run("dead", 40.2))["launches"] == [("fast", "T000", 10, 41, "dead", 10 + age)]
    assert rows(a_run("dead", 12.0))["launches"][0][3] == 35


def test_launch_rows_swaps_name_the_holder_and_labels_append() -> None:
    out = rows(a_run("alive", None), labels=[("fast", "x", "exchange")])
    assert [s[5:7] for s in out["swaps"]] == [("holder", "buy"), ("holder", "sell")]
    assert [s[2:5] for s in out["swaps"]] == [(20, B + 1, 0), (35, B + 2, 0)]
    assert len(out["transfers"]) == 3
    assert out["labels"] == [("fast", "x", "exchange"), ("fast", "T000-curve", "pool"), ("fast", "T000-pool", "pool")]


def test_quote_rows_grid_and_start() -> None:
    config = TokenMarketConfig()
    first = config.start - 3600
    for until, last, n in ((first + 120, first + 120, 3), (first + 119, first + 60, 2)):
        got = quote_rows(np.random.default_rng(1), config, until)
        assert len(got) == n * len(config.chains)
        for i, chain in enumerate(config.chains):
            part = got[i * n:(i + 1) * n]
            assert {r[0] for r in part} == {chain.quote_asset}
            assert [r[1] for r in part] == list(range(first, last + 1, 60))
            assert part[0][2] == config.usd[0]  # the walk starts at the first USD price
            assert all(math.isfinite(r[2]) and r[2] != config.usd[0] for r in part[1:])
