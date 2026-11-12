"""TKH-24 and TKH-25: the synthetic token market is deterministic byte for byte, passes check_token_market, and holds
the structure it plants: two chain shapes through the running maximum, curves migrating to pools, a quote walk,
stable and redrawn traits (sell point, breakpoint, patience), actors over several addresses, a top after which the
participants stop buying, a two-sided noise flow, dead and rugged launches, dust prints, exchange and burn addresses."""
import functools
import io

import polars as pl
import pytest

from neonrain.tokenharness import synthetic as sy
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket, check_token_market
from neonrain.tokenharness.synthetic import TokenMarketConfig, Truth


@functools.cache
def golden() -> tuple[TokenMarket, Truth]:
    return sy.build(TokenMarketConfig(), sy.GOLDENS_SEED)


def as_bytes(market: TokenMarket) -> list[bytes]:
    """Every frame written to Arrow IPC, and observed_until."""
    found = []
    for frame in market[:6]:
        sink = io.BytesIO()
        frame.write_ipc(sink)
        found.append(sink.getvalue())
    return [*found, str(market.observed_until).encode()]


def test_one_seed_gives_byte_identical_frames_and_truth() -> None:
    """TKH-24: the same config and seed, byte-identical output; another seed, another market."""
    config = TokenMarketConfig(launches=12)
    first, again = sy.build(config, 3), sy.build(config, 3)
    assert as_bytes(first[0]) == as_bytes(again[0]) and first[1] == again[1]
    assert as_bytes(sy.build(config, 4)[0])[2] != as_bytes(first[0])[2]


@pytest.mark.parametrize("seed", [sy.GOLDENS_SEED, 0, 1, 2])
def test_the_market_passes_the_layout_check(seed: int) -> None:
    market = golden()[0] if seed == sy.GOLDENS_SEED else sy.build(TokenMarketConfig(launches=20), seed)[0]
    check_token_market(market)


def test_two_chain_shapes_through_the_running_maximum() -> None:
    """Fast blocks of 0.4 s put several events in one second, ordered by key; the fast chain's missing and backward
    raw times were taken to the running maximum and counted; slow blocks are 12 s apart."""
    market, truth = golden()
    fast = market.transfers.filter(pl.col("chain") == "fast").sort("height", "index")
    assert fast["time"].is_sorted() and fast.select("time").is_duplicated().any()
    assert fast.select(pl.col("height").n_unique()).item() > fast.select(pl.col("time").n_unique()).item()
    assert truth.corrected["fast"] > 0 and truth.corrected["slow"] == 0
    assert set(market.launches["chain"]) == {"fast", "slow"}


def test_odd_blocks_are_counted_by_the_running_maximum() -> None:
    """A chain whose blocks miss their raw time, or step back a second, is taken through running_time: the count
    is positive and the times never fall."""
    taus = [100.0 + 0.7 * n for n in range(400)]
    for odd in (sy.Chain("odd", 0.4, "q", 0.5, 0.0), sy.Chain("odd", 0.4, "q", 0.0, 0.5)):
        places, count = sy.stamped(odd, taus, sy.np.random.default_rng(0), 0)
        times = [p[0] for p in places]
        assert count > 0 and times == sorted(times) and all(t <= tau for t, tau in zip(times, taus))


def test_curves_migrate_to_pools_and_the_quote_walks() -> None:
    market, _ = golden()
    venues = market.venues
    assert venues.filter(pl.col("order") == 0)["kind"].unique().to_list() == ["curve"]
    assert 0 < venues.filter(pl.col("kind") == "pool").height < market.launches.height
    quotes = market.quote_usd.sort("quote_asset", "time")
    steps = quotes.select(pl.col("time").diff().over("quote_asset")).drop_nulls().unique()
    assert steps.to_series().to_list() == [60] and quotes["usd"].n_unique() > 1000
    assert set(quotes["quote_asset"]) == {"fastq", "slowq"}


def test_stable_actors_keep_their_traits_and_the_rest_redraw() -> None:
    """A share π_stable of actors keep one sell point (above 1), breakpoint (below 1) and patience across launches;
    each actor trades 6 to 9 launches on average."""
    _, truth = golden()
    assert abs(len(truth.stable) / len(truth.addresses) - 0.5) < 0.1
    for planted in (truth.sell_point, truth.breakpoint, truth.patience):
        by_actor: dict[str, set[float]] = {}
        for (actor, _), value in planted.items():
            by_actor.setdefault(actor, set()).add(value)
        many = {actor for actor, values in by_actor.items() if len(values) > 1}
        assert many and not many & truth.stable  # only the redrawn actors have several values
    assert min(truth.sell_point.values()) > 1 and max(truth.breakpoint.values()) < 1
    assert 6 <= len(truth.sell_point) / len({a for a, _ in truth.sell_point}) <= 9
    assert 0.25 * tg.DEFAULTS.H < sorted(truth.patience.values())[len(truth.patience) // 2] < tg.DEFAULTS.H


def test_actors_split_over_several_addresses_that_trade() -> None:
    market, truth = golden()
    holders = set(market.swaps["holder_id"])
    split = [a for a in truth.addresses.values() if len(a) > 1 and sum(x in holders for x in a) > 1]
    assert len(split) > 10


def key() -> pl.Expr:
    return pl.format("{}:{}", "chain", "launch_id").alias("key")


def test_participants_stop_buying_at_the_planted_top_and_the_noise_flow_trades_on_both_sides() -> None:
    """After a launch's top time no actor buys (TKH-25's top hazard), while the noise address buys and sells to the
    launch's age; the tops are exponential with the config's mean, roughly."""
    market, truth = golden()
    tops = pl.DataFrame({"key": list(truth.top_time), "top": list(truth.top_time.values())})
    late = market.swaps.with_columns(key()).join(tops, on="key").filter(pl.col("time") > pl.col("top"))
    actors = late.filter(pl.col("holder_id").str.contains(r"^a\d{3}x"))
    assert actors.height > 0 and set(actors["side"]) == {"sell"}
    noise = late.filter(pl.col("holder_id").str.ends_with("-noise"))
    assert set(noise["side"]) == {"buy", "sell"} and noise.height > 1000
    ages = tops.join(market.launches.select(key(), "created"), on="key")
    mean = (ages["top"] - ages["created"]).mean()
    assert 0.5 * TokenMarketConfig().top_mean < mean < 1.5 * TokenMarketConfig().top_mean  # type: ignore[operator]


def test_dead_and_rugged_launches_end_as_planted() -> None:
    """A dead launch trades no more after its end; a rugged one's last transfer empties its venue's account."""
    market, _ = golden()
    ends = market.launches.filter(pl.col("end_kind") != "alive")
    assert set(ends["end_kind"]) == {"dead", "rugged"}
    for chain, launch, end, kind in ends.select("chain", "launch_id", "end", "end_kind").iter_rows():
        mine = market.transfers.filter((pl.col("chain") == chain) & (pl.col("launch_id") == launch))
        assert mine["time"].max() <= end
        if kind == "rugged":
            last = mine.sort("time", "height", "index").row(-1, named=True)
            assert last["time"] == end and last["to_id"] == f"{launch}-dev" and last["from_id"].startswith(launch)


def test_dust_prints_exchanges_and_burns_are_present() -> None:
    """Dust prints are buys under q_min = 20 USD at three times the spot price, by the launch's noise address, so no
    dust balance exists; a few holders send tokens to an exchange or the burn address, both labelled."""
    market, _ = golden()
    dust = market.swaps.filter(pl.col("quote_amount") == TokenMarketConfig().dust[1])
    assert dust.height > 50 and dust["holder_id"].str.ends_with("-noise").all() and set(dust["side"]) == {"buy"}
    assert (dust["quote_amount"] * market.quote_usd["usd"].max() < 20).all()
    classes = dict(market.labels.select("address", "class").unique().iter_rows())
    targets = market.transfers["to_id"].drop_nulls()
    assert classes["exchange-1"] == "exchange" and classes["burn"] == "burn"
    assert targets.str.starts_with("exchange").any() and (targets == "burn").any()
