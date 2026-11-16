"""TODO 10.8 step 5: Avalanche's census fetch and its frames, offline (`scripts/checks/avaxcensus.py`,
`avaxframes.py`), on `test_chain_arena`'s hand-built launch served by a fake chain."""
import json
from pathlib import Path

import polars as pl
from avax_fake import Chain, client
from test_chain_arena import ID, POOL_ID, T0, TOKEN, Story, migrated

from neonrain.chain import arena
from scripts.checks import avaxcensus, avaxclient, avaxframes

LIQUIDITY = 10 ** 22


def header(block: int) -> int:
    return T0 - 600 + 6 * block  # block 100, the create's, is T0


def native(tx: str, block: int, second: int, method: str) -> dict:
    return {"nativeTransaction": {"txHash": tx, "blockNumber": str(block), "blockTimestamp": second,
                                  "method": {"methodHash": method}}}


def serve(story: Story, extra_creates: list[dict] = ()) -> Chain:
    """The story's receipts (its pool logs in their transactions' receipts, as the RPC serves them), its transfer
    rows plus one after its 7 days, the launchpad's transactions, the position's liquidity."""
    chain = Chain(header, 200_000)
    for k, (tx, receipt) in enumerate(story.receipts.items()):
        chain.receipts[tx] = {**receipt, "transactionIndex": hex(k), "logs": list(receipt["logs"])}
    for row in story.pool_logs:
        logs = chain.receipts.setdefault(row["transactionHash"], {"status": "0x1", "logs": []})["logs"]
        if row not in logs:
            logs.append(row)
    late = {**story.rows[-1], "blockNumber": "150000", "blockTimestamp": T0 + avaxcensus.AGE + 5, "txHash": "0xff"}
    edge = {**story.rows[-1], "blockNumber": "100000", "blockTimestamp": T0 + avaxcensus.AGE, "txHash": "0xfe"}
    chain.data[f"tokens/{TOKEN}/transfers"] = story.rows + [late, edge]  # after the 7 days by block, by second
    chain.data[f"addresses/{arena.LAUNCHPAD}/transactions"] = [
        native("0xc1", 100, T0, "0x30f51a46"), native("0xb1", 99, T0 - 6, "0xdeadbeef"),
        native("0x0e", 98, T0 - 20, "0xa9b3f3e5"), *extra_creates]
    chain.calls[avaxcensus.POSITION_LIQUIDITY + format(1, "064x")] = hex(LIQUIDITY)
    for extra in extra_creates:
        chain.receipts[extra["nativeTransaction"]["txHash"]] = {"status": "0x1", "logs": [], "transactionIndex": "0x0"}
    chain.page = 2
    return chain


def test_a_migrated_launch_is_fetched_whole_and_becomes_its_frames(tmp_path: Path) -> None:
    story = migrated()
    chain = serve(story, [native("0xc9", 101, T0 + 6, "0xa9b3f3e5")])
    made = client(chain, tmp_path / "locks")
    counts = avaxcensus.run(made, avaxclient.Blocks(made), tmp_path, T0 - 10, T0 + 10)
    assert counts == {"creates": 2, "fetched": 2, "done": 2}  # the other method and the earlier create left out
    lines = [json.loads(line) for line in (tmp_path / "launches.jsonl").read_text().splitlines()]
    assert [(r["tx"], r["creates_in_receipt"]) for r in lines] == [("0xc1", 1), ("0xc9", 0)]
    launch = lines[0]
    assert launch["id"] == ID and launch["token"] == TOKEN and len(launch["rows"]) == len(story.rows)
    pool = launch["pool"]
    assert (pool["pool_id"], pool["position"], pool["liquidity_at_end"]) == (POOL_ID, 1, LIQUIDITY)
    assert pool["sample"]["only_logs"] == pool["sample"]["only_receipts"] == 0
    summary = avaxframes.run(tmp_path)
    assert summary["ids"] == {"first": ID, "last": ID, "present": 1, "missing": 0, "repeated": 0}
    folder = tmp_path / f"batch_{ID // 100 * 100}"
    swaps = pl.read_parquet(folder / "swaps.parquet")
    assert swaps.height == len(story.extract().swaps) == 2
    assert pl.read_parquet(folder / "launches.parquet")["observed_until"].to_list() == [T0 + avaxcensus.AGE - 1]
    batch_counts = json.loads((folder / "counts.json").read_text())
    assert batch_counts["left_out"] == {"creates_in_receipt_0": 1}
    assert batch_counts["pools"][0]["liquidity_at_end"] == LIQUIDITY


def test_a_stopped_census_resumes_at_the_launch_it_stopped_in(tmp_path: Path) -> None:
    chain = serve(migrated(), [native("0xc9", 101, T0 + 6, "0xa9b3f3e5")])
    made = client(chain, tmp_path / "locks")
    assert avaxcensus.run(made, avaxclient.Blocks(made), tmp_path, T0 - 10, T0 + 10, limit=1)["fetched"] == 1
    with (tmp_path / "launches.jsonl").open("a") as out:
        out.write('{"tx": "0xc9", "rows": [')  # stopped while writing the second launch
    pages = len([u for u in chain.served if "glacier" in u and "addresses" in u])
    again = client(chain, tmp_path / "locks")
    assert avaxcensus.run(again, avaxclient.Blocks(again), tmp_path, T0 - 10, T0 + 10) == \
        {"creates": 2, "fetched": 1, "done": 2}
    assert len([u for u in chain.served if "glacier" in u and "addresses" in u]) == pages  # creates read once
    assert [json.loads(x)["tx"] for x in (tmp_path / "launches.jsonl").read_text().splitlines()] == ["0xc1", "0xc9"]


def test_token_ids_are_counted_contiguous_or_not() -> None:
    assert avaxcensus.ids([5, 6, 7]) == {"first": 5, "last": 7, "present": 3, "missing": 0, "repeated": 0}
    assert avaxcensus.ids([5, 7, 7, 9]) == {"first": 5, "last": 9, "present": 3, "missing": 2, "repeated": 1}
    assert avaxcensus.ids([])["present"] == 0


def test_the_pool_sample_counts_what_each_route_has_alone(tmp_path: Path) -> None:
    story = migrated()
    chain = serve(story)
    seen = avaxcensus.pool_logs(list(chain.receipts.values()), POOL_ID)
    unseen = {**seen[-1], "blockNumber": hex(250), "logIndex": "0x1", "transactionHash": "0xee"}
    chain.extra_logs = [unseen]
    made = client(chain, tmp_path)
    got = avaxcensus.sample_check(made, POOL_ID, [180, 300], seen + [{**seen[0], "blockNumber": hex(5000)}])
    assert got == {"windows": 2, "only_logs": 1, "only_receipts": 0}
    assert avaxcensus.sample_check(made, POOL_ID, [4950], seen + [{**seen[0], "blockNumber": hex(5000)}]) == \
        {"windows": 1, "only_logs": 0, "only_receipts": 1}
    starts = avaxcensus.sample_windows(POOL_ID, 200, 100_000)
    assert len(starts) == avaxcensus.SAMPLE_WINDOWS and starts == avaxcensus.sample_windows(POOL_ID, 200, 100_000)
    assert all(200 <= s and s + 99 <= 100_000 for s in starts)
