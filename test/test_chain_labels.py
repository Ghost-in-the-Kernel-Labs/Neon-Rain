"""R-057 (1): on pump.fun an address minted a launch's tokens that is not that launch's curve account is labelled
`contract` (TKH-03's classes; TKH-04 leaves it out of holders and Q). Made-up addresses only."""
import pytest

from neonrain.chain import labels


def venue(launch: str, address: str, kind: str = "curve") -> dict:
    return {"chain": "solana", "launch_id": launch, "venue_id": address, "kind": kind, "order": 0, "start": 0,
            "quote_asset": "SOL"}


def move(launch: str, source: str | None, target: str | None, amount: float = 1e9) -> dict:
    return {"chain": "solana", "launch_id": launch, "time": 1, "height": 1, "index": 1, "from_id": source,
            "to_id": target, "amount": amount}


VENUES = [venue("L1", "C1"), venue("L1", "P1", "pool"), venue("L2", "C2")]


def test_a_mint_to_another_address_than_the_curve_is_a_contract() -> None:
    got = labels.mint_labels([move("L1", None, "C1"), move("L1", None, "VAULT")], VENUES)
    assert got == [{"chain": "solana", "address": "VAULT", "class": "contract"}]


def test_the_curve_a_trade_and_a_burn_are_not_labelled() -> None:
    rows = [move("L1", None, "C1"), move("L1", "C1", "ALICE"), move("L1", "ALICE", None), move("L1", "ALICE", "BOB")]
    assert labels.mint_labels(rows, VENUES) == []


def test_the_curve_is_the_launchs_own_not_another_launchs() -> None:
    got = labels.mint_labels([move("L2", None, "C1"), move("L1", None, "P1")], VENUES)
    assert [r["address"] for r in got] == ["C1", "P1"]


def test_an_address_minted_in_two_launches_is_labelled_once_in_first_order() -> None:
    rows = [move("L1", None, "V2"), move("L1", None, "VAULT"), move("L2", None, "VAULT"), move("L2", None, "C2")]
    assert [r["address"] for r in labels.mint_labels(rows, VENUES)] == ["V2", "VAULT"]


def test_a_mint_of_a_launch_with_no_curve_is_refused() -> None:
    with pytest.raises(ValueError, match="L9"):
        labels.mint_labels([move("L9", None, "VAULT")], VENUES)


def test_the_catch_counts_each_address_by_its_launches() -> None:
    rows = [move("L1", None, "VAULT"), move("L1", None, "VAULT"), move("L2", None, "VAULT"), move("L2", None, "X")]
    assert labels.caught(rows, VENUES) == {"VAULT": 2, "X": 1}


def test_a_mint_after_a_plain_transfer_is_still_read() -> None:
    # every row is read: a non-mint row before a mint does not end the scan (R-057 (1))
    rows = [move("L1", "C1", "ALICE"), move("L1", None, "VAULT")]
    assert [r["address"] for r in labels.mint_labels(rows, VENUES)] == ["VAULT"]


# R-058 (1): Avalanche's launchpad. A curve buy's token leg is a mint at the swap's own key (arena's); a mint is caught
# only when no curve swap shares its key and it is outside the migration's second (the pool venue's start).
AVAX_CURVE, AVAX_POOL, MIGRATED = "0xpad:7", "0xpoolid", 500


def avax_venue(launch: str, venue_id: str, kind: str = "curve", start: int = 0) -> dict:
    return {"chain": "avalanche", "launch_id": launch, "venue_id": venue_id, "kind": kind, "order": 0, "start": start,
            "quote_asset": "AVAX"}


def avax_mint(launch: str, target: str, time: int = 10, height: int = 100, index: int = 3,
              chain: str = "avalanche") -> dict:
    return {"chain": chain, "launch_id": launch, "time": time, "height": height, "index": index, "from_id": None,
            "to_id": target, "amount": 5.0}


def avax_swap(launch: str, venue_id: str = AVAX_CURVE, height: int = 100, index: int = 3,
              chain: str = "avalanche") -> dict:
    return {"chain": chain, "launch_id": launch, "time": 10, "height": height, "index": index, "holder_id": "BUYER",
            "side": "buy", "token_amount": 5.0, "quote_amount": 0.1, "venue_id": venue_id}


AVAX_VENUES = [avax_venue("0xt1", AVAX_CURVE), avax_venue("0xt1", AVAX_POOL, "pool", MIGRATED),
               avax_venue("0xt2", "0xpad:8")]


def test_a_curve_buys_mint_is_not_caught() -> None:
    assert labels.unpaired_mints([avax_mint("0xt1", "BUYER")], [avax_swap("0xt1")], AVAX_VENUES) == []


def test_a_mint_with_no_swap_at_its_key_is_caught() -> None:
    mints = [avax_mint("0xt1", "BUYER"), avax_mint("0xt1", "GIFT", index=4), avax_mint("0xt1", "LATE", height=101)]
    got = labels.unpaired_mints(mints, [avax_swap("0xt1")], AVAX_VENUES)
    assert got == [("avalanche", "0xt1", "GIFT"), ("avalanche", "0xt1", "LATE")]


def test_a_swap_pairs_by_height_and_index_each_in_its_place() -> None:
    # a swap at (height 3, index 100) does not pair a mint at (height 100, index 3)
    got = labels.unpaired_mints([avax_mint("0xt1", "X")], [avax_swap("0xt1", height=3, index=100)], AVAX_VENUES)
    assert got == [("avalanche", "0xt1", "X")]


def test_only_a_curve_swap_of_the_same_launch_and_chain_pairs_a_mint() -> None:
    swaps = [avax_swap("0xt1", AVAX_POOL), avax_swap("0xt2", "0xpad:8"), avax_swap("0xt1", chain="solana")]
    got = labels.unpaired_mints([avax_mint("0xt1", "X")], swaps, AVAX_VENUES)
    assert got == [("avalanche", "0xt1", "X")]


def test_the_migrations_mints_are_not_caught_and_its_second_only() -> None:
    mints = [avax_mint("0xt1", "PAD", time=MIGRATED), avax_mint("0xt1", "RESERVE", time=MIGRATED, index=5),
             avax_mint("0xt1", "AFTER", time=MIGRATED + 1), avax_mint("0xt2", "NOPOOL", time=MIGRATED)]
    got = labels.unpaired_mints(mints, [], AVAX_VENUES)
    assert got == [("avalanche", "0xt1", "AFTER"), ("avalanche", "0xt2", "NOPOOL")]


def test_a_transfer_and_a_burn_are_never_caught_and_reading_goes_on() -> None:
    rows = [{**avax_mint("0xt1", "BOB"), "from_id": "ALICE"}, {**avax_mint("0xt1", None), "from_id": "ALICE"},
            avax_mint("0xt1", "GIFT")]
    assert labels.unpaired_mints(rows, [], AVAX_VENUES) == [("avalanche", "0xt1", "GIFT")]


def test_an_avalanche_mint_of_a_launch_with_no_curve_is_refused() -> None:
    with pytest.raises(ValueError, match="0xt9"):
        labels.unpaired_mints([avax_mint("0xt9", "X")], [], AVAX_VENUES)
    with pytest.raises(ValueError, match="0xt1"):
        labels.unpaired_mints([avax_mint("0xt1", "X", chain="solana")], [], AVAX_VENUES)


def test_the_avalanche_catch_counts_each_address_by_its_launches() -> None:
    mints = [avax_mint("0xt1", "GIFT"), avax_mint("0xt1", "GIFT", index=9), avax_mint("0xt2", "GIFT")]
    assert labels.caught_unpaired(mints, [], AVAX_VENUES) == {"GIFT": 2}
