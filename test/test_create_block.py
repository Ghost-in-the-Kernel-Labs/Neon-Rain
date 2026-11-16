"""R-058 (2) as amended 2026-11-16 (ruling 2): Avalanche's create buyers are the holders of the launch's curve buys at
the create's height (`labelpass.create_block_buyers`), on frames made by hand in `neonrain/chain/arena.py`'s shapes
(made-up addresses and heights; never a real response). A swap's `index` there is the log's logIndex, which ties it to
no transaction; `creates` holds the create's block and transaction index. Solana's path (`create_buyers`) is held by
`test/test_labelpass.py` and is only checked here to be the one `label` still takes for Solana."""
import polars as pl
import pytest
from tkh_frames import frame, swap

from neonrain.chain import arena
from scripts.checks import labelpass, launchfetch

CHAIN = arena.CHAIN
BLOCK = 5000  # the create's block; tkh_frames gives a swap the height of its time


def curve(launch: str) -> str:
    """The launch's curve venue id, as arena writes it (the launchpad and a token id)."""
    return f"{arena.LAUNCHPAD}:{launch[-1]}"


def venues(launches: list[str]) -> pl.DataFrame:
    """A curve venue for each launch, and for 0xa a pool venue besides."""
    rows = [(CHAIN, launch, curve(launch), "curve", 0, BLOCK, "AVAX") for launch in launches]
    rows.append((CHAIN, "0xa", "0xpool", "pool", 1, BLOCK, "AVAX"))
    return frame(rows, launchfetch.VENUES)


def creates(launches: list[tuple[str, int, int]]) -> pl.DataFrame:
    """`creates` rows of (launch, block, transaction index)."""
    return frame([(CHAIN, launch, "0xcreator", block, tx) for launch, block, tx in launches], launchfetch.CREATES)


def buy(holder: str, index: int, height: int = BLOCK, launch: str = "0xa", side: str = "buy",
        venue: str | None = None) -> tuple:
    """A swap row of `launch` at `height`, its index a logIndex."""
    return swap(height, index, holder, side, 10.0, 1.0, venue or curve(launch), launch, CHAIN)


def found(rows: list[tuple], made: pl.DataFrame | None = None) -> dict[str, set[str]]:
    """The create-block buyers of these swaps, 0xa created at BLOCK in its third transaction."""
    made = creates([("0xa", BLOCK, 2)]) if made is None else made
    return labelpass.create_block_buyers(frame(rows, launchfetch.SWAPS), made, venues(["0xa", "0xb"]))


def test_a_create_with_no_buy_in_its_block_has_no_buyer() -> None:
    assert found([buy("0xlater", 3, height=BLOCK + 1)]) == {}
    assert found([]) == {}


def test_one_buyer_whatever_its_log_index() -> None:
    assert found([buy("0xone", 41)]) == {"0xa": {"0xone"}}


def test_several_buyers_of_the_create_block_each_once() -> None:
    rows = [buy("0xone", 41), buy("0xtwo", 77), buy("0xone", 90), buy("0xthree", 0)]
    assert found(rows) == {"0xa": {"0xone", "0xtwo", "0xthree"}}


def test_a_sell_in_the_create_block_is_not_a_buyer() -> None:
    assert found([buy("0xone", 41), buy("0xseller", 50, side="sell")]) == {"0xa": {"0xone"}}


def test_a_buy_at_a_later_height_is_not_in_the_set() -> None:
    assert found([buy("0xone", 41), buy("0xlater", 1, height=BLOCK + 1)]) == {"0xa": {"0xone"}}


def test_another_launchs_buy_in_the_same_block_is_not_in_the_set() -> None:
    rows = [buy("0xone", 41), buy("0xother", 42, launch="0xb")]
    assert found(rows) == {"0xa": {"0xone"}}
    both = found(rows, creates([("0xa", BLOCK, 2), ("0xb", BLOCK, 5)]))
    assert both == {"0xa": {"0xone"}, "0xb": {"0xother"}}


def test_a_buy_on_a_venue_that_is_not_the_curve_is_not_in_the_set() -> None:
    assert found([buy("0xone", 41), buy("0xpooled", 43, venue="0xpool")]) == {"0xa": {"0xone"}}


def test_a_create_of_another_chain_is_not_read() -> None:
    other = frame([("solana", "0xa", "0xcreator", BLOCK, 2)], launchfetch.CREATES)
    assert found([buy("0xone", 41)], other) == {}


def made(rows: list[tuple], chain_of_b: str = CHAIN) -> labelpass.Frames:
    """Frames of launches 0xa (Avalanche, created at BLOCK, transaction 2) and 0xb (created at BLOCK, transaction 0,
    of `chain_of_b`) with these swaps."""
    plain = {"launches": [(CHAIN, "0xa", BLOCK, BLOCK + 100), (chain_of_b, "0xb", BLOCK, BLOCK + 100)],
             "venues": venues(["0xa", "0xb"]).rows(), "swaps": rows, "transfers": [], "labels": [],
             "creates": [(CHAIN, "0xa", "0xcreator", BLOCK, 2), (chain_of_b, "0xb", "0xcreb", BLOCK, 0)]}
    frames = {name: frame(plain[name], launchfetch.SCHEMAS[name]) for name in launchfetch.SCHEMAS}
    return labelpass.Frames(**frames, counts={})


def test_label_takes_avalanches_buyers_by_block_and_solanas_by_transaction() -> None:
    solana_b = swap(BLOCK, 3, "0xsolbuyer", "buy", 10.0, 1.0, curve("0xb"), "0xb", "solana")
    late_tx = swap(BLOCK, 9001, "0xnotinside", "buy", 10.0, 1.0, curve("0xb"), "0xb", "solana")
    assert labelpass.buyers_by_chain(made([buy("0xone", 41), solana_b, late_tx], "solana")) == {
        "0xa": {"0xone"}, "0xb": {"0xsolbuyer"}}
    assert labelpass.buyers_by_chain(made([buy("0xone", 41), buy("0xtwo", 9001, launch="0xb")])) == {
        "0xa": {"0xone"}, "0xb": {"0xtwo"}}


def quote() -> pl.DataFrame:
    """AVAX at 1 USD over both launches' lives."""
    return frame([("AVAX", BLOCK - 10, 1.0), ("AVAX", BLOCK + 1000, 1.0)],
                 {"quote_asset": pl.String, "time": pl.Int64, "usd": pl.Float64})


def test_the_pass_reads_the_create_block_buyers_into_the_insider_set() -> None:
    frames = made([buy("0xone", 41)])
    assert labelpass.label(frames, quote()).insiders == {"0xa": {"0xcreator", "0xone"}, "0xb": {"0xcreb"}}


@pytest.mark.parametrize(("rows", "counts"), [
    ([], (0, 0)),
    ([buy("0xone", 41), buy("0xone", 50)], (1, 0)),
    ([buy("0xone", 41), buy("0xtwo", 42), buy("0xthree", 3, launch="0xb")], (2, 1)),
])
def test_the_counts_of_launches_with_a_create_block_buy_and_with_more_than_one_buyer(rows: list[tuple],
                                                                                    counts: tuple[int, int]) -> None:
    found = labelpass.create_block_counts(made(rows))
    assert (found["launches_with_buy"], found["launches_over_one_buyer"]) == counts


def test_the_document_and_its_markdown_carry_the_counts_on_avalanche_only() -> None:
    table = pl.DataFrame({"day_index": [0], "start": [BLOCK]})
    frames = made([buy("0xone", 41), buy("0xtwo", 42)])
    document = labelpass.month_counts(frames, labelpass.label(frames, quote()), quote(), table)
    assert document["create_block"] == {"launches_with_buy": 1, "launches_over_one_buyer": 1}
    assert document["windows"] == [] and sorted(document) == ["create_block", "design", "months", "quote", "windows"]
    assert labelpass.markdown(document).endswith(
        " |\n\nInsider set by create block (R-058 (2)): 1 launches with any create-block buy, 1 with more than one "
        "create-block buyer.\n")
    solana = frames._replace(creates=frames.creates.with_columns(chain=pl.lit("solana")))
    plain = labelpass.month_counts(solana, labelpass.label(solana, quote()), quote(), table)
    assert "create_block" not in plain and "create block" not in labelpass.markdown(plain)
