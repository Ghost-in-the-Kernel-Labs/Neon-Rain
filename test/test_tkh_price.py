"""TKH-06: the price path, per venue, from qualifying swaps, in USD; the death price."""
from neonrain.tokenharness import price as px
from neonrain.tokenharness.market import check_token_market
from tkh_frames import market, swap

VENUES = [("solana", "L1", "C", "curve", 0, 1000, "SOL"), ("solana", "L1", "P", "pool", 1, 2000, "USDC")]
USD = [("SOL", 900, 100.0), ("SOL", 1500, 200.0), ("USDC", 2050, 1.0)]


def launch(swaps: list[tuple], end: int | None = None, kind: str = "alive", q_min: float = px.Q_MIN) -> px.Launch:
    """The one launch of a checked market of these swaps."""
    made = market([("solana", "L1", 1000, end, kind, 9000)], VENUES, swaps, quote_usd=USD)
    check_token_market(made)
    (only,) = px.launches(made, q_min)
    return only


def test_a_price_is_quote_over_tokens_times_the_quote_assets_usd_at_the_swaps_second() -> None:
    found = launch([swap(1100, 0, "A", "buy", 1000.0, 2.0, "C"), swap(1500, 0, "A", "buy", 1000.0, 2.0, "C")])
    assert [trade.price for trade in found.trades] == [2.0 / 1000.0 * 100.0, 2.0 / 1000.0 * 200.0]
    assert px.price_at(found, 1499) == 0.2 and px.price_at(found, 1500) == 0.4


def test_a_swap_whose_quote_asset_has_no_usd_price_has_none_and_does_not_qualify() -> None:
    found = launch([swap(1100, 0, "A", "buy", 10.0, 1.0, "C"), swap(2010, 0, "B", "buy", 100.0, 500.0, "P")])
    assert found.trades[1].price is None and not found.trades[1].qualifies
    assert px.price_at(found, 2010) == 10.0  # the curve's last price stands


def test_the_price_is_undefined_before_the_first_qualifying_swap() -> None:
    found = launch([swap(1100, 0, "A", "buy", 1000.0, 2.0, "C")])
    assert px.price_at(found, 1099) is None and px.price_at(found, 1100) == 0.2


def test_dust_under_q_min_makes_no_price_and_q_min_zero_lets_it() -> None:
    swaps = [swap(1100, 0, "A", "buy", 1000.0, 2.0, "C"), swap(1200, 0, "B", "buy", 10.0, 0.19, "C")]
    assert launch(swaps).trades[1].price == 0.19 / 10.0 * 100.0  # 19 USD: priced, not qualifying
    assert px.price_at(launch(swaps), 1300) == 0.2
    assert px.price_at(launch(swaps, q_min=0.0), 1300) == 0.19 / 10.0 * 100.0


def test_the_last_print_by_key_in_a_second_is_the_price() -> None:
    swaps = [swap(1100, 1, "A", "buy", 1000.0, 2.0, "C"), swap(1100, 2, "B", "buy", 1000.0, 3.0, "C"),
             swap(1100, 3, "C", "buy", 1000.0, 2.5, "C")]
    assert px.price_at(launch(swaps), 1100) == 2.5 / 1000.0 * 100.0


def test_a_swap_on_a_venue_not_active_moves_no_price_and_the_migration_makes_no_jump() -> None:
    swaps = [swap(1100, 0, "A", "buy", 1000.0, 2.0, "C"), swap(2060, 0, "B", "sell", 100.0, 1.0, "C"),
             swap(2100, 0, "C", "buy", 100.0, 50.0, "P")]
    found = launch(swaps)
    assert [trade.qualifies for trade in found.trades] == [True, False, True]
    assert px.price_at(found, 2000) == 0.2 and px.price_at(found, 2099) == 0.2  # the curve's price until the pool's
    assert px.price_at(found, 2100) == 50.0 / 100.0 * 1.0


def test_a_pool_swap_before_the_migration_is_on_a_venue_not_yet_active() -> None:
    found = launch([swap(1100, 0, "A", "buy", 1000.0, 2.0, "C"), swap(1900, 0, "B", "buy", 10.0, 1000.0, "P")])
    assert not found.trades[1].qualifies


def test_a_rug_prices_at_zero_from_its_end_and_a_dead_launch_at_its_last_price() -> None:
    swaps = [swap(1100, 0, "A", "buy", 1000.0, 2.0, "C"), swap(1500, 0, "B", "buy", 1000.0, 2.0, "C")]
    rugged = launch(swaps, 1500, "rugged")
    assert px.price_at(rugged, 1499) == 0.2 and px.price_at(rugged, 1500) == 0.0 and px.price_at(rugged, 8000) == 0.0
    dead = launch(swaps, 1500, "dead")
    assert px.price_at(dead, 1500) == 0.4 and px.price_at(dead, 8000) == 0.4  # P(e) includes the print at e


def test_the_active_venue_and_its_quote_in_usd() -> None:
    found = launch([swap(1100, 0, "A", "buy", 1000.0, 2.0, "C")])
    series = px.usd_series(market([("solana", "L1", 1000, None, "alive", 9000)], VENUES, quote_usd=USD).quote_usd)
    assert px.active(found.venues, 999) is None and px.active(found.venues, 2000).venue_id == "P"
    assert px.active_usd(found, series, 1999) == 200.0
    assert px.active_usd(found, series, 2000) is None and px.active_usd(found, series, 2050) == 1.0


def test_a_quote_asset_with_no_usd_rows_has_no_price() -> None:
    series = px.usd_series(market([("solana", "L1", 1000, None, "alive", 9000)], VENUES, quote_usd=USD).quote_usd)
    assert px.usd_at(series, "BONK", 5000) is None and px.usd_at(series, "SOL", 5000) == 200.0
    own = [px.Venue(1000, "C", "BONK")]
    found = px.trade(swap(1100, 0, "A", "buy", 10.0, 1.0, "C")[2:], own, series, px.Q_MIN)
    assert found.price is None and not found.qualifies


def test_the_usd_series_is_sorted_by_time_per_asset_whatever_the_frames_order() -> None:
    rows = [("USDC", 30, 3.0), ("SOL", 20, 2.0), ("USDC", 10, 1.0), ("SOL", 40, 4.0), ("SOL", 10, 1.5)]
    series = px.usd_series(market([("solana", "L1", 1000, None, "alive", 9000)], VENUES, quote_usd=rows).quote_usd)
    assert series.times == {"SOL": [10, 20, 40], "USDC": [10, 30]}
    assert series.usd == {"SOL": [1.5, 2.0, 4.0], "USDC": [1.0, 3.0]}


def test_active_usd_before_the_first_venue_is_none() -> None:
    series = px.usd_series(market([("solana", "L1", 1000, None, "alive", 9000)], VENUES, quote_usd=USD).quote_usd)
    found = launch([swap(1100, 0, "A", "buy", 1000.0, 2.0, "C")])
    assert px.active_usd(found, series, 999) is None and px.active_usd(found, series, 1000) == 100.0


def test_a_swap_worth_exactly_q_min_qualifies() -> None:
    found = launch([swap(1100, 0, "A", "buy", 10.0, 1.0, "C")], q_min=100.0)  # 1.0 × 100.0 USD
    assert found.trades[0].qualifies
    assert not launch([swap(1100, 0, "A", "buy", 10.0, 1.0, "C")], q_min=100.5).trades[0].qualifies


def test_swaps_are_in_place_order_whatever_the_frames_order() -> None:
    rows = [("solana", "L1", 1100, 50, 2, "A", "buy", 1000.0, 2.0, "C"),
            ("solana", "L1", 1100, 50, 1, "B", "buy", 1000.0, 3.0, "C"),
            ("solana", "L1", 1100, 40, 3, "C", "buy", 1000.0, 4.0, "C"),
            ("solana", "L1", 1200, 60, 0, "D", "buy", 1000.0, 5.0, "C")]
    found = launch(rows[::-1])
    assert [trade.holder_id for trade in found.trades] == ["C", "B", "A", "D"]
    assert [trade.holder_id for trade in launch(rows).trades] == ["C", "B", "A", "D"]


def test_launches_come_sorted_by_chain_then_launch_id_and_one_without_swaps_has_none() -> None:
    rows = [("solana", "B", 1000, None, "alive", 9000), ("evm", "C", 1000, None, "alive", 9000),
            ("solana", "A", 1000, None, "alive", 9000), ("evm", "A", 1000, None, "alive", 9000)]
    venues = [(chain, name, "C", "curve", 0, 1000, "SOL") for chain, name, *_ in rows]
    found = px.launches(market(rows, venues, quote_usd=USD))
    assert [(one.chain, one.launch_id) for one in found] == [("evm", "A"), ("evm", "C"), ("solana", "A"),
                                                              ("solana", "B")]
    assert all(one.trades == [] for one in found)
