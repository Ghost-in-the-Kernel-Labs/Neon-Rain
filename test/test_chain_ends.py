"""R-049 (a) and (b): a launch's end is dead or alive at its fixed age, never rugged; the qualifying-swap rule is
TKH-06's. Every launch below is made by hand, with its expected label computed in the comment above it."""
from itertools import count

import polars as pl

from neonrain.chain import ends
from neonrain.tokenharness import price as px
from neonrain.tokenharness.market import check_token_market
from tkh_frames import market, swap

OBS = 605_800  # created 1000 + 7 days; the window of (b) is (519_400, 605_800] for h = 86_400
USD = [("SOL", 0, 1.0)]  # 1 USD a SOL: a swap's USD value is its quote amount, so 20.0 is exactly q_min


def curve(launch: str) -> list[tuple]:
    """One curve venue from the creation on."""
    return [("solana", launch, "C", "curve", 0, 1000, "SOL")]


KEYS = count()  # a key (chain, height, index) is unique on a chain, so each swap takes the next index


def big(time: int, launch: str) -> tuple:
    """A swap worth exactly q_min (20.0 USD): it qualifies on the active venue."""
    return swap(time, next(KEYS), "A", "buy", 100.0, 20.0, "C", launch=launch)


def dust(time: int, launch: str) -> tuple:
    """A swap worth 19.0 USD: under q_min."""
    return swap(time, next(KEYS), "A", "buy", 100.0, 19.0, "C", launch=launch)


NAMES = ["ALIVE_IN", "ALIVE_LAST", "ALIVE_DUST", "DEAD_EDGE", "DEAD_QUIET", "DEAD_NONE", "DEAD_DUST", "DEAD_POOL"]
SWAPS = [
    big(519_401, "ALIVE_IN"),  # ALIVE_IN: a qualifying swap one second inside (519_400, 605_800]: alive, end null
    big(605_800, "ALIVE_LAST"),  # ALIVE_LAST: one exactly at observed_until: alive, end null
    big(519_500, "ALIVE_DUST"), dust(600_000, "ALIVE_DUST"),  # ALIVE_DUST: the qualifying one is inside: alive
    big(519_400, "DEAD_EDGE"),  # DEAD_EDGE: exactly h before observed_until is outside the window: dead, end 519_400
    big(2_000, "DEAD_QUIET"),  # DEAD_QUIET: its last swap is long before the window: dead, end 2_000
    # DEAD_NONE: no swap ever: dead, end = created = 1_000
    big(2_000, "DEAD_DUST"), dust(600_000, "DEAD_DUST"),  # DEAD_DUST: dust is no life: dead, end 600_000 (any size)
    big(2_000, "DEAD_POOL"), big(600_000, "DEAD_POOL"),  # DEAD_POOL: see its venues; the second swap is on the curve
]
VENUES = [row for name in NAMES for row in curve(name)]


def labelled(q_min: float = ends.Q_MIN, h: int = ends.H) -> pl.DataFrame:
    """The launches above, labelled; each swap of DEAD_POOL's second is on venue C after the pool P became active."""
    launches = [("solana", name, 1000, None, "alive", OBS) for name in NAMES]
    venues = VENUES + [("solana", "DEAD_POOL", "P", "pool", 1, 50_000, "SOL")]
    made = market(launches, venues, SWAPS, quote_usd=USD)
    check_token_market(made)
    return ends.ends(made.launches, made.venues, made.swaps, made.quote_usd, q_min, h)


def row(frame: pl.DataFrame, name: str) -> tuple[int | None, str]:
    """The (end, end_kind) of one launch."""
    (found,) = frame.filter(pl.col("launch_id") == name).select("end", "end_kind").rows()
    return found


def test_alive_by_a_qualifying_swap_inside_the_last_h_and_dead_otherwise() -> None:
    frame = labelled()
    assert row(frame, "ALIVE_IN") == (None, "alive")
    assert row(frame, "ALIVE_LAST") == (None, "alive")
    assert row(frame, "DEAD_EDGE") == (519_400, "dead")
    assert row(frame, "DEAD_QUIET") == (2_000, "dead")


def test_a_launch_with_no_swap_ever_is_dead_at_its_creation() -> None:
    assert row(labelled(), "DEAD_NONE") == (1_000, "dead")


def test_a_dust_swap_keeps_nothing_alive_and_is_the_end_of_a_dead_launch() -> None:
    frame = labelled()
    assert row(frame, "DEAD_DUST") == (600_000, "dead")
    assert row(frame, "ALIVE_DUST") == (None, "alive")  # alive by its qualifying swap, not by the dust one


def test_a_swap_on_a_venue_that_is_not_active_keeps_nothing_alive_but_is_the_end() -> None:
    # the curve C is replaced by the pool P at 50_000: the swap at 600_000 on C does not qualify
    assert row(labelled(), "DEAD_POOL") == (600_000, "dead")


def test_a_smaller_q_min_lets_dust_keep_a_launch_alive_and_a_shorter_h_kills_one() -> None:
    assert row(labelled(q_min=0.0), "DEAD_DUST") == (None, "alive")
    assert row(labelled(h=1_000), "ALIVE_IN") == (519_401, "dead")  # (604_800, 605_800] holds none of its swaps


def test_nothing_is_rugged_and_the_counts_say_so() -> None:
    frame = labelled()
    assert "rugged" not in frame["end_kind"].to_list()
    # alive: ALIVE_IN, ALIVE_LAST, ALIVE_DUST; dead: the other five
    assert ends.end_counts(frame) == {"alive": 3, "dead": 5, "rugged": 0}
    assert frame.columns == ["chain", "launch_id", "created", "end", "end_kind", "observed_until"]


# The qualifying rule here is written again, not imported (chain may import nothing of ours): it must give TKH-06's.
TKH_VENUES = [("solana", "L1", "C", "curve", 0, 1000, "SOL"), ("solana", "L1", "P", "pool", 1, 2000, "USDC"),
              ("solana", "L1", "S", "pool", 2, 3000, "OTHER")]
TKH_USD = [("SOL", 900, 100.0), ("SOL", 1500, 200.0), ("USDC", 2050, 1.0)]


def test_the_qualifying_rule_gives_the_same_swaps_and_prices_as_the_token_harness() -> None:
    swaps = [
        swap(1100, 0, "A", "buy", 1000.0, 2.0, "C"),  # 200 USD on the active curve: qualifies
        swap(1200, 0, "B", "buy", 10.0, 0.19, "C"),  # 19 USD: dust
        swap(1300, 0, "B", "buy", 10.0, 0.2, "C"),  # exactly 20 USD: qualifies
        swap(1500, 1, "C", "sell", 1000.0, 2.0, "C"),  # the quote rate changes at 1500: 400 USD
        swap(1900, 0, "D", "buy", 10.0, 1000.0, "P"),  # the pool before it is active
        swap(2010, 0, "E", "buy", 100.0, 500.0, "P"),  # active, but no USDC rate yet
        swap(2060, 0, "F", "sell", 100.0, 1.0, "C"),  # the curve after the migration
        swap(2100, 0, "G", "buy", 100.0, 50.0, "P"),  # active pool, 50 USD
        swap(3100, 0, "H", "buy", 100.0, 50.0, "S"),  # active, quote asset without any rate
    ]
    made = market([("solana", "L1", 1000, None, "alive", 9000)], TKH_VENUES, swaps, quote_usd=TKH_USD)
    check_token_market(made)
    (theirs,) = px.launches(made)
    mine = ends.qualifying_swaps(made.swaps, made.venues, made.quote_usd, ends.Q_MIN)
    assert mine["qualifies"].to_list() == [trade.qualifies for trade in theirs.trades]
    assert mine["price"].to_list() == [trade.price for trade in theirs.trades]
    assert sum(trade.qualifies for trade in theirs.trades) == 4  # the test sees both kinds of swap
