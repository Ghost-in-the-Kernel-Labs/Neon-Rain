"""TODO 10.8 step 6: Avalanche holders' histories, offline (`scripts/checks/avaxhistory.py`): the holders from the
census's frames, R-056's rule from their count, the cap of 200 back from the first buy, never before t − L."""
from pathlib import Path

import polars as pl
import pytest
from avax_fake import Chain, client

from neonrain.chain.windows import holder_sampled
from neonrain.tokenharness.market import LABELS, SWAPS
from scripts.checks import avaxhistory

T = 1_800_000_000
L = avaxhistory.LOOKBACK
WALLET = "0x" + "a1" * 20


def native(block: int, second: int) -> dict:
    return {"nativeTransaction": {"txHash": hex(block), "blockNumber": str(block), "blockTimestamp": second}}


def entry(height: int = 10_000, time: int = T) -> avaxhistory.Entry:
    return avaxhistory.Entry(WALLET, "0x" + "11" * 20, time, height, 3, holder_sampled(WALLET))


def fetched(tmp_path: Path, rows: list[dict]) -> tuple[list[dict], bool, int, Chain]:
    chain = Chain(lambda b: b, 1)
    chain.data[f"addresses/{WALLET}/transactions"] = rows
    got = avaxhistory.history(client(chain, tmp_path), entry())
    return (*got, chain)


def test_the_history_is_capped_at_200_counting_back_from_the_first_buy(tmp_path: Path) -> None:
    rows = [native(9_000 + k, T - 10_000 + k) for k in range(250)] + [native(10_000, T), native(10_001, T + 1)]
    kept, capped, reach, chain = fetched(tmp_path, rows)
    assert capped and len(kept) == 200 and len(chain.served) == 2  # two pages, the newest first
    assert reach == T - 10_000 + 50  # the oldest of the 200
    assert all(r["nativeTransaction"]["blockTimestamp"] < T for r in kept)


def test_under_the_cap_the_history_reaches_back_to_t_minus_l(tmp_path: Path) -> None:
    rows = [native(9_000 + k, T - 10_000 + k) for k in range(150)]
    kept, capped, reach, _ = fetched(tmp_path, rows)
    assert not capped and len(kept) == 150 and reach == T - L


def test_rows_before_t_minus_l_are_dropped_and_do_not_cap(tmp_path: Path) -> None:
    rows = [native(1_000 + k, T - L - 500 + k) for k in range(100)] + [native(9_000 + k, T - 100 + k) for k in range(100)]
    kept, capped, reach, _ = fetched(tmp_path, rows)
    assert not capped and len(kept) == 100 and reach == T - L


def test_a_row_in_the_buys_second_from_an_earlier_block_is_not_before_the_buy(tmp_path: Path) -> None:
    kept, _, _, _ = fetched(tmp_path, [native(9_999, T), native(9_998, T - 1)])
    assert [r["nativeTransaction"]["blockTimestamp"] for r in kept] == [T - 1]


def batch(folder: Path, swaps: list[dict], labels: list[str]) -> None:
    folder.mkdir(parents=True)
    pl.DataFrame(swaps, schema=SWAPS).write_parquet(folder / "swaps.parquet")
    pl.DataFrame([{"chain": "avalanche", "address": a, "class": "contract"} for a in labels],
                 schema=LABELS).write_parquet(folder / "labels.parquet")


def swap(holder: str, launch: str, height: int, side: str = "buy") -> dict:
    return {"chain": "avalanche", "launch_id": launch, "time": T + height, "height": height, "index": 1,
            "holder_id": holder, "side": side, "token_amount": 1.0, "quote_amount": 1.0, "venue_id": "v"}


def test_every_buyer_is_an_entry_at_its_first_buy_with_the_mod_four_column(tmp_path: Path) -> None:
    a, b, router = ("0x" + c * 20 for c in ("a1", "b2", "26"))
    batch(tmp_path / "batch_100", [swap(a, "x", 5), swap(a, "x", 3), swap(b, "x", 4, "sell"), swap(router, "x", 2)],
          [router])
    batch(tmp_path / "batch_200", [swap(a, "y", 9), swap(b, "y", 8)], [])
    found = avaxhistory.entries(tmp_path)
    assert [(e.wallet, e.launch_id, e.height) for e in found] == [(a, "x", 3), (b, "y", 8), (a, "y", 9)]
    assert [e.sampled for e in found] == [holder_sampled(a), holder_sampled(b), holder_sampled(a)]


def test_the_rule_is_every_holder_only_under_forty_thousand_requests() -> None:
    few = [entry()] * 20_000
    assert avaxhistory.rule(few)["rule"] == "all"
    assert avaxhistory.rule(few + [entry()])["rule"] == "sampled"


def test_a_stopped_history_run_resumes_and_writes_the_wallets_frame(tmp_path: Path) -> None:
    chain = Chain(lambda b: b, 1)
    other = "0x" + "b2" * 20
    chain.data[f"addresses/{WALLET}/transactions"] = [native(9_000, T - 5)]
    chain.data[f"addresses/{other}/transactions"] = []
    found = [entry(), avaxhistory.Entry(other, "0x" + "11" * 20, T, 10_000, 4, True)]
    assert avaxhistory.run(client(chain, tmp_path), found, "all", tmp_path, limit=1)["fetched"] == 1
    with (tmp_path / "histories.jsonl").open("a") as out:
        out.write('{"wallet": "0xb2')
    assert avaxhistory.run(client(chain, tmp_path), found, "all", tmp_path)["fetched"] == 1
    frame = avaxhistory.wallets(tmp_path)
    assert frame.select("wallet", "rows", "capped", "history_from").rows() == \
        [(WALLET, 1, False, T - L), (other, 0, False, T - L)]
    assert frame.schema == pl.Schema(avaxhistory.WALLETS)


@pytest.mark.parametrize("chosen, wanted", [("sampled", 1), ("all", 2)])
def test_the_sampled_rule_fetches_only_the_mod_four_holders(tmp_path: Path, chosen: str, wanted: int) -> None:
    chain = Chain(lambda b: b, 1)
    found = [avaxhistory.Entry(f"0x{k:040x}", "x", T, 10, 1, k == 1) for k in (1, 2)]
    for e in found:
        chain.data[f"addresses/{e.wallet}/transactions"] = []
    assert avaxhistory.run(client(chain, tmp_path), found, chosen, tmp_path)["fetched"] == wanted
