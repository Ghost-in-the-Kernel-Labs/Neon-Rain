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
