"""R-050's public route (amended 2026-11-15), offline: a fake Solana RPC built from hand-made transactions, checked
against the Helius route on the same chain (the two must write the same checkpoint)."""
import json
from pathlib import Path

import pytest

from scripts.chain import quote_usd as cli
from scripts.checks import quoteusd as q
from test_quoteusd import Clock, FakeHelius, swap, tx

BASE = 10_000  # the fake chain's first blockTime; slot s is timed BASE + s // 2 (two slots a second)
SKIP_EVERY = 7  # every seventh slot holds no block


def slot_of(time: int, half: int = 0) -> int:
    return 2 * (time - BASE) + half


def time_of(slot: int) -> int:
    return BASE + slot // 2


def sig(name: str, time: int, index: int, ok: bool = True, half: int = 0) -> dict:
    """A signature entry as getSignaturesForAddress gives it."""
    return {"signature": name, "slot": slot_of(time, half), "transactionIndex": index, "blockTime": time,
            "err": None if ok else {"InstructionError": [0, {"Custom": 6001}]}, "memo": None}


class FakeChain:
    """getSlot, getBlockTime, getBlock (signatures only), getSignaturesForAddress (newest first, `before`, `limit`)
    and getTransaction, over the pool's signatures and their transactions; `script` statuses are served first."""

    def __init__(self, entries: list[tuple[dict, dict | None]], last_time: int, script: list[int] | None = None) -> None:
        self.sigs = sorted((s for s, _ in entries), key=lambda s: (s["slot"], s["transactionIndex"]), reverse=True)
        self.txs = {s["signature"]: t for s, t in entries if t is not None}
        self.last_slot = slot_of(last_time)
        self.script = list(script or [])
        self.calls: list[str] = []
        self.version = max((t.get("version", -1) for t in self.txs.values()), default=-1)  # -1: legacy

    def reply(self, result: object = None, error: dict | None = None) -> tuple[int, bytes]:
        body = {"jsonrpc": "2.0", "id": 1, "error": error} if error else {"jsonrpc": "2.0", "id": 1, "result": result}
        return 200, json.dumps(body).encode()

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        call = json.loads(body or b"")
        self.calls.append(call["method"])
        if self.script and self.script.pop(0) != 200:
            return 429, b'{"error":{"code":429,"message":"Too many requests for a specific RPC call"}}'
        answer = getattr(self, call["method"])
        return answer(*call["params"])

    def getSlot(self, options: dict) -> tuple[int, bytes]:  # noqa: N802 (the RPC's name)
        return self.reply(self.last_slot)

    def getBlockTime(self, slot: int) -> tuple[int, bytes]:  # noqa: N802
        return self.reply(time_of(slot))

    def refused(self, version: int, options: dict) -> bool:
        """The real RPC's -32015: a block or transaction newer than maxSupportedTransactionVersion (absent: legacy);
        a version above the newest there is (1) is no request the RPC takes."""
        assert options.get("maxSupportedTransactionVersion", -1) <= 1
        return version > options.get("maxSupportedTransactionVersion", -1)

    def getBlock(self, slot: int, options: dict) -> tuple[int, bytes]:  # noqa: N802
        if self.refused(self.version, options):
            return self.reply(error={"code": -32015, "message": "Transaction version (1) is not supported"})
        if slot % SKIP_EVERY == 3 or slot > self.last_slot:
            return self.reply(error={"code": -32007, "message": f"Slot {slot} was skipped"})
        return self.reply({"blockTime": time_of(slot), "signatures": [f"block{slot}", f"block{slot}b"]})

    def getSignaturesForAddress(self, address: str, options: dict) -> tuple[int, bytes]:  # noqa: N802
        assert address == q.POOL
        before = options["before"]
        key = (int(before.removeprefix("block").removesuffix("b")), -1) if before.startswith("block") else next(
            (s["slot"], s["transactionIndex"]) for s in self.sigs if s["signature"] == before)
        older = [s for s in self.sigs if (s["slot"], s["transactionIndex"]) < key]
        return self.reply(older[:options["limit"]])

    def getTransaction(self, signature: str, options: dict) -> tuple[int, bytes]:  # noqa: N802
        found = self.txs.get(signature)
        if found is not None and self.refused(found.get("version", -1), options):
            return self.reply(error={"code": -32015, "message": "Transaction version (1) is not supported"})
        return self.reply(found)


def public_client(chain: FakeChain) -> tuple[q.Client, Clock]:
    clock = Clock()
    return q.Client(chain, clock.time, clock.sleep, url=q.PUBLIC_URL, per_second=q.PUBLIC_PER_SECOND,
                    tries=q.PUBLIC_MAX_TRIES), clock


def chain_entries() -> list[tuple[dict, dict | None]]:
    """Five windows of 300 s from BASE + 600, each a case of R-050's rule."""
    g = BASE + 600
    not_swap = tx((1000.0, 900.0), (500.0, 501.0), logs=["Program log: Instruction: Transfer"])
    entries = [
        (sig("early", g - 1, 0), swap(time=g - 1, usdc=800.0)),  # before the first window: never read
        # window 0: a failed one first, then a non-swap, then the swap that prices; a later swap is not read
        (sig("w0fail", g, 0, ok=False), None),
        (sig("w0noswap", g, 5), not_swap | {"blockTime": g}),
        (sig("w0swap", g + 40, 1, half=1), swap(time=g + 40, usdc=861.0)),
        (sig("w0late", g + 41, 0), swap(time=g + 41, usdc=999.0)),
        # window 1: two in one slot; the lower transactionIndex comes first however the list is ordered
        (sig("w1second", g + 300, 9), swap(time=g + 300, usdc=870.0)),
        (sig("w1first", g + 300, 2), swap(time=g + 300, usdc=865.0)),
        # window 2: five small swaps, then a qualifying sixth: R-050's limit 5 leaves the point with no row
        *[(sig(f"w2small{i}", g + 600 + i, 0), swap(time=g + 600 + i, usdc=50.0)) for i in range(5)],
        (sig("w2sixth", g + 606, 0), swap(time=g + 606, usdc=880.0)),
        # window 3 has nothing; window 4 a swap at its last second, and one at the next window's first
        (sig("w4last", g + 1499, 0), swap(time=g + 1499, usdc=890.0)),
        (sig("after", g + 1500, 0), swap(time=g + 1500, usdc=895.0)),
    ]
    return entries


def helius_windows(entries: list[tuple[dict, dict | None]], points: list[int]) -> dict[int, list[dict]]:
    """What getTransactionsForAddress returns for each window: the first five succeeded, ascending."""
    ordered = sorted(entries, key=lambda e: (e[0]["slot"], e[0]["transactionIndex"]))
    return {p: [t for s, t in ordered if s["err"] is None and p <= s["blockTime"] < p + q.STEP][:q.LIMIT]
            for p in points}


def test_the_public_route_writes_the_checkpoint_the_helius_route_writes(tmp_path: Path,
                                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(q, "PAGE", 3)  # several pages a window
    monkeypatch.setattr(q, "CHUNK", 2)  # several anchors
    entries = chain_entries()
    points = q.grid(BASE + 600, BASE + 1800)
    chain = FakeChain(entries, last_time=BASE + 5000)
    client, _ = public_client(chain)
    counts = q.fetch_public(client, points, tmp_path / "public.ckpt")
    helius = FakeHelius(helius_windows(entries, points))
    q.fetch(q.Client(helius, Clock().time, Clock().sleep), points, tmp_path / "helius.ckpt")
    assert q.read_checkpoint(tmp_path / "public.ckpt") == q.read_checkpoint(tmp_path / "helius.ckpt")
    done = q.read_checkpoint(tmp_path / "public.ckpt")
    assert done[BASE + 600] == ((BASE + 640, pytest.approx(86.1)), 3)
    assert done[BASE + 900][0] == (BASE + 900, pytest.approx(86.5))
    assert done[BASE + 1200] == (None, 5)
    assert done[BASE + 1500] == (None, 0)
    assert done[BASE + 1800] == ((BASE + 2099, pytest.approx(89.0)), 1)
    assert counts["points_done"] == counts["points_total"] == 5
    assert counts["transactions"] == 2 + 1 + 5 + 0 + 1  # each read until one prices, at most five
    assert chain.calls.count("getTransaction") == counts["transactions"]


def test_a_version_1_transaction_is_read_and_judged_like_any_other(tmp_path: Path) -> None:
    """Seen 2026-11-17: version-1 transactions on the pool (no swap, the pool's balances unmoved) made every request
    at version 0 fail, wedging the run at one window; read at MAX_VERSION, each is a non-swap like any other."""
    entries = chain_entries()
    entries = [(s, t | {"version": 1} if s["signature"] == "w0noswap" else t) for s, t in entries]
    points = q.grid(BASE + 600, BASE + 1800)
    q.fetch_public(public_client(FakeChain(entries, BASE + 5000))[0], points, tmp_path / "v1.ckpt")
    q.fetch_public(public_client(FakeChain(chain_entries(), BASE + 5000))[0], points, tmp_path / "legacy.ckpt")
    assert q.read_checkpoint(tmp_path / "v1.ckpt") == q.read_checkpoint(tmp_path / "legacy.ckpt")
    with pytest.raises(q.QuoteError, match="-32015"):
        q.call(public_client(FakeChain(entries, BASE + 5000))[0], "getTransaction",
               ["w0noswap", {"maxSupportedTransactionVersion": 0}])


def test_a_limited_public_run_resumes_without_refetching(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(q, "CHUNK", 2)
    points = q.grid(BASE + 600, BASE + 1800)
    whole = tmp_path / "whole.ckpt"
    total = q.fetch_public(public_client(FakeChain(chain_entries(), BASE + 5000))[0], points, whole)["requests"]
    chain = FakeChain(chain_entries(), BASE + 5000)
    client, _ = public_client(chain)
    first = q.fetch_public(client, points, tmp_path / "c.ckpt", limit_requests=total // 2)
    assert 0 < first["points_done"] < 5
    reads = chain.calls.count("getTransaction")
    second = q.fetch_public(client, points, tmp_path / "c.ckpt")
    assert second["points_done"] == 5
    assert reads + second["transactions"] == chain.calls.count("getTransaction")
    assert q.read_checkpoint(tmp_path / "c.ckpt") == q.read_checkpoint(whole)
    assert q.fetch_public(client, points, tmp_path / "c.ckpt")["requests"] == 0


def test_the_window_is_the_first_five_succeeded_in_slot_order_and_half_open() -> None:
    sigs = [sig("end", 1300, 0), *[sig(f"s{i}", 1000 + i, 0) for i in range(6, 0, -1)], sig("start", 1000, 4),
            sig("fail", 1000, 1, ok=False), sig("before", 999, 0)]
    names = [s["signature"] for s in q.window(sigs, 1000)]
    assert names == ["start", "s1", "s2", "s3", "s4"]
    assert [s["signature"] for s in q.window([sig("b", 5, 3), sig("a", 5, 1)], 0)] == ["a", "b"]
    assert q.window([sig("x", 1300, 0)], 1000) == []


def test_the_anchor_search_skips_empty_slots_and_lands_just_after_the_window() -> None:
    chain = FakeChain([], last_time=BASE + 100_000)
    client, _ = public_client(chain)
    for when in (BASE + 50, BASE + 4321, BASE + 90_000):
        slot, time, first = q.anchor(client, when, (slot_of(BASE + 99_000), BASE + 99_000))
        assert when <= time <= when + q.ANCHOR_SLACK
        assert time == time_of(slot) and first == f"block{slot}" and slot % SKIP_EVERY != 3


def test_the_anchor_search_gives_up_after_its_tries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(q, "ANCHOR_TRIES", 1)
    client, _ = public_client(FakeChain([], last_time=BASE + 100_000))
    with pytest.raises(q.QuoteError, match="no anchor"):
        q.anchor(client, BASE + 50_000, (slot_of(BASE + 1000), BASE + 1000))


def test_aim_always_moves_toward_the_window() -> None:
    assert q.aim(100, 999, 1000) > 100
    assert q.aim(100, 1000 + q.ANCHOR_SLACK + 1, 1000) < 100
    assert q.aim(100, 1000, 2000) == 100 + round((1000 + q.ANCHOR_SLACK / 2) * q.SLOTS_PER_SECOND)


def test_runs_cut_at_gaps_and_at_the_chunk_size() -> None:
    assert q.runs([0, 300, 600, 1200, 1500], 300, 2) == [[0, 300], [600], [1200, 1500]]
    assert q.runs([], 300, 2) == []


def test_a_skipped_slot_an_error_or_a_null_result_raise() -> None:
    with pytest.raises(q.Skipped):
        q.result_of(b'{"jsonrpc":"2.0","id":1,"error":{"code":-32007,"message":"skipped"}}')
    with pytest.raises(q.QuoteError):
        q.result_of(b'{"jsonrpc":"2.0","id":1,"error":{"code":-32000}}')
    with pytest.raises(q.QuoteError):
        q.result_of(b'{"jsonrpc":"2.0","id":1,"result":null}')
    with pytest.raises(q.QuoteError):
        q.result_of(b"<html>")
    assert q.result_of(b'{"result":[]}') == []
    assert not issubclass(q.QuoteError, q.Skipped)


def test_the_public_client_is_polite_and_patient() -> None:
    chain = FakeChain([], last_time=BASE + 100, script=[429] * 3)
    client, clock = public_client(chain)
    for _ in range(4):
        client.post(q.rpc_body("getSlot", [{}]))
    assert client.requests == 7 and [1.0, 2.0, 4.0] == [s for s in clock.sleeps if s >= 1.0]
    assert q.PUBLIC_PER_SECOND <= 4 and q.PUBLIC_MAX_TRIES == 8
    stuck = FakeChain([], last_time=BASE + 100, script=[429] * 9)
    client, _ = public_client(stuck)
    with pytest.raises(q.QuoteError, match=f"{q.PUBLIC_URL} answered 429 8 times"):
        client.post(q.rpc_body("getSlot", [{}]))


def test_the_public_client_never_exceeds_its_rate() -> None:
    client, clock = public_client(FakeChain([], last_time=BASE + 100))
    for _ in range(9):
        client.post(q.rpc_body("getSlot", [{}]))
    assert clock.now >= 8 / q.PUBLIC_PER_SECOND - 1e-9


def test_the_command_line_takes_the_public_route_on_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                            capsys: pytest.CaptureFixture[str]) -> None:
    chain = FakeChain(chain_entries(), BASE + 5000)
    urls: list[str] = []

    def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        urls.append(url)
        return chain(method, url, headers, body)

    monkeypatch.setattr(cli, "transport", transport)
    monkeypatch.setattr(cli.time, "sleep", lambda seconds: None)
    out = tmp_path / "solusd.parquet"
    args = ["fetch", "--from", str(BASE + 600), "--to", str(BASE + 1800), "--out", str(out), "--route", "public"]
    assert cli.main(args) == 0
    assert set(urls) == {q.PUBLIC_URL}
    assert len(q.read_checkpoint(tmp_path / "solusd.parquet.ckpt")) == 5
    assert "points_done 5" in capsys.readouterr().out


def test_the_pager_reads_on_until_it_sees_a_signature_older_than_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(q, "PAGE", 1)  # a page boundary between every two signatures
    entries = [(sig(name, time, 0), None) for name, time in (("a", 105), ("b", 101), ("c", 100), ("d", 99))]
    chain = FakeChain([(s | {"slot": slot_of(BASE + s["blockTime"])}, t) for s, t in entries], BASE + 200)
    pager = q.Pager(public_client(chain)[0], f"block{slot_of(BASE + 200)}")
    assert [s["signature"] for s in pager.down_to(100)] == ["a", "b", "c"]
    assert [s["signature"] for s in pager.down_to(50)] == ["d"]
    assert pager.exhausted and pager.down_to(0) == []


def test_an_anchor_found_from_below_is_never_before_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(q, "SLOTS_PER_SECOND", 0.5)  # the search undershoots and creeps up on the window
    client, _ = public_client(FakeChain([], last_time=BASE + 100_000))
    when = BASE + 20_000
    slot, time, _ = q.anchor(client, when, (slot_of(when - 1000), when - 1000))
    assert when <= time <= when + q.ANCHOR_SLACK


def test_the_alchemy_route_reads_helius_s_call_at_its_own_address(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                   capsys: pytest.CaptureFixture[str]) -> None:
    entries = chain_entries()
    chain = FakeHelius(helius_windows(entries, q.grid(BASE + 600, BASE + 1800)))
    urls: list[str] = []
    headers_seen: list[dict[str, str]] = []

    def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        urls.append(url)
        headers_seen.append(headers)
        return chain(method, url, headers, body)

    monkeypatch.setattr(cli, "transport", transport)
    monkeypatch.setattr(cli.time, "sleep", lambda seconds: None)
    out = tmp_path / "solusd.parquet"
    args = ["fetch", "--from", str(BASE + 600), "--to", str(BASE + 1800), "--out", str(out), "--route", "alchemy"]
    assert cli.main(args) == 0
    assert set(urls) == {cli.ALCHEMY_URL} and "/v2/" not in cli.ALCHEMY_URL  # no key in the address: the proxy adds it
    assert not any("authorization" in {k.lower() for k in h} for h in headers_seen)
    assert len(q.read_checkpoint(tmp_path / "solusd.parquet.ckpt")) == 5
    assert cli.ALCHEMY_PER_SECOND * 100 <= 200  # 100 compute units a call, a third of the free plan's 300 a second left
    assert len(urls) == 5  # one getTransactionsForAddress a grid point: the Helius route's call
