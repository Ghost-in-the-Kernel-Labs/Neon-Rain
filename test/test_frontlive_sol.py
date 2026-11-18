"""R-059's Solana live fetch, slice (iii), offline (`scripts/checks/frontlive_sol.py`, `frontcheck.py`,
`scripts/frontend_check.py`, the server's `--live-solana`): `test_chain_pump`'s hand-built launch (made-up addresses,
no chain data) served by a fake public RPC and a fake Helius; no request leaves the test."""
import copy
import json
from pathlib import Path

import polars as pl
import pytest
from avax_fake import Clock
from test_chain_pump import FEE, MINT, addr, row, story
from test_launchfetch import Helius, fetcher_for

from neonrain.chain import pump
from neonrain.chain.tx import b58encode
from scripts import frontend as server
from scripts import frontend_check as cli
from scripts.checks import avaxclient, frontcheck, frontlive, frontnames, launchfetch, quoteusd
from scripts.checks import frontlive_sol as sol

NOW = 1_800_000_000.0  # avax_fake's Clock: long after the story's seconds (1,000 to 1,101)
FULL = "buy sell share burn two_buys migration pool_buy"


def borsh(text: str) -> bytes:
    raw = text.encode()
    return len(raw).to_bytes(4, "little") + raw


def signed(rows: list[dict]) -> list[dict]:
    """The rows with a signature each and the create's instruction data naming the launch (as `getTransaction`)."""
    rows = copy.deepcopy(rows)
    for k, found in enumerate(rows):
        found["transaction"]["signatures"] = [f"sig{k}"]
        for ins in found["transaction"]["message"]["instructions"]:
            if ins.get("programId") == pump.PUMP and (ins.get("accounts") or [None])[0] == MINT:
                ins["data"] = b58encode(frontnames.PUMP_CREATES[1] + borsh("Rain") + borsh("RN") + bytes(8))
    return rows


class Solana:
    """The public RPC's getSignaturesForAddress (newest first, `before`, `limit`, at most `page`) and getTransaction
    (no transactionIndex: the signature carries it); `fail` statuses are answered first."""

    def __init__(self, rows: list[dict], page: int = 1000) -> None:
        self.rows = {r["transaction"]["signatures"][0]: r for r in rows}
        self.sigs = sorted(({"signature": s, "slot": r["slot"], "transactionIndex": r["transactionIndex"],
                             "blockTime": r["blockTime"], "err": r["meta"]["err"], "memo": None}
                            for s, r in self.rows.items()), key=lambda s: (s["slot"], s["transactionIndex"]),
                           reverse=True)
        self.page, self.fail, self.calls = page, [], []

    def __call__(self, method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
        assert method == "POST" and url == quoteusd.PUBLIC_URL  # the public route only: never Helius
        call = json.loads(body or b"")
        self.calls.append(call["method"])
        status = self.fail.pop(0) if self.fail else 200
        if status != 200:
            return status, b'{"error": {"code": 429, "message": "Too many requests"}}'
        return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": getattr(self, call["method"])(*call["params"])}
                               ).encode()

    def getSignaturesForAddress(self, address: str, options: dict) -> list[dict]:  # noqa: N802 (the RPC's name)
        listed = self.sigs if address == MINT else []
        at = next((k + 1 for k, s in enumerate(listed) if s["signature"] == options.get("before")), 0)
        return listed[at:at + min(options["limit"], self.page)]

    def getTransaction(self, signature: str, options: dict) -> dict | None:  # noqa: N802
        assert options == {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1, "commitment": "finalized"}
        found = self.rows.get(signature)
        return None if found is None else {k: v for k, v in found.items() if k != "transactionIndex"}


def wired(chain: Solana, tmp: Path, now: float = NOW) -> tuple:
    """(client, guard, clock) over the chain: the shared limiter under tmp/sol, the live day under tmp/live."""
    clock = Clock(now)
    return (*sol.make_client(chain, tmp / "sol", tmp / "live", clock, clock.sleep), clock)


def failed_row() -> dict:
    return row(101, 20, 1001, [], err={"InstructionError": [0, {"Custom": 6001}]})


def late_row() -> dict:
    """A buy one second past the seven days: outside the window."""
    late = copy.deepcopy(story("buy")[1])
    late.update(slot=900, blockTime=1000 + launchfetch.AGE)
    return late


def public_chain() -> Solana:
    """The launch, a failed transaction and a trade past the seven days."""
    return Solana(signed(story(FULL)) + extra_rows())


def extra_rows() -> list[dict]:
    """The failed transaction and the late trade, signed `failed` and `late`."""
    rows = signed([failed_row(), late_row()])
    rows[0]["transaction"]["signatures"], rows[1]["transaction"]["signatures"] = ["failed"], ["late"]
    return rows


def helius_window() -> launchfetch.Window:
    """launchfetch's frames of the same launch through the Helius route (succeeded rows only, as Helius filters)."""
    rows = signed(story(FULL))
    chain = {pump.MINT_AUTHORITY: [rows[0]], MINT: rows + [extra_rows()[1]]}
    return launchfetch.fetch_window(fetcher_for(Helius(chain)), 1000, 1064, Clock())


def test_the_public_route_writes_launchfetchs_frames_of_the_helius_route(tmp_path: Path) -> None:
    chain = public_chain()
    client, guard, clock = wired(chain, tmp_path)
    counted = sol.count(client, guard, tmp_path / "live", MINT, clock)
    assert counted["spent"] == guard.sent == 3  # one page, an empty page, the create's transaction
    assert counted["transactions"] == 1 + 7 and counted["requests"] == 3 + 7  # the failed and the late not counted
    assert not counted["over"] and not counted["cached"]
    found = sol.fetch(client, guard, tmp_path / "live", MINT, lambda: 1_900_000_000.5)
    assert found["requests"] == guard.sent == counted["requests"] and not found["truncated"]
    assert (found["observed_until"], found["route"]) == (1000 + launchfetch.AGE - 1, sol.ROUTE)
    folder = tmp_path / "live/solana" / MINT
    helius = helius_window()
    for name in launchfetch.SCHEMAS:  # the offline twin of `scripts/frontend_check.py`: every frame, not swaps only
        assert pl.read_parquet(folder / f"{name}.parquet").equals(helius.frames[name]), name
    assert pl.read_parquet(folder / "swaps.parquet").height == 6
    assert json.loads((folder / frontlive.RECORD).read_text()) == found
    assert json.loads((folder / frontlive.NAME).read_text()) == {"address": MINT, "tx": "sig0", "name": "Rain",
                                                                 "symbol": "RN"}
    ledger = [json.loads(x) for x in (tmp_path / "live/ledger.jsonl").read_text().splitlines()]
    assert ledger == [{"time": 1_900_000_000, "network": "solana", "launch": MINT, "requests": guard.sent,
                       "truncated": False}]
    assert "failed" not in chain.calls and sol.fetch(client, guard, tmp_path / "live", MINT, clock) == found
    assert guard.sent == found["requests"]  # cached: no request
    assert not (tmp_path / "names").exists() and (tmp_path / "live/.limit_live_solana.json").exists()


def test_anything_but_a_pump_fun_launch_is_refused_at_its_oldest_transaction(tmp_path: Path) -> None:
    other = signed(story("buy"))
    other[0]["transaction"]["message"]["instructions"][0]["accounts"][0] = addr(99)  # a create of another mint
    plain = signed(story("buy"))[1:]  # no create: the oldest is a buy
    for k, rows in enumerate(([], other, plain)):
        client, guard, clock = wired(Solana(rows), tmp_path / str(k))
        with pytest.raises(frontlive.LiveError, match="not a launch of pump.fun: no decoder"):
            sol.count(client, guard, tmp_path / str(k) / "live", MINT, clock)
        assert not (tmp_path / str(k) / "live/solana" / MINT / "work/plan.json").exists()


def test_a_token_that_is_not_a_solana_address_is_refused_before_any_request(tmp_path: Path) -> None:
    client, guard, clock = wired(public_chain(), tmp_path)
    for token in ("0x" + "11" * 20, "short", MINT[:-1] + "0", "O" * 40):
        with pytest.raises(frontlive.LiveError, match="not a Solana address"):
            sol.count(client, guard, tmp_path / "live", token, clock)
    assert guard.sent == 0


def test_a_launch_too_large_to_count_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sol, "PAGE", 1)  # a signature a page: ten pages and an empty one
    client, guard, clock = wired(public_chain(), tmp_path / "a")
    needed = sol.count(client, guard, tmp_path / "a/live", MINT, clock)["spent"]
    assert needed == guard.sent == 10 + 1 + 1
    monkeypatch.setattr(frontlive, "COUNT_CAP", needed - 1)
    client, guard, clock = wired(public_chain(), tmp_path / "b")
    with pytest.raises(frontlive.LiveError, match="too large to count"):
        sol.count(client, guard, tmp_path / "b/live", MINT, clock)
    assert guard.sent == needed - 2 and not (tmp_path / "b/live/solana" / MINT / "work/plan.json").exists()


def test_over_the_cap_is_refused_and_the_oldest_part_fetched_on_a_second_choice(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client, guard, clock = wired(public_chain(), tmp_path)
    counted = sol.count(client, guard, tmp_path / "live", MINT, clock)
    monkeypatch.setattr(frontlive, "FETCH_CAP", counted["spent"] + 2)
    with pytest.raises(frontlive.LiveError, match=f"{counted['requests']} requests, over the"):
        sol.fetch(client, guard, tmp_path / "live", MINT, clock)
    found = sol.fetch(client, guard, tmp_path / "live", MINT, clock, prefix=True)
    assert (found["truncated"], found["transactions"], found["of"]) == (True, 3, 8)
    assert found["requests"] == counted["spent"] + 2 == guard.sent
    swaps = pl.read_parquet(tmp_path / "live/solana" / MINT / "swaps.parquet")
    assert swaps["height"].to_list() == [100, 101, 102]  # the create's buy, the buy, the sell: whole transactions
    assert found["observed_until"] == 1002 == swaps["time"].max()  # the last trade read
    launches = pl.read_parquet(tmp_path / "live/solana" / MINT / "launches.parquet")
    assert launches.columns == ["chain", "launch_id", "created", "observed_until"]  # no end, end kind or rug
    assert launches["observed_until"].to_list() == [1002]
    assert json.loads((tmp_path / "live/ledger.jsonl").read_text())["truncated"] is True


def test_a_stopped_fetch_keeps_its_checkpoint_and_resumes(tmp_path: Path) -> None:
    chain = public_chain()
    client, guard, clock = wired(chain, tmp_path)
    sol.count(client, guard, tmp_path / "live", MINT, clock)
    chain.calls.clear()
    real = chain.getTransaction

    def flaky(signature: str, options: dict) -> dict | None:
        if chain.calls.count("getTransaction") == 4:
            chain.fail.append(413)  # the request after the fourth transaction
        return real(signature, options)
    chain.getTransaction = flaky
    with pytest.raises(frontlive.Stopped, match="413"):
        sol.fetch(client, guard, tmp_path / "live", MINT, clock)
    kept = (tmp_path / "live/solana" / MINT / "work/transactions.jsonl").read_text().splitlines()
    assert len(kept) == 1 + 4 and not (tmp_path / "live/solana" / MINT / frontlive.RECORD).exists()
    chain.getTransaction = real
    again, again_guard, _ = wired(chain, tmp_path)
    found = sol.fetch(again, again_guard, tmp_path / "live", MINT, clock)
    assert again_guard.sent == 7 - 4  # the transactions not yet read, none twice
    assert found["requests"] == guard.sent + again_guard.sent and found["transactions"] == 8


def test_429s_past_fifteen_percent_stop_and_the_day_is_capped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chain = public_chain()
    chain.fail = [429, 200] * 20  # every request once refused, then served: half 429s
    client, guard, clock = wired(chain, tmp_path / "a")
    sol.count(client, guard, tmp_path / "a/live", MINT, clock)  # 6 requests: judged from 20 on
    with pytest.raises(frontlive.Stopped, match="10 of 20 requests answered 429"):
        sol.fetch(client, guard, tmp_path / "a/live", MINT, clock)
    monkeypatch.setattr(frontlive, "DAILY", 2)
    client, guard, clock = wired(public_chain(), tmp_path / "b")
    with pytest.raises(avaxclient.DailyCap):
        sol.count(client, guard, tmp_path / "b/live", MINT, clock)
    with frontlive.one_at_a_time(tmp_path / "b/live"), pytest.raises(frontlive.LiveError, match="one at a time"):
        sol.count(client, guard, tmp_path / "b/live", MINT, clock)


def test_a_launch_younger_than_seven_days_is_read_to_a_minute_before_the_count(tmp_path: Path) -> None:
    client, guard, clock = wired(public_chain(), tmp_path, now=1002 + sol.LAG)  # the limiter moves it a second
    found = sol.fetch(client, guard, tmp_path / "live", MINT, clock)
    assert found["observed_until"] == 1003 and found["transactions"] == 4 and not found["truncated"]
    assert pl.read_parquet(tmp_path / "live/solana" / MINT / "swaps.parquet")["time"].max() == 1002


def test_a_name_in_the_table_is_not_kept_again_in_the_live_folder(tmp_path: Path) -> None:
    frontnames.append(frontnames.table(tmp_path, "solana"), [{"address": MINT, "tx": "sig0", "name": "T", "symbol": "T"}])
    client, guard, clock = wired(public_chain(), tmp_path)
    sol.count(client, guard, tmp_path / "live", MINT, clock)
    assert not (tmp_path / "live/solana" / MINT / frontlive.NAME).exists()


def universe(data: Path) -> None:
    """The Helius route's window written where the front end reads the universe."""
    launchfetch.write_window(data / "universe/day_000", helius_window())


def test_the_check_finds_the_two_routes_identical_and_says_the_first_difference(tmp_path: Path) -> None:
    universe(tmp_path / "data")
    client, guard, clock = wired(public_chain(), tmp_path)
    found = frontcheck.run(client, guard, tmp_path / "data", tmp_path / "scratch", MINT, clock)
    assert (found["universe"], found["public"], found["identical"]) == (6, 6, True)
    assert frontcheck.say(found).endswith(": identical") and not (tmp_path / "data/live").exists()
    missing = Solana([r for r in signed(story(FULL)) if r["slot"] != 102] + extra_rows())  # the sell is not served
    client, guard, clock = wired(missing, tmp_path / "other")
    found = frontcheck.run(client, guard, tmp_path / "data", tmp_path / "other/scratch", MINT, clock)
    assert (found["universe"], found["public"], found["identical"]) == (6, 5, False)
    assert found["first"]["row"] == 2 and found["first"]["universe"]["side"] == "sell"
    assert "first difference at row 2" in frontcheck.say(found)
    with pytest.raises(frontcheck.CheckError, match="not in the universe"):
        frontcheck.run(client, guard, tmp_path / "data", tmp_path / "x", addr(77), clock)


def test_the_check_command_runs_offline_and_refuses_a_folder_inside_the_repository(
        tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    universe(tmp_path / "data")
    clock = Clock(NOW)
    argv = ["--solana", MINT, "--data", str(tmp_path / "data"), "--scratch", str(tmp_path / "s"),
            "--locks", str(tmp_path / "sol")]
    assert cli.main(argv, public_chain(), clock, clock.sleep) == 0
    assert capsys.readouterr().out.strip().endswith("identical")
    inside = argv[:5] + [str(cli.ROOT / "scratch")] + argv[6:]
    assert cli.main(inside, public_chain(), clock, clock.sleep) == 2
    assert cli.main(argv[:5] + [str(tmp_path / "data/s")] + argv[6:], public_chain(), clock, clock.sleep) == 2


def solana_live(tmp_path: Path) -> server.Live:
    """The server's Live with the Solana route switched on, over the fake public RPC."""
    def make() -> tuple:
        client, guard, _ = wired(public_chain(), tmp_path)
        return client, guard
    return server.Live(tmp_path / "live", {"solana": server.solana(make)}, lambda: NOW)


def test_the_switch_off_answers_solana_off_and_on_counts_and_fetches(tmp_path: Path) -> None:
    off = server.real_live(tmp_path / "off", tmp_path / "avax", tmp_path / "sol")
    assert set(off.routes) == {"avalanche"}
    assert server.post(off, "/api/count", {"network": "solana", "token": MINT}) == (409, {"error": frontlive.SOLANA_OFF})
    on = server.real_live(tmp_path / "on", tmp_path / "avax", tmp_path / "sol", live_solana=True)
    assert set(on.routes) == {"avalanche", "solana"}  # built, no request sent
    assert not (tmp_path / "sol").exists() and not (tmp_path / "on").exists()
    live = solana_live(tmp_path)
    status, counted = server.post(live, "/api/count", {"network": "solana", "token": MINT})
    assert status == 200 and counted["transactions"] == 8
    assert server.post(live, "/api/count", {"network": "solana", "token": "0x12"})[0] == 400
    status, started = server.post(live, "/api/fetch", {"network": "solana", "token": MINT, "prefix": False})
    assert status == 202 and started["network"] == "solana"
    live.thread.join(30)
    assert live.read()["state"] == "done"
    view = server.answer(tmp_path, "/api/view", {"network": ["solana"], "token": [MINT]}, solana=True)[1]
    assert view["live"] is True and view["summary"]["trades"] == 6 and view["live_record"]["launch"] == MINT
    names = server.answer(tmp_path, "/api/names", {"network": ["solana"], "name": ["rain"]}, solana=True)[1]
    assert names["matches"] == [{"address": MINT, "name": "Rain", "symbol": "RN", "live": True}]
    assert FEE == pl.read_parquet(tmp_path / "live/solana" / MINT / "creates.parquet")["creator"][0]
