"""R-050's SOL quote fetcher, offline: hand-made transactions (no real transaction), a fake Helius behind the transport."""
import json
from pathlib import Path

import pytest

from scripts.checks import quoteusd as q

OTHER = "MadeUpOwner1111111111111111111111111111111"


def bal(owner: str, mint: str, amount: int, decimals: int) -> dict:
    return {"owner": owner, "mint": mint, "uiTokenAmount": {"amount": str(amount), "decimals": decimals}}


SWAP_LOGS = ["Program log: Instruction: SwapV2", "Program log: Instruction: TransferChecked"]


def tx(usdc: tuple[float, float], sol: tuple[float, float], time: int = 1000, owner: str = q.POOL,
       logs: list[str] | None = None) -> dict:
    """A transaction whose pool balances go from the first to the second number of each pair (whole tokens)."""
    pre = [bal(owner, q.USDC, round(usdc[0] * 1e6), 6), bal(owner, q.WSOL, round(sol[0] * 1e9), 9)]
    post = [bal(owner, q.USDC, round(usdc[1] * 1e6), 6), bal(owner, q.WSOL, round(sol[1] * 1e9), 9)]
    noise = [bal(OTHER, q.USDC, 5_000_000, 6)]
    meta = {"preTokenBalances": pre + noise, "postTokenBalances": post + noise, "logMessages": SWAP_LOGS if logs is None else logs}
    return {"blockTime": time, "meta": meta}


def swap(time: int = 1000, usdc: float = 860.0, sol: float = 10.0) -> dict:
    """The pool receives USDC and pays SOL: a price of usdc / sol."""
    return tx((1000.0, 1000.0 + usdc), (500.0, 500.0 - sol), time)


def test_pool_deltas_reads_the_pools_own_balances_only() -> None:
    d_usdc, d_sol = q.pool_deltas(swap(usdc=860.0, sol=10.0))
    assert d_usdc == pytest.approx(860.0)
    assert d_sol == pytest.approx(-10.0)
    assert q.pool_deltas(tx((1, 2), (3, 4), owner=OTHER)) == (0.0, 0.0)
    assert q.pool_deltas({}) == (0.0, 0.0)


def test_a_qualifying_swap_has_the_ratio_either_way_round() -> None:
    assert q.price_of(swap(usdc=860.0, sol=10.0)) == pytest.approx(86.0)
    sell = tx((2000.0, 1140.0), (500.0, 510.0))
    assert q.price_of(sell) == pytest.approx(86.0)


def test_same_sign_deltas_are_skipped() -> None:
    both_up = tx((1000.0, 1900.0), (500.0, 510.0))
    both_down = tx((1000.0, 100.0), (500.0, 490.0))
    assert q.price_of(both_up) is None
    assert q.price_of(both_down) is None


def test_a_small_swap_is_skipped_and_the_floor_is_inclusive() -> None:
    assert q.price_of(swap(usdc=99.0, sol=1.0)) is None
    assert q.price_of(swap(usdc=100.0, sol=1.0)) == pytest.approx(100.0)


def test_a_swap_with_no_sol_move_has_no_price() -> None:
    assert q.price_of(tx((1000.0, 1500.0), (500.0, 500.0))) is None


def test_row_for_takes_the_first_qualifying_transaction_with_its_own_time() -> None:
    skipped = tx((1000.0, 1900.0), (500.0, 510.0), time=1001)
    small = swap(time=1002, usdc=10.0, sol=0.1)
    first = swap(time=1003, usdc=860.0, sol=10.0)
    later = swap(time=1004, usdc=900.0, sol=10.0)
    assert q.row_for([skipped, small, first, later]) == (1003, pytest.approx(86.0))


def test_an_empty_grid_point_has_no_row() -> None:
    assert q.row_for([]) is None
    assert q.row_for([tx((1000.0, 1900.0), (500.0, 510.0))]) is None


def test_grid_includes_both_ends_when_they_land_on_the_step() -> None:
    assert q.grid(100, 1000) == [100, 400, 700, 1000]
    assert q.grid(100, 999) == [100, 400, 700]
    assert q.grid(100, 100) == [100]
    assert q.grid(5, 4) == []
    assert q.grid(0, 10, step=5) == [0, 5, 10]


def test_dedupe_is_strictly_ascending_and_keeps_the_first_of_a_time() -> None:
    assert q.dedupe([(30, 3.0), (10, 1.0), (10, 9.0), (20, 2.0), (30, 8.0)]) == [(10, 1.0), (20, 2.0), (30, 3.0)]
    assert q.dedupe([]) == []


def test_summary_counts_rows_and_the_largest_gap() -> None:
    rows = [(100, 1.0), (130, 1.0), (500, 1.0), (560, 1.0)]
    assert q.summary(rows) == {"rows": 4, "first": 100, "last": 560, "largest_gap": 370}
    assert q.summary([(7, 1.0)]) == {"rows": 1, "first": 7, "last": 7, "largest_gap": None}
    assert q.summary([]) == {"rows": 0, "first": None, "last": None, "largest_gap": None}


def test_the_request_is_the_one_r050_names_and_carries_no_key() -> None:
    body = json.loads(q.request_body(1000))
    assert body["method"] == "getTransactionsForAddress"
    address, options = body["params"]
    assert address == q.POOL
    assert options == {
        "transactionDetails": "full", "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1, "limit": 5,
        "sortOrder": "asc", "filters": {"blockTime": {"gte": 1000, "lt": 1300}, "status": "succeeded"},
    }


class FakeHelius:
    """Answers each window from a dict start -> transactions; `script` statuses are served first, one per request."""

    def __init__(self, windows: dict[int, list[dict]], script: list[int] | None = None) -> None:
        self.windows = windows
        self.script = list(script or [])
        self.calls: list[tuple[str, str, dict[str, str], int]] = []

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        start = json.loads(body or b"")["params"][1]["filters"]["blockTime"]["gte"]
        self.calls.append((method, url, headers, start))
        if self.script:
            status = self.script.pop(0)
            if status != 200:
                return status, b"slow down"
        data = self.windows.get(start, [])
        return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"data": data, "paginationToken": None}}).encode()


class Clock:
    """A fake clock that sleeping advances."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def client_for(helius: FakeHelius) -> tuple[q.Client, Clock]:
    clock = Clock()
    return q.Client(helius, clock.time, clock.sleep), clock


def test_fetch_writes_a_checkpoint_and_the_rows_are_deduplicated(tmp_path: Path) -> None:
    helius = FakeHelius({
        0: [swap(time=5, usdc=860.0, sol=10.0)],
        300: [swap(time=5, usdc=860.0, sol=10.0)],  # the same transaction again: one row
        900: [tx((1000.0, 1900.0), (500.0, 510.0), time=901), swap(time=950, usdc=900.0, sol=10.0)],
    })
    client, _ = client_for(helius)
    points = q.grid(0, 900)
    counts = q.fetch(client, points, tmp_path / "c.ckpt")
    assert counts == {"requests": 4, "transactions": 4, "points_done": 4, "points_total": 4}
    assert q.rows_from(tmp_path / "c.ckpt", points) == [(5, pytest.approx(86.0)), (950, pytest.approx(90.0))]
    assert all(call[:2] == ("POST", q.URL) and "Authorization" not in call[2] for call in helius.calls)


def test_a_limited_run_resumes_from_the_checkpoint(tmp_path: Path) -> None:
    helius = FakeHelius({0: [swap(time=1)], 300: [swap(time=301)], 600: [swap(time=601)]})
    client, _ = client_for(helius)
    points = q.grid(0, 600)
    first = q.fetch(client, points, tmp_path / "c.ckpt", limit_requests=2)
    assert (first["requests"], first["points_done"]) == (2, 2)
    second = q.fetch(client, points, tmp_path / "c.ckpt")
    assert (second["requests"], second["points_done"]) == (1, 3)
    assert [call[3] for call in helius.calls] == [0, 300, 600]
    assert len(q.rows_from(tmp_path / "c.ckpt", points)) == 3


def test_requests_are_throttled_to_eight_a_second() -> None:
    helius = FakeHelius({})
    client, clock = client_for(helius)
    for _ in range(16):
        client.post(q.request_body(0))
    assert clock.now >= 15 / 8 - 1e-9
    assert client.requests == 16


def test_a_429_backs_off_and_retries_and_five_in_a_row_fail() -> None:
    helius = FakeHelius({}, script=[429, 429, 200])
    client, clock = client_for(helius)
    client.post(q.request_body(0))
    assert client.requests == 3
    assert 1.0 in clock.sleeps and 2.0 in clock.sleeps  # the back-off doubles
    stuck = FakeHelius({}, script=[429] * 9)
    client, _ = client_for(stuck)
    with pytest.raises(q.QuoteError, match="429 5 times"):
        client.post(q.request_body(0))
    assert client.requests == 5


def test_other_failures_raise_and_leave_the_point_unrecorded(tmp_path: Path) -> None:
    client, _ = client_for(FakeHelius({}, script=[500]))
    with pytest.raises(q.QuoteError, match="500"):
        q.fetch(client, [0], tmp_path / "c.ckpt")
    assert q.read_checkpoint(tmp_path / "c.ckpt") == {}


def test_a_json_rpc_error_or_garbage_raises() -> None:
    with pytest.raises(q.QuoteError):
        q.transactions_of(b'{"jsonrpc":"2.0","id":1,"error":{"code":-32000}}')
    with pytest.raises(q.QuoteError):
        q.transactions_of(b"<html>")
    assert q.transactions_of(b'{"result":{"data":[],"paginationToken":null}}') == []


def test_a_damaged_checkpoint_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "c.ckpt"
    path.write_text('{"g": 0, "row": null, "tx": 0}\nnot json\n')
    with pytest.raises(q.QuoteError, match="line 2"):
        q.read_checkpoint(path)
    assert q.read_checkpoint(tmp_path / "missing") == {}


def test_a_position_opened_beside_a_swap_is_no_price() -> None:
    # opposite signs and a large USDC delta, but a position instruction is logged: liquidity, not a price (R-050)
    logs = ["Program log: Instruction: OpenPositionWithTokenExtensions", "Program log: Instruction: SwapV2"]
    assert q.price_of(tx((10_000.0, 18_340.0), (5.0, 4.06), logs=logs)) is None
    assert q.price_of(tx((10_000.0, 18_340.0), (5.0, 4.06), logs=["Program log: Instruction: DecreaseLiquidityV2"])) is None


def test_a_transaction_with_no_swap_logged_is_no_price() -> None:
    assert q.price_of(tx((10_000.0, 9_000.0), (5.0, 16.0), logs=["Program log: Instruction: Transfer"])) is None
    assert q.price_of(tx((10_000.0, 9_000.0), (5.0, 16.0), logs=[])) is None
    assert q.is_plain_swap(tx((10_000.0, 9_000.0), (5.0, 16.0)))


def test_a_row_far_from_the_last_kept_is_dropped() -> None:
    rows = [(10, 89.0), (20, 8367.3), (30, 89.5), (40, 90.0)]
    assert q.continuous(rows) == ([(10, 89.0), (30, 89.5), (40, 90.0)], 1)


def test_the_series_starts_at_two_rows_that_agree() -> None:
    rows = [(10, 8908.0), (20, 89.0), (30, 89.4)]
    assert q.continuous(rows) == ([(20, 89.0), (30, 89.4)], 1)
    assert q.continuous([(10, 1.0), (20, 9.0)]) == ([], 2)
    assert q.continuous([]) == ([], 0)


def test_the_jump_bound_is_inclusive_both_ways() -> None:
    assert q.within(100.0, 150.0, 1.5) and q.within(150.0, 100.0, 1.5)
    assert not q.within(100.0, 150.01, 1.5) and not q.within(100.0, 66.66, 1.5)


def test_a_dropped_connection_or_a_gateway_error_is_retried() -> None:
    helius = FakeHelius({}, script=[q.NETWORK, 502, 503, 504, 200])
    client, _ = client_for(helius)
    client.post(q.request_body(0))
    assert client.requests == 5
    stuck = FakeHelius({}, script=[q.NETWORK] * 9)
    client, _ = client_for(stuck)
    with pytest.raises(q.QuoteError, match=f"{q.NETWORK} 5 times"):
        client.post(q.request_body(0))
