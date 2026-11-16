"""R-049 (b), (c) and (e) at their edges: the qualifying rule's joins and order, the held supply, a print's and a
supply's reading before the first, a dump's guards and window ends, the insider share's ends, and the rugs frame's
order over chains and launches; each launch made by hand, its expected value worked out in the comment above it."""
import warnings

import polars as pl
from test_chain_rugs import OPEN, found
from tkh_frames import frame, market, swap

from neonrain.chain import ends, rugs
from neonrain.tokenharness.market import SWAPS, TRANSFERS

USD = [("SOL", 0, 1.0)]


def curve(launch: str, chain: str = "solana", start: int = 1000) -> tuple:
    return (chain, launch, "C", "curve", 0, start, "SOL")


def test_qualifying_swaps_keep_a_swap_off_every_venue_order_by_launch_and_place_and_warn_nothing() -> None:
    made = market([("solana", k, 1000, None, "alive", 200_000) for k in "AB"], [curve("A"), curve("B", start=950)], [
        swap(2000, 5, "H", "buy", 100.0, 20.0, "C", launch="A"), swap(2000, 3, "H", "buy", 100.0, 20.0, "C", launch="A"),
        swap(3000, 0, "H", "buy", 100.0, 20.0, "UNKNOWN", launch="A"),  # no venue row: kept, no price
        swap(900, 0, "H", "buy", 100.0, 20.0, "C", launch="B"),  # before its venue starts: no active venue
    ], quote_usd=USD)
    with warnings.catch_warnings(record=True) as seen:  # polars swallows an "error" filter's exception: record
        warnings.simplefilter("always")
        priced = ends.qualifying_swaps(made.swaps, made.venues, made.quote_usd, ends.Q_MIN)
    assert [str(w.message) for w in seen] == []
    assert priced.select("launch_id", "time", "index", "qualifies").rows() == [
        ("A", 2000, 3, True), ("A", 2000, 5, True), ("A", 3000, 0, False), ("B", 900, 0, False)]
    labelled = ends.ends(made.launches, made.venues, made.swaps, made.quote_usd)
    assert labelled.filter(pl.col("launch_id") == "A")["end"].to_list() == [3000]  # dead; its last swap of any venue


def track(times: list[int], prices: list[float], supply: float = 1000.0, h: int = 10_000,
          sells: list[tuple] = ()) -> rugs.Track:
    """A track with these prints, Q `supply` from second 0, insiders {I}, observed until 100_000."""
    return rugs.Track(times, prices, list(sells), [0], [supply], {"I"}, 100_000, h)


def test_supply_path_in_time_then_place_order_with_negative_balances_read_as_zero() -> None:
    rows = [("solana", "L1", 1, 1, 0, None, "A", 100.0), ("solana", "L1", 2, 2, 0, "A", "B", 60.0),
            ("solana", "L1", 3, 3, 0, "B", "POOL", 10.0), ("solana", "L1", 4, 4, 0, "A", "B", 50.0)]
    # Q: 100; A 40 B 60: 100; B 50: 90; A -10 (read 0) B 100: 100
    assert rugs.supply_path(frame(rows, TRANSFERS), {"POOL"}) == ([1, 2, 3, 4], [100.0, 100.0, 90.0, 100.0])
    late = [("solana", "L1", 20, 10, 0, "A", "POOL", 100.0), ("solana", "L1", 10, 20, 0, None, "A", 100.0)]
    assert rugs.supply_path(frame(late, TRANSFERS), {"POOL"}) == ([10, 20], [100.0, 0.0])  # by time, not height
    tied = [("solana", "L1", 5, 5, 2, "A", "B", 50.0), ("solana", "L1", 5, 5, 1, None, "A", 100.0)]
    assert rugs.supply_path(frame(tied, TRANSFERS), set()) == ([5, 5], [100.0, 100.0])  # index 1 first


def test_supply_and_price_before_at_and_after_the_first() -> None:
    made = rugs.Track([10, 20], [1.0, 2.0], [], [10, 20], [5.0, 7.0], set(), 100, 10)
    assert [rugs.supply_at(made, t) for t in (9, 10, 20)] == [0.0, 5.0, 7.0]
    assert [rugs.price_at(made, t) for t in (9, 10, 20)] == [None, 1.0, 2.0]


def test_recovery_is_half_the_peak() -> None:
    assert not rugs.recovered(track([10, 20], [4.0, 1.0]), 10, 4.0)  # 1.0 is under 2.0


def test_a_collapses_peak_is_in_its_own_hour_up_to_it() -> None:
    # 0.09 at 10 is under 10% of 1.0; 5.0 at 20 comes after it, and outside the 5 s recovery span
    assert rugs.first_collapse(track([0, 10, 20], [1.0, 0.09, 5.0], h=5)) == rugs.Fall(0, 10, 1.0)
    # the peak 1.0 is the second print: rug_time 10
    assert rugs.first_collapse(track([0, 10, 20], [0.5, 1.0, 0.05], h=5)) == rugs.Fall(10, 20, 1.0)


def test_start_print_before_between_after_and_without_prints() -> None:
    made = track([10, 20], [1.0, 2.0])
    assert [rugs.start_print(made, w) for w in (5, 15, 25)] == [(10, 1.0), (10, 1.0), (20, 2.0)]
    assert rugs.start_print(track([], []), 5) is None


def test_a_dump_needs_a_held_supply_and_a_fall_inside_its_window() -> None:
    sold = [(50, 300.0)]
    # Q 1000: 300 sold at 50, the price 0.1 at 100 (no sell then): detected 100
    assert rugs.dump_from(track([0, 100], [1.0, 0.1]), 50, sold) == rugs.Fall(0, 100, 1.0)
    assert rugs.dump_from(track([0, 100], [1.0, 0.1], supply=0.0), 50, sold) is None
    assert rugs.dump_from(track([0, 100], [1.0, 0.1], supply=0.5), 50, [(50, 0.2)]) == rugs.Fall(0, 100, 1.0)
    assert rugs.dump_from(track([0, 350], [1.0, 0.1]), 50, sold) == rugs.Fall(0, 350, 1.0)  # w + 300 is inside
    assert rugs.dump_from(track([0, 100], [4.0, 1.5]), 50, sold) == rugs.Fall(0, 100, 4.0)  # 1.5 is under half 4.0
    assert rugs.dump_from(track([0, 100, 150], [1.0, 0.1, 0.6]), 50, sold) is None  # recovered at 150
    assert rugs.dump_from(track([0, 100, 150], [1.0, 0.1, 0.2]), 50, sold) == rugs.Fall(0, 100, 1.0)


def test_the_insider_share_counts_both_ends_and_needs_a_sell() -> None:
    fall = rugs.Fall(10, 20, 1.0)
    assert rugs.insider_sold_half(track([], [], sells=[(10, "I", 1.0), (20, "O", 1.0)]), fall)
    assert not rugs.insider_sold_half(track([], []), fall)
    assert rugs.insider_sold_half(track([], [], sells=[(15, "I", 0.5), (16, "O", 0.5)]), fall)


def test_a_dump_and_a_later_collapse_of_one_launch_come_in_detection_order() -> None:
    # CRE sells 250 of Q = 1000 at 0.4 (3000), then O1 400 at 0.05 (3100): the dump at 3000, the collapse at 3100
    trades = [OPEN, (3000, "CRE", "sell", 250.0, 100.0), (3100, "O1", "sell", 400.0, 20.0)]
    assert found(trades) == [("insider_dump", 2000, 3000, True), ("collapse", 2000, 3100, False)]


def test_the_rugs_frame_is_sorted_by_chain_launch_and_detection_over_every_launch() -> None:
    # each launch: a buy at 1.0 (2000), a sell at 0.05 (its detection): a collapse with rug_time 2000
    detected = {("avalanche", "Z"): 3100, ("solana", "A"): 3300, ("solana", "B"): 3200}
    launches = [(c, k, 1000, None, "alive", 9000) for c, k in detected]
    swaps = [row for (c, k), t in detected.items() for row in (swap(2000, 0, "O", "buy", 20.0, 20.0, "C", k, c),
                                                                swap(t, 0, "O", "sell", 400.0, 20.0, "C", k, c))]
    moves = [(c, k, 1500, 1500, 0, None, "O", 1000.0) for c, k in detected]
    made = market(launches, [curve(k, c) for c, k in detected], swaps, labels=[("solana", "POOL", "pool")],
                  quote_usd=USD)
    got = rugs.rugs(made.launches, made.venues, frame(swaps, SWAPS), frame(moves, TRANSFERS), made.labels,
                    made.quote_usd, {"Z": {"X"}})
    assert got.select("chain", "launch_id", "detected", "kind").rows() == [
        ("avalanche", "Z", 3100, "collapse"), ("solana", "A", 3300, "collapse"), ("solana", "B", 3200, "collapse")]


def test_the_insider_closure_reads_only_a_transfers_sender_and_receiver() -> None:
    # a transfer with no time still hands the token on; a mint (no sender) hands nothing
    moves = frame([("solana", "L1", None, 5, 0, "CRE", "FRIEND", 1.0), ("solana", "L1", 6, 6, 0, None, "MINTED", 1.0)],
                  TRANSFERS)
    labels = pl.DataFrame(schema={"chain": pl.String, "address": pl.String, "class": pl.String})
    assert rugs.insiders("L1", frame([], SWAPS), moves, labels, "CRE", []) == {"CRE", "FRIEND"}
