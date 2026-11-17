"""R-059's live fetch, slice (iii), offline (`scripts/checks/frontlive.py`): `test_chain_arena`'s hand-built launch
served by `avax_fake`'s chain (made-up addresses, no chain data), fetched live as the census fetches it."""
import json
import re
from pathlib import Path

import polars as pl
import pytest
from avax_fake import Chain, Clock
from test_avax_census import header, serve
from test_chain_arena import ALICE, T0, TOKEN, UNIT, Story, migrated

from scripts.checks import avaxcensus, avaxclient, avaxframes, frontlive

ROOT = Path(__file__).resolve().parents[1]


class Meta:
    """The fake chain with the Data API's `addresses/<a>` (a deployment transaction, or 404 for an unknown one)."""

    def __init__(self, chain: Chain, deployed: dict[str, str | None]) -> None:
        self.chain, self.deployed = chain, deployed

    def __call__(self, method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
        found = re.search(r"/addresses/(0x[0-9a-f]{40})\?", url)
        if found is None:
            return self.chain(method, url, headers, body)
        self.chain.served.append(url)
        if found.group(1) not in self.deployed:
            return 404, b'{"message": "not found"}'
        tx = self.deployed[found.group(1)]
        return 200, json.dumps({"deploymentDetails": {"txHash": tx}} if tx else {}).encode()


def wired(chain: Chain, tmp: Path, deployed: dict | None = None) -> tuple:
    """(client, blocks, guard) over the chain, the shared limiters under tmp/locks, the live ones under tmp/live."""
    clock = Clock()
    shared = {"rpc": avaxclient.Limiter(tmp / "locks", "rpc", clock, clock.sleep),
              "data": avaxclient.Limiter(tmp / "locks", "data", clock, clock.sleep, avaxclient.DAILY_CAP)}
    client, guard = frontlive.make_client(Meta(chain, {TOKEN: "0xc1"} if deployed is None else deployed), shared, tmp / "live", clock,
                                          clock.sleep)
    return client, avaxclient.Blocks(client), guard


def census_swaps(chain: Chain, tmp: Path) -> pl.DataFrame:
    """The census's swaps of the same launch on the same chain."""
    client, blocks, _ = wired(chain, tmp / "census")
    record = avaxcensus.fetch_launch(client, blocks, {"tx": "0xc1", "block": 100, "time": T0, "method": "0x30f51a46"})
    return avaxframes.batch([record]).frames["swaps"]


def test_a_live_fetch_counts_first_and_writes_the_census_frames(tmp_path: Path) -> None:
    chain = serve(migrated())
    client, blocks, guard = wired(chain, tmp_path)
    counted = frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN.upper().replace("0X", "0x"))
    assert counted["requests"] == guard.sent + 3 + frontlive.POOL_READS  # three other transactions, a migrated pool
    assert counted["transactions"] == 4 and counted["migrated"] and not counted["over"] and not counted["cached"]
    spent = guard.sent
    assert frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN)["requests"] == counted["requests"]
    assert guard.sent == spent  # the kept plan answers with no request
    found = frontlive.fetch(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 1_900_000_000.5)
    assert found["requests"] == guard.sent == counted["requests"]
    assert (found["truncated"], found["observed_until"], found["route"]) == (False, T0 + avaxcensus.AGE - 1,
                                                                             frontlive.ROUTE)
    folder = tmp_path / "live/avalanche" / TOKEN
    assert pl.read_parquet(folder / "swaps.parquet").equals(census_swaps(serve(migrated()), tmp_path))
    assert pl.read_parquet(folder / "launches.parquet")["observed_until"].to_list() == [T0 + avaxcensus.AGE - 1]
    assert json.loads((folder / "counts.json").read_text())["pools"][0]["liquidity_at_end"] == 10 ** 22
    assert json.loads((folder / frontlive.RECORD).read_text()) == found
    ledger = [json.loads(x) for x in (tmp_path / "live/ledger.jsonl").read_text().splitlines()]
    assert ledger == [{"time": 1_900_000_000, "network": "avalanche", "launch": TOKEN, "requests": guard.sent,
                       "truncated": False}]
    assert frontlive.fetch(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 0) == found  # cached: no request
    assert guard.sent == found["requests"]


@pytest.mark.parametrize("deployed", [{}, {TOKEN: None}, {TOKEN: "0xa1"}, {TOKEN: "0xc9"}])
def test_anything_but_a_launch_of_the_launchpad_is_refused(tmp_path: Path, deployed: dict) -> None:
    chain = serve(migrated())  # 0xa1 is a buy (no Create); 0xc9 holds a Create of another token
    story = Story()
    story.log("0xc9", 101, 5, avaxcensus.arena.LAUNCHPAD, [avaxcensus.arena.CREATE],
              "0x" + "".join(format(v, "064x") for v in [7] + [0] * 9 + [int("0x" + "22" * 20, 16), 0]))
    chain.receipts["0xc9"] = story.receipts["0xc9"]
    client, blocks, guard = wired(chain, tmp_path, deployed)
    with pytest.raises(frontlive.LiveError, match=f"not a launch of {avaxcensus.arena.LAUNCHPAD}: no decoder"):
        frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN)
    assert not (tmp_path / "live/avalanche" / TOKEN / "work/plan.json").exists()


def test_a_token_that_is_not_an_address_is_refused_before_any_request(tmp_path: Path) -> None:
    client, blocks, guard = wired(serve(migrated()), tmp_path)
    for token in ("0x12", "0x" + "g" * 40, "pump"):
        with pytest.raises(frontlive.LiveError, match="not an address"):
            frontlive.count(client, blocks, guard, tmp_path / "live", token)
    assert guard.sent == 0


def test_a_launch_too_large_to_count_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def counting(folder: Path) -> tuple:
        chain = serve(migrated())
        chain.page = 1  # a page a row: six pages
        return (*wired(chain, folder), folder / "live")
    client, blocks, guard, live = counting(tmp_path / "a")
    needed = frontlive.count(client, blocks, guard, live, TOKEN)["spent"]
    assert needed == guard.sent and needed <= frontlive.COUNT_CAP
    monkeypatch.setattr(frontlive, "COUNT_CAP", needed - 1)
    client, blocks, guard, live = counting(tmp_path / "b")
    with pytest.raises(frontlive.LiveError, match="too large to count"):
        frontlive.count(client, blocks, guard, live, TOKEN)
    assert guard.sent == needed - 1 and not (live / "avalanche" / TOKEN / "work/plan.json").exists()


def many_buys() -> Story:
    """A create and ten buys, one block apart."""
    story = Story().create()
    for k in range(10):
        story.trade(f"0xa{k}", 101 + k, T0 + 10 * (k + 1), ALICE, 100, UNIT)
    return story


def test_over_the_cap_is_refused_and_the_oldest_part_fetched_on_a_second_choice(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client, blocks, guard = wired(serve(many_buys()), tmp_path)
    counted = frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN)
    monkeypatch.setattr(frontlive, "FETCH_CAP", counted["spent"] + 4)
    assert frontlive.summary(frontlive.read_plan(tmp_path / "live/avalanche" / TOKEN / "work"))["over"]
    with pytest.raises(frontlive.LiveError, match=f"{counted['requests']} requests, over the"):
        frontlive.fetch(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 0)
    found = frontlive.fetch(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 0, prefix=True)
    assert (found["truncated"], found["transactions"], found["of"]) == (True, 5, 11)
    assert found["requests"] == counted["spent"] + 4 == guard.sent
    swaps = pl.read_parquet(tmp_path / "live/avalanche" / TOKEN / "swaps.parquet")
    assert swaps["height"].to_list() == [101, 102, 103, 104]  # the oldest four buys, whole transactions
    assert found["observed_until"] == T0 + 40 == swaps["time"].max()  # the last trade read
    launches = pl.read_parquet(tmp_path / "live/avalanche" / TOKEN / "launches.parquet")
    assert launches.columns == ["chain", "launch_id", "created", "observed_until"]  # no end, end kind or rug
    assert launches["observed_until"].to_list() == [T0 + 40]
    assert json.loads((tmp_path / "live/ledger.jsonl").read_text())["truncated"] is True


def test_the_prefix_counts_a_pool_once_its_migration_is_in(monkeypatch: pytest.MonkeyPatch) -> None:
    plan = {"spent": 10, "others": ["t1", "t2", "t3", "t4"], "pool_at": 2}  # t3 is the first in the pool
    for cap, kept in ((9, 0), (12, 2), (13, 2), (13 + frontlive.POOL_READS, 3), (20 + frontlive.POOL_READS, 4)):
        monkeypatch.setattr(frontlive, "FETCH_CAP", cap)
        assert frontlive.fitting(plan) == kept, cap


def test_a_stopped_fetch_keeps_its_checkpoint_and_resumes(tmp_path: Path) -> None:
    chain = serve(many_buys())
    client, blocks, guard = wired(chain, tmp_path)
    frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN)
    real = chain.rpc
    calls = {"n": 0}

    def flaky(method: str, params: list) -> object:
        calls["n"] += method == "eth_getTransactionReceipt"
        if calls["n"] == 4:
            chain.fail.append(413)  # the request after the fourth receipt
        return real(method, params)
    chain.rpc = flaky
    with pytest.raises(frontlive.Stopped, match="413"):
        frontlive.fetch(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 0)
    kept = (tmp_path / "live/avalanche" / TOKEN / "work/receipts.jsonl").read_text().splitlines()
    assert len(kept) == 1 + 4 and not (tmp_path / "live/avalanche" / TOKEN / frontlive.RECORD).exists()
    chain.rpc = real
    again, again_blocks, again_guard = wired(chain, tmp_path)
    found = frontlive.fetch(again, again_blocks, again_guard, tmp_path / "live", TOKEN, lambda: 0)
    assert again_guard.sent == 10 - 4  # the receipts not yet read, none twice
    assert found["requests"] == guard.sent + again_guard.sent and found["transactions"] == 11


def test_429s_past_fifteen_percent_stop_a_fetch() -> None:
    answers = iter([429] * 3 + [200] * 24 + [429] * 2)
    guard = frontlive.Guard(lambda method, url, headers, body: (next(answers), b"{}"))
    for _ in range(28):
        guard("GET", "https://x/y", {}, None)  # 3 of 3 (judged from 20 on), 3 of 20, 4 of 28: not past 15%
    with pytest.raises(frontlive.Stopped, match="5 of 29 requests answered 429"):
        guard("GET", "https://x/y", {}, None)


def test_one_live_fetch_at_a_time(tmp_path: Path) -> None:
    client, blocks, guard = wired(serve(migrated()), tmp_path)
    with frontlive.one_at_a_time(tmp_path / "live"), pytest.raises(frontlive.LiveError, match="one at a time"):
        frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN)


def test_the_live_day_is_capped_per_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(frontlive, "DAILY", 3)
    client, blocks, guard = wired(serve(migrated()), tmp_path)
    with pytest.raises(avaxclient.DailyCap):
        frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN)
    assert (tmp_path / "live/.limit_live_rpc.json").exists() and (tmp_path / "live/.limit_live_data.json").exists()


def test_a_launch_younger_than_seven_days_is_read_to_the_head(tmp_path: Path) -> None:
    story = migrated()
    chain = serve(story)
    chain.head = 400  # T0 + 1,800 s
    client, blocks, guard = wired(chain, tmp_path)
    found = frontlive.fetch(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 0)
    assert found["observed_until"] == header(400) and not found["truncated"]
    assert pl.read_parquet(tmp_path / "live/avalanche" / TOKEN / "swaps.parquet").height == 2


def test_only_the_front_end_names_the_live_folder() -> None:
    names = re.compile(r"""nr-data/live|/\s*["']live["']|["']live/|FOLDER\s*=\s*["']live["']""")
    allowed = {"scripts/checks/frontend.py", "scripts/checks/frontlive.py", "scripts/checks/frontlive_sol.py",
               "scripts/frontend.py"}  # frontlive_sol (Solana's writer of the folder) names it through FOLDER
    found = {str(p.relative_to(ROOT)) for folder in ("scripts", "neonrain") for p in (ROOT / folder).rglob("*.py")
             if names.search(p.read_text())}
    assert found <= allowed and "scripts/checks/frontlive.py" in found
    assert frontlive.FOLDER == "live"




def test_a_live_count_keeps_the_name_in_its_folder_counted_and_never_in_the_table(tmp_path: Path) -> None:
    from test_frontnames import abi

    chain = serve(migrated())
    chain.transactions["0xc1"] = {"hash": "0xc1", "to": avaxcensus.arena.LAUNCHPAD,
                                  "input": abi("0x30f51a46", [b"Live", b"LV"])}
    client, blocks, guard = wired(chain, tmp_path)
    first = frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN)["spent"]
    folder = tmp_path / "live/avalanche" / TOKEN
    assert json.loads((folder / frontlive.NAME).read_text()) == {"address": TOKEN, "tx": "0xc1", "name": "Live",
                                                                 "symbol": "LV"}
    assert frontlive.live_names(tmp_path, "avalanche") == [{"address": TOKEN, "tx": "0xc1", "name": "Live",
                                                            "symbol": "LV", "live": True}]
    (folder / "work/plan.json").unlink()  # counted again: the folder has the name, no request for it
    client, blocks, guard = wired(chain, tmp_path)
    assert frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN)["spent"] == first - 1
    found = frontlive.fetch(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 0)
    ledger = [json.loads(x) for x in (tmp_path / "live/ledger.jsonl").read_text().splitlines()]
    assert ledger[-1]["requests"] == found["requests"] == guard.sent  # the ledger counts what the count spent
    assert not (tmp_path / "names").exists()


def test_a_name_in_the_table_is_not_read_again_live(tmp_path: Path) -> None:
    from scripts.checks import frontnames

    frontnames.append(frontnames.table(tmp_path, "avalanche"),
                      [{"address": TOKEN, "tx": "0xc1", "name": "Census", "symbol": "C"}])
    before = frontnames.table(tmp_path, "avalanche").read_text()
    spent = {}
    for name, folder in (("named", tmp_path), ("unnamed", tmp_path / "other")):
        client, blocks, guard = wired(serve(migrated()), folder)
        spent[name] = frontlive.count(client, blocks, guard, folder / "live", TOKEN)["spent"]
    assert spent["named"] == spent["unnamed"] - 1 <= frontlive.COUNT_CAP  # the name's request, inside the 60
    assert not (tmp_path / "live/avalanche" / TOKEN / frontlive.NAME).exists()
    assert frontnames.table(tmp_path, "avalanche").read_text() == before  # read, never written
