"""TODO 10.8 step 4: AVAX's USD series by R-050's rule on Avalanche, offline (`scripts/checks/avaxquote.py`)."""
from pathlib import Path

from avax_fake import Chain, client

from neonrain.chain import evm
from scripts.checks import avaxclient, avaxquote, quoteusd

G = 1_800_000_000
OTHER = "0x7a53080ba414158be7ec69b987b5fb7d07dee101fe85488f0853ae16239d0bde"  # a Mint of the pool


def second(block: int) -> int:
    return G - 1000 + block  # a block a second: block 1000 is the grid second


def enc(values: list[int]) -> str:
    return "0x" + "".join(format(v % (1 << 256), "064x") for v in values)


def swap(block: int, wavax: float, usdc: float, tx: str, index: int = 0) -> dict:
    """A v3 Swap, the pool's side: a buyer of AVAX gives USDC (+) and takes WAVAX (−)."""
    amounts = [round(wavax * 10 ** 19), round(usdc * 10 ** 7), 2 ** 96, 10 ** 20, -100]  # tenfold: 73 is 730 USDC
    return {"blockNumber": hex(block), "logIndex": hex(index), "transactionHash": tx, "address": avaxquote.POOL,
            "topics": [evm.V3_SWAP, "0x" + "00" * 32, "0x" + "00" * 32], "data": enc(amounts)}


def chain_of(logs: list[dict]) -> Chain:
    chain = Chain(second, 5000)
    chain.extra_logs = logs
    return chain


def row(chain: Chain, tmp_path: Path, at: int = G) -> tuple[quoteusd.Row | None, dict]:
    made = client(chain, tmp_path)
    counts: dict[str, int] = {}
    found, _ = avaxquote.point(made, avaxclient.Blocks(made), at, counts)
    return found, counts


def test_the_first_qualifying_swap_at_or_after_the_grid_second_is_the_row(tmp_path: Path) -> None:
    chain = chain_of([swap(999, -10, 73, "0x01"), swap(1003, -0.1, 0.73, "0x02"), swap(1005, -10, 73, "0x03"),
                     swap(1009, -20, 150, "0x04")])
    assert row(chain, tmp_path)[0] == (G + 5, 7.3)  # before g; under 100 USDC; then the row


def test_amounts_that_move_the_same_way_are_not_a_trade(tmp_path: Path) -> None:
    chain = chain_of([swap(1002, 10, 73, "0x01"), swap(1004, 20, -150, "0x02", 1), swap(1006, 20, -146, "0x03")])
    assert row(chain, tmp_path)[0] == (G + 4, 7.5)


def test_a_swap_whose_transaction_changes_liquidity_is_not_read(tmp_path: Path) -> None:
    mint = {**swap(1002, 0, 0, "0x01", 3), "topics": [OTHER, "0x" + "00" * 32, "0x" + "00" * 32, "0x" + "00" * 32]}
    chain = chain_of([swap(1002, -1, 8400, "0x01", 4), mint, swap(1007, -10, 73, "0x02")])
    found, counts = row(chain, tmp_path)
    assert found == (G + 7, 7.3) and counts["excluded_not_plain"] == 1


def test_a_second_window_is_read_when_the_first_has_none(tmp_path: Path) -> None:
    chain = chain_of([swap(1150, -10, 73, "0x01")])
    assert row(chain, tmp_path)[0] == (G + 150, 7.3)


def test_none_after_two_windows_or_past_the_step_is_no_row(tmp_path: Path) -> None:
    assert row(chain_of([swap(1250, -10, 73, "0x01")]), tmp_path)[0] is None  # after the two windows
    slow = Chain(lambda b: G - 1000 + 3 * b if b < 1000 else G + 3 * (b - 1000), 5000)  # 3 s a block from g
    slow.extra_logs = [swap(1101, -10, 73, "0x01")]
    assert row(slow, tmp_path / "s")[0] is None  # 303 s after g: past STEP


def test_a_stopped_run_resumes_without_reading_a_point_twice(tmp_path: Path) -> None:
    chain = chain_of([swap(1003, -10, 73, "0x01"), swap(1303, -10, 74, "0x02"), swap(1603, -10, 75, "0x03")])
    points = [G, G + 300, G + 600]
    checkpoint = tmp_path / "q.ckpt"
    made = client(chain, tmp_path)
    first = avaxquote.fetch(made, avaxclient.Blocks(made), points, checkpoint, limit_requests=1)
    assert first["points_done"] == 1
    with checkpoint.open("a") as out:
        out.write('{"g": 18000')  # a stop in the middle of a line
    again = client(chain, tmp_path)
    second_run = avaxquote.fetch(again, avaxclient.Blocks(again), points, checkpoint)
    assert second_run["points_done"] == 3
    assert quoteusd.rows_from(checkpoint, points) == [(G + 3, 7.3), (G + 303, 7.4), (G + 603, 7.5)]
    assert len(checkpoint.read_text().splitlines()) == 3
