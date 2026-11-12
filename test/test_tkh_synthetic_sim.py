"""The synthetic token market's trading loop (TKH-24, TKH-25), one function at a time on small inputs: `step`'s five
kinds, `following`'s gaps and stops, `due`, `simulate`'s clocks, end and fate, `plan`'s fate cut-offs and keys, and what
`build` keeps. A scripted generator gives each draw its value, so a boundary (a draw equal to a cut-off, a clock equal
to the end) is hit exactly; `Bounded` and `Scripted` stop a loop that no longer advances."""
import math
from dataclasses import replace

import numpy as np
import polars as pl
import pytest

from neonrain.tokenharness import synthetic as sy
from neonrain.tokenharness.market import LAUNCHES, TokenMarket
from neonrain.tokenharness.synthetic import Actor, Run, TokenMarketConfig, Truth

CREATED = 1000.0
QUIET = 1e9  # a gap no clock reaches
LIMIT = 100  # events a bounded run may hold


class Bounded(Run):
    """A Run that raises when its events pass LIMIT: a loop that never advances fails fast instead of hanging."""

    def record(self, tau: float, event: tuple) -> float:
        if len(self.events) > LIMIT:
            raise AssertionError("runaway loop: the run's events passed the bound")
        return super().record(tau, event)


class Scripted:
    """A generator whose draws are fixed: exponential(mean) is the mean, normal(mu, sigma) is mu, integers is 0, and
    random() is `draw`; it counts its calls so a loop that never advances is stopped."""

    def __init__(self, draw: float = 0.99) -> None:
        self.draw, self.calls = draw, 0

    def tick(self) -> None:
        self.calls += 1
        if self.calls > 2_000:
            raise AssertionError("runaway loop: too many draws")

    def exponential(self, mean: float) -> float:
        self.tick()
        return mean

    def normal(self, mu: float, sigma: float) -> float:
        self.tick()
        return mu

    def integers(self, low: int, high: int | None = None) -> int:
        self.tick()
        return 0

    def random(self) -> float:
        self.tick()
        return self.draw


BASE = TokenMarketConfig(snipes=0, age=1000, top_mean=QUIET, end_mean=QUIET, buy=(QUIET, 0.0, 0.0, 20.0),
                         dust=(QUIET, 0.05, 3.0), noise=(QUIET, math.log(0.05), 0.0), dev=(5.0, QUIET, 0.1))
# a small, quiet config: no snipes, nothing arrives unless a test sets a gap for it


def run_of(cfg: TokenMarketConfig, fate: str = "alive") -> Bounded:
    return Bounded("T000", CREATED, cfg, sy.FAST, fate)


def actor(name: str = "actor000", traits: sy.Traits = (1e9, 0.0, 1e9)) -> Actor:
    return Actor(name, (name + "x0",), True, traits)


def swaps(run: Run) -> list[tuple]:
    return [e for e in run.events if e[1] is not None]


# due


def test_due_with_no_position_is_infinity_and_no_actor() -> None:
    assert sy.due(run_of(BASE)) == (math.inf, "")


def test_due_is_the_earliest_patience_and_its_actor() -> None:
    run = run_of(BASE)
    run.positions["b"] = sy.Position("bx", 1.0, 1.0, (9.0, 0.0, 50.0), 10.0)
    run.positions["a"] = sy.Position("ax", 1.0, 1.0, (9.0, 0.0, 70.0), 0.0)
    assert sy.due(run) == (60.0, "b")


# step


def test_step_buy_enters_a_waiting_actor() -> None:
    run, rng = run_of(BASE), Scripted()
    sy.step(run, rng, [(actor(), (1e9, 0.0, 1e9))], "buy", CREATED + 5, 0.0)
    assert set(run.positions) == {"actor000"}
    assert [e[1] for e in swaps(run)] == ["buy"]


def test_step_buy_with_nobody_waiting_does_nothing() -> None:
    run, rng = run_of(BASE), Scripted()
    run.positions["actor000"] = sy.Position("x", 1.0, 1.0, (1e9, 0.0, 1e9), CREATED)
    sy.step(run, rng, [(actor(), (1e9, 0.0, 1e9))], "buy", CREATED + 5, 0.0)
    assert swaps(run) == []


def test_step_dust_prints_a_buy_by_the_noise_address() -> None:
    run, rng = run_of(BASE), Scripted()
    sy.step(run, rng, [], "dust", CREATED + 5, 0.0)
    assert [(e[1], e[2], e[3]) for e in swaps(run)] == [("buy", "T000-curve", "T000-noise")]
    assert run.positions == {}


@pytest.mark.parametrize("draw, held, side", [
    (0.9, 50.0, "sell"),  # a draw above one half, tokens held: sells (a held test that is always zero buys)
    (0.5, 50.0, "sell"),  # a draw of exactly one half is not below it
    (0.4, 50.0, "buy"),
    (0.9, 0.5, "sell"),  # a balance of under one token is still held
    (0.9, 0.0, "buy"),
])
def test_step_noise_is_a_buy_or_a_sell_of_what_is_held(draw: float, held: float, side: str) -> None:
    run, rng = run_of(BASE), Scripted(draw)
    run.balances["T000-noise"] = held
    sy.step(run, rng, [], "noise", CREATED + 5, 0.0)
    assert [e[1] for e in swaps(run)] == [side]


def test_step_noise_sell_is_capped_by_the_balance() -> None:
    run, rng = run_of(BASE), Scripted(0.9)
    run.balances["T000-noise"] = 0.25
    sy.step(run, rng, [], "noise", CREATED + 5, 0.0)
    assert swaps(run)[0][4] == 0.25


def test_step_timeout_sells_the_position_that_is_due() -> None:
    run, rng = run_of(BASE), Scripted()
    run.buy(CREATED + 1, "ax", 5.0)
    held = run.balances["ax"]
    run.positions["a"] = sy.Position("ax", held, 1.0, (1e9, 0.0, 10.0), CREATED)
    sy.step(run, rng, [], "timeout", CREATED + 20, 0.0)
    assert run.positions == {}
    assert swaps(run)[-1][1:5] == ("sell", "ax", "T000-curve", held)


@pytest.mark.parametrize("held, chunk, sold", [
    (120.0, 100.0, 120.0),  # under one and a half chunks: the rest in one
    (150.0, 100.0, 100.0),  # exactly one and a half chunks: a chunk
    (1000.0, 100.0, 100.0),
    (100.0, 100.0, 100.0),
    (59.0, 40.0, 59.0),
])
def test_step_dev_sells_a_chunk_or_the_rest(held: float, chunk: float, sold: float) -> None:
    run, rng = run_of(BASE), Scripted()
    run.balances["T000-dev"] = held
    sy.step(run, rng, [], "dev", CREATED + 5, chunk)
    assert swaps(run)[-1][1:5] == ("sell", "T000-dev", "T000-curve", sold)


# following


@pytest.mark.parametrize("kind, gap", [("buy", 111.0), ("dust", 222.0), ("dev", 333.0), ("noise", 444.0)])
def test_following_adds_the_kinds_own_gap(kind: str, gap: float) -> None:
    cfg = replace(BASE, buy=(111.0, 0.0, 0.0, 20.0), dust=(222.0, 0.05, 3.0), dev=(5.0, 333.0, 0.1),
                 noise=(444.0, 0.0, 0.0))
    run = run_of(cfg)
    run.balances["T000-dev"] = 10.0
    assert sy.following(run, Scripted(), kind, 1000.0, 1e12) == 1000.0 + gap


def test_following_buy_stops_at_the_top() -> None:
    run = run_of(replace(BASE, buy=(5.0, 0.0, 0.0, 20.0)))
    assert sy.following(run, Scripted(), "buy", 10.0, 15.0) == math.inf  # lands exactly on the top
    assert sy.following(run, Scripted(), "buy", 10.0, 15.5) == 15.0


def test_following_dev_stops_when_out_of_tokens() -> None:
    run = run_of(replace(BASE, dev=(5.0, 7.0, 0.1)))
    run.balances["T000-dev"] = 0.0
    assert sy.following(run, Scripted(), "dev", 10.0, 1e12) == math.inf
    run.balances["T000-dev"] = 0.5  # under one token is still some
    assert sy.following(run, Scripted(), "dev", 10.0, 1e12) == 17.0


# simulate


def test_simulate_runs_the_noise_clock_up_to_the_limit_for_an_alive_launch() -> None:
    # the limit is created + age - 600 = 1400; the noise clock is 0.5 s before it, past top + end (1200)
    run = run_of(replace(BASE, top_mean=100.0, end_mean=100.0, noise=(399.5, math.log(0.05), 0.0)))
    sy.simulate(run, Scripted(), [])
    assert [e[1] for e in swaps(run)] == ["buy", "buy"]  # the deployer's, then the noise address's
    assert swaps(run)[-1][0] == 1399.5
    assert run.end is None


def test_simulate_stops_at_the_limit_itself() -> None:
    run = run_of(replace(BASE, noise=(400.0, math.log(0.05), 0.0)))
    sy.simulate(run, Scripted(), [])
    assert [e[1] for e in swaps(run)] == ["buy"]  # only the deployer's: a clock on the limit does not fire


def test_simulate_a_dead_launch_ends_after_its_top() -> None:
    run = run_of(replace(BASE, top_mean=100.0, end_mean=100.0, noise=(399.5, math.log(0.05), 0.0)), "dead")
    top = sy.simulate(run, Scripted(), [])
    assert top == CREATED + 100.0
    assert [e[1] for e in swaps(run)] == ["buy"]  # the end, created + 200, is before the noise clock
    assert run.end == CREATED + 200.0


def test_simulate_deployers_first_buy_is_just_after_creation_and_migrates_a_second_later() -> None:
    run = run_of(replace(BASE, dev=(50.0, QUIET, 0.1), top_mean=0.0, end_mean=0.0), "dead")
    sy.simulate(run, Scripted(), [])
    assert [e[0] for e in run.events] == [CREATED, CREATED + 0.05, CREATED + 0.05 + 1.0]
    assert run.migrated == 2
    # the end is the top, before the events: the run's end is its last event's time
    assert run.end == CREATED + 0.05 + 1.0


def test_simulate_a_rugged_launch_hands_the_pool_to_the_deployer() -> None:
    run = run_of(replace(BASE, top_mean=100.0, end_mean=100.0), "rugged")
    sy.simulate(run, Scripted(), [])
    assert run.balances[run.account] == 0.0
    last = run.events[-1]
    assert last[1] is None and last[2] == "T000-curve" and last[3] == "T000-dev" and last[4] > 0
    assert run.balances["T000-dev"] == pytest.approx(last[4] + run.balances["T000-dev"] - last[4])
    assert run.end == last[0] == CREATED + 200.0


def test_simulate_dust_arrives_at_its_own_gap_and_repeats() -> None:
    run = run_of(replace(BASE, dust=(100.0, 0.05, 3.0)))
    sy.simulate(run, Scripted(), [])
    assert [e[0] for e in swaps(run)][1:] == [CREATED + 100.0, CREATED + 200.0, CREATED + 300.0]


def test_simulate_takes_the_earliest_clock_each_time() -> None:
    run = run_of(replace(BASE, noise=(50.0, math.log(0.05), 0.0), dust=(120.0, 0.05, 3.0)))
    sy.simulate(run, Scripted(0.4), [])
    # the limit is created + 400: noise at 50 to 350 (7 arrivals), dust at 120, 240 and 360 (3), the deployer's buy
    assert [e[0] for e in swaps(run)] == [CREATED + 0.05, *sorted(
        [CREATED + 50.0 * k for k in range(1, 8)] + [CREATED + 120.0 * k for k in range(1, 4)])]


def test_simulate_a_buy_clock_on_the_top_does_not_fire() -> None:
    run = run_of(replace(BASE, top_mean=200.0, buy=(200.0, 0.0, 0.0, 20.0)))
    sy.simulate(run, Scripted(), [(actor(), (1e9, 0.0, 1e9))])
    assert [e[1] for e in swaps(run)] == ["buy"]  # the deployer's alone


def test_simulate_a_buy_clock_before_the_top_fires() -> None:
    run = run_of(replace(BASE, top_mean=300.0, buy=(200.0, 0.0, 0.0, 20.0)))
    sy.simulate(run, Scripted(), [(actor(), (1e9, 0.0, 1e9))])
    assert [e[1] for e in swaps(run)] == ["buy", "buy"]
    assert run.positions["actor000"].opened == CREATED + 200.0


def test_simulate_snipes_buy_just_after_creation() -> None:
    run = run_of(replace(BASE, snipes=2))
    sy.simulate(run, Scripted(), [(actor("a"), (1e9, 0.0, 1e9)), (actor("b"), (1e9, 0.0, 1e9))])
    assert sorted(run.positions) == ["a", "b"]
    assert [round(e[0] - CREATED, 2) for e in swaps(run)] == [0.05, 0.3, 0.6]


def test_simulate_the_deployer_sells_after_the_top_in_chunks() -> None:
    run = run_of(replace(BASE, top_mean=100.0, dev=(5.0, 50.0, 0.4)))
    sy.simulate(run, Scripted(), [])
    sells = [e for e in swaps(run) if e[1] == "sell"]
    assert [e[0] for e in sells][:2] == [CREATED + 150.0, CREATED + 200.0]
    assert sells[0][4] == pytest.approx(0.4 * swaps(run)[0][4])


# plan


class Drawn:
    """A real generator whose first random() is `draw`."""

    def __init__(self, draw: float, seed: int = 3) -> None:
        self.real, self.draw = np.random.default_rng(seed), [draw]

    def random(self, size: int | None = None) -> float:
        return self.draw.pop(0) if self.draw else float(self.real.random(size))

    def __getattr__(self, name: str) -> object:
        return getattr(self.real, name)


def plan_one(draw: float, n: int = 3) -> tuple[Run, Truth]:
    cfg = TokenMarketConfig(age=700, span=3600, actors=40)
    everyone = sy.actors(np.random.default_rng(1), cfg)
    truth = Truth({}, frozenset(), {}, {}, {}, {}, {})
    return sy.plan(Drawn(draw), cfg, everyone, n, truth), truth


@pytest.mark.parametrize("draw, fate", [(0.0, "dead"), (0.2499, "dead"), (0.25, "rugged"), (0.4999, "rugged"),
                                         (0.5, "alive"), (0.99, "alive")])
def test_plan_fate_cut_offs(draw: float, fate: str) -> None:
    assert plan_one(draw)[0].fate == fate


def test_plan_keys_the_truth_by_chain_and_launch() -> None:
    run, truth = plan_one(0.9, n=7)
    key = f"{run.chain.name}:T007"
    assert run.launch_id == "T007"
    assert list(truth.top_time) == [key]
    assert truth.sell_point and all(k[1] == key for k in truth.sell_point)
    assert set(truth.sell_point) == set(truth.breakpoint) == set(truth.patience)


# build


@pytest.fixture  # per test: a module fixture runs build in the first test only, and mutmut credits build to it alone
def tiny() -> tuple[TokenMarketConfig, TokenMarket, Truth]:
    cfg = TokenMarketConfig(launches=len(LAUNCHES), actors=8, participants=(2, 4), age=900, span=1800)
    return cfg, *sy.build(cfg, 5)


def test_build_truth_holds_the_addresses_and_the_stable_actors(tiny: tuple) -> None:
    _, _, truth = tiny
    assert truth.addresses.keys() == {f"actor{n:03d}" for n in range(8)}
    assert all(isinstance(v, tuple) and v for v in truth.addresses.values())
    assert isinstance(truth.stable, frozenset)
    assert truth.stable <= truth.addresses.keys()


def test_build_labels_keep_the_launch_pools_and_add_the_exchanges_and_burn(tiny: tuple) -> None:
    cfg, market, _ = tiny
    labels = market.labels
    pools = set(labels.filter(pl.col("class") == "pool")["address"])
    assert {f"T{n:03d}-curve" for n in range(cfg.launches)} <= pools
    for chain in cfg.chains:
        mine = labels.filter(pl.col("chain") == chain.name)
        assert set(mine.filter(pl.col("class") == "exchange")["address"]) == set(sy.EXCHANGES)
        assert mine.filter(pl.col("class") == "burn")["address"].to_list() == [sy.BURN]


def test_build_frames_are_row_oriented_even_when_rows_equal_columns(tiny: tuple) -> None:
    cfg, market, _ = tiny
    assert market.launches.height == len(LAUNCHES) == cfg.launches
    assert market.launches.schema == pl.Schema(LAUNCHES)
    assert market.launches["launch_id"].sort().to_list() == [f"T{n:03d}" for n in range(cfg.launches)]
    assert market.launches["chain"].is_in(["fast", "slow"]).all()
