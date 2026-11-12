"""The synthetic token market's Run, enter, exits, triggered, traits, actors and placed by hand (TKH-24, TKH-25,
R-015d): small inputs, each event, balance and boundary checked against a value worked out on paper."""
import math

import numpy as np
import pytest

from neonrain.tokenharness import synthetic
from neonrain.tokenharness.synthetic import (BASE_HEIGHT, BURN, EXCHANGES, FAST, SLOW, Actor, Position, Run,
                                             TokenMarketConfig, Truth)

CONFIG = TokenMarketConfig()


def run_at(created: float = 100.0, chain: synthetic.Chain = FAST) -> Run:
    return Run("T000", created, CONFIG, chain, "alive")


class Stub:
    """A generator that gives the draws a test names: `draw` for random(), `args` records each normal()."""

    def __init__(self, draw: float = 0.5) -> None:
        self.draw, self.args = draw, []

    def integers(self, low: int, high: int | None = None) -> int:
        return 0 if high is None else 1

    def random(self) -> float:
        return self.draw

    def uniform(self, low: float, high: float) -> float:
        return 0.5

    def normal(self, mean: float, sd: float) -> float:
        self.args.append((mean, sd))
        return 0.0


def test_a_new_run_holds_the_supply_on_its_curve_and_no_end() -> None:
    run = run_at()
    assert run.end is None
    assert run.balances == {"T000-curve": CONFIG.supply}
    assert run.events == [(100.0, None, None, "T000-curve", CONFIG.supply, 0.0, None)]


def test_an_event_at_the_last_ones_time_goes_a_twentieth_of_a_second_after() -> None:
    run = run_at()
    assert run.record(100.0, (None, None, "x", 1.0, 0.0, None)) == pytest.approx(100.05)
    assert run.record(50.0, (None, None, "x", 1.0, 0.0, None)) == pytest.approx(100.10)


def test_a_transfer_moves_the_balances_and_records_no_quote() -> None:
    run = run_at()
    run.move(200.0, "T000-curve", "x", 10.0)
    assert run.balances == {"T000-curve": CONFIG.supply - 10.0, "x": 10.0}
    run.move(300.0, "T000-curve", "x", 7.0)
    assert run.balances["x"] == 17.0
    assert run.events[-1] == (300.0, None, "T000-curve", "x", 7.0, 0.0, None)


def test_a_buy_gives_the_holder_its_tokens_and_a_swap_event() -> None:
    run = run_at()
    tokens = run.buy(200.0, "a", 1.0)
    assert run.balances["a"] == tokens
    assert run.events[-1][:2] == (200.0, "buy") and run.events[-1][5] == 1.0


def test_the_curve_migrates_at_exactly_the_threshold_one_second_after_the_buy() -> None:
    run = run_at()
    run.buy(200.0, "a", 34.9)
    assert run.migrated is None
    run = run_at()
    run.buy(200.0, "a", 35.0)  # y - 30 is exactly 35.0
    assert run.migrated == len(run.events) - 1
    assert run.events[run.migrated][0] == pytest.approx(201.0)


def test_a_migration_empties_the_curve_into_the_pool() -> None:
    run = run_at()
    run.buy(200.0, "a", 40.0)
    curve, pool = "T000-curve", "T000-pool"
    event = run.events[run.migrated]
    assert event[1:4] == (None, curve, pool)
    assert run.balances[curve] == 0.0
    assert math.isclose(sum(run.balances.values()), CONFIG.supply)
    assert run.balances[pool] == event[4] and (run.account, run.venue) == (pool, pool)


def traded(draw: float) -> tuple[Run, Position, float]:
    run = run_at()
    actor = Actor("actor000", ("ad",), True, (2.0, 0.5, 100.0))
    synthetic.enter(run, Stub(draw), 200.0, (actor, actor.traits))
    swap = next(e for e in run.events if e[1] == "buy")
    return run, run.positions["actor000"], swap[4]


def test_an_entry_with_no_side_transfer_keeps_all_its_tokens() -> None:
    run, position, tokens = traded(0.5)
    assert position.tokens == tokens and position.cost == 1.0 / tokens and position.opened == 200.0
    assert run.events[-1][1] == "buy"


def test_a_deposit_sends_half_the_tokens_to_an_exchange_just_after_the_buy() -> None:
    run, position, tokens = traded(0.02)
    assert run.events[-1] == (pytest.approx(200.1), None, "ad", EXCHANGES[0], tokens / 2, 0.0, None)
    assert position.tokens == tokens / 2 and run.balances["ad"] == tokens / 2


def test_a_burn_sends_a_tenth_of_the_tokens_to_the_burn_address() -> None:
    run, position, tokens = traded(0.035)
    assert run.events[-1] == (pytest.approx(200.1), None, "ad", BURN, tokens / 10, 0.0, None)
    assert position.tokens == tokens - tokens / 10 and run.balances["ad"] == tokens - tokens / 10


def test_the_deposit_and_burn_draws_are_open_at_their_upper_edges() -> None:
    run, _, _ = traded(CONFIG.deposit)  # exactly the deposit chance: a burn, not a deposit
    assert run.events[-1][3] == BURN
    run, position, tokens = traded(CONFIG.deposit + CONFIG.burn)  # exactly deposit + burn: neither
    assert run.events[-1][1] == "buy" and position.tokens == tokens


def exit_run() -> Run:
    run = Run("T000", 0.0, CONFIG, FAST, "alive")
    run.x, run.y = 1e6, 1e3
    for name in ("a", "b"):
        run.balances[name] = 1.0
        run.positions[name] = Position(name, 1.0, 1.0, (1e9, 1e9, 1e9), 0.0)
    return run


def test_every_triggered_actor_sells_a_fifth_of_a_second_after_the_one_before() -> None:
    run = exit_run()
    synthetic.exits(run, 1000.0)
    sells = [e for e in run.events if e[1] == "sell"]
    assert [e[0] for e in sells] == pytest.approx([1000.2, 1000.4])
    assert [e[2] for e in sells] == ["a", "b"] and run.positions == {}


@pytest.mark.parametrize("traits", [(2.0, 0.1, 1.0), (9.0, 2.0, 1.0)])
def test_a_multiple_exactly_at_the_sell_point_or_the_breakpoint_triggers(traits: tuple) -> None:
    run = run_at()
    run.x, run.y = 1.0, 2.0  # the spot price is exactly 2
    run.positions["a"] = Position("a", 1.0, 1.0, traits, 0.0)
    assert synthetic.triggered(run) == "a"


def test_a_multiple_between_the_sell_point_and_the_breakpoint_triggers_nothing() -> None:
    run = run_at()
    run.x, run.y = 1.0, 2.0
    run.positions["a"] = Position("a", 1.0, 1.0, (2.5, 1.5, 1.0), 0.0)
    assert synthetic.triggered(run) is None


def test_a_patience_is_log_normal_about_its_median_and_spread() -> None:
    rng = Stub()
    config = TokenMarketConfig(patience=(1000.0, 0.25))
    assert synthetic.traits(rng, config)[2] == 1.0  # exp of the stub's draw, 0
    assert rng.args[-1] == (math.log(1000.0), 0.25)


def test_an_actor_is_stable_only_below_the_stable_share() -> None:
    config = TokenMarketConfig(actors=1)
    assert synthetic.actors(Stub(config.pi_stable), config)[0].stable is False
    assert synthetic.actors(Stub(config.pi_stable - 0.01), config)[0].stable is True


def test_each_chains_events_are_stamped_by_that_chain_from_an_hour_before_the_start() -> None:
    config = TokenMarketConfig()
    runs = [Run("T000", config.start + 120.0, config, FAST, "alive"),
            Run("T001", config.start + 240.0, config, SLOW, "alive")]
    for run in runs:
        run.move(run.created + 100.0, run.account, "x", 1.0)
    truth = Truth({}, frozenset(), {}, {}, {}, {}, {})
    places = synthetic.placed(runs, np.random.default_rng(1), config, truth)
    assert set(truth.corrected) == {"fast", "slow"}
    for run, chain_places in zip(runs, places):
        for event, place in zip(run.events, chain_places):
            assert place[1] == BASE_HEIGHT + int((event[0] - (config.start - 3600)) // run.chain.block)
