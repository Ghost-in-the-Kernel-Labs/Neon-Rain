"""R-058's third amendment, item 3: Avalanche's histories reader and entries (scripts/checks/avaxt08.py). A hand-built
histories folder (index, wallets, parts) in tmp_path; made-up addresses only, never a real row."""
import hashlib
import json
from pathlib import Path

import polars as pl
import pytest
from test_chain_arena_history import ROUTER, ZERO, leg, row

from neonrain.chain.windows import holder_sampled
from neonrain.tokenharness.market import SWAPS
from scripts.checks import avaxhistory, avaxt08, historyfetch, t08_real
from scripts.checks.t08_real import NotReady

ADDRESSES = [f"0x{n:040x}" for n in range(1, 400)]
SAMPLED = [a for a in ADDRESSES if holder_sampled(a)][:2]
NOT_SAMPLED = next(a for a in ADDRESSES if not holder_sampled(a))
L1, L2 = "0x" + "1" * 40, "0x" + "2" * 40
TOKEN = "0x" + "d" * 40


def item(who: str, launch: str, rows: list[dict]) -> dict:
    return {"wallet": who, "launch_id": launch, "first_buy_time": 5_000, "height": 900, "index": 1,
            "holder_sampled": holder_sampled(who), "history_from": 10, "capped": False, "rows": rows}


def wallet_rows(items: list[dict]) -> pl.DataFrame:
    return pl.DataFrame([{"wallet": i["wallet"], "launch_id": i["launch_id"], "first_buy_time": i["first_buy_time"],
                          "history_from": i["history_from"], "capped": i["capped"], "rows": len(i["rows"]),
                          "holder_sampled": i["holder_sampled"]} for i in items], schema=avaxhistory.WALLETS)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def store(folder: Path, parts: list[list[dict]], wallets: pl.DataFrame, blank: bool = False) -> Path:
    """The folder as stored: wallets.parquet and index.tsv beside, the parts in parts/; the index lists part 1 first."""
    (folder / "parts").mkdir(parents=True)
    wallets.write_parquet(folder / "wallets.parquet")
    lines = [f"0\twallets.parquet\t{digest(folder / 'wallets.parquet')}"]
    for n, chunk in enumerate(parts):
        path = folder / "parts" / f"histories_{n:02d}.jsonl"
        path.write_text("".join(json.dumps(i) + "\n" + ("\n" if blank else "") for i in chunk))
        lines.insert(0, f"{n}\t{path.name}\t{digest(path)}")
    (folder / "index.tsv").write_text("\n".join(lines) + "\n")
    return folder


def two_parts() -> list[list[dict]]:
    first = item(SAMPLED[0], L1, [row([leg(ZERO, SAMPLED[0], 1, token=TOKEN)], block=100, second=1_000)])
    second = item(SAMPLED[1], L2, [row([leg(ZERO, SAMPLED[1], 2, token=TOKEN), leg(SAMPLED[1], ZERO, 3, token=TOKEN)],
                                       to=ROUTER, block=200, second=2_000)])
    return [[first], [second]]


def test_the_reader_gives_histories_in_part_order_under_the_reading(tmp_path: Path) -> None:
    parts = two_parts()
    folder = store(tmp_path / "h", parts, wallet_rows([*parts[0], *parts[1]]), blank=True)
    held, counts = avaxt08.read_histories(folder)
    assert held.wallets.equals(wallet_rows([*parts[0], *parts[1]]))
    assert held.trades.schema == pl.Schema(historyfetch.TRADES)
    assert held.trades.select("wallet", "launch_id", "index", "side").rows() == [(SAMPLED[0], TOKEN, 1, "buy")]
    assert counts["entries"] == 2 and counts["unmarked_mint"] == 1
    upper, _ = avaxt08.read_histories(folder, "upper")
    assert upper.trades.select("wallet", "index", "side").rows() == [
        (SAMPLED[0], 1, "buy"), (SAMPLED[1], 2, "buy"), (SAMPLED[1], 3, "sell")]
    _, census = avaxt08.read_histories(folder, census=frozenset({(TOKEN, 200, 3)}))
    assert census["census_match:unmarked_burn"] == 1


def test_a_file_off_its_hash_or_missing_is_not_ready(tmp_path: Path) -> None:
    parts = two_parts()
    folder = store(tmp_path / "h", parts, wallet_rows([*parts[0], *parts[1]]))
    with (folder / "parts" / "histories_01.jsonl").open("a") as out:
        out.write("\n")
    with pytest.raises(NotReady, match=r"histories_01\.jsonl is missing or does not match its hash in .*index\.tsv$"):
        avaxt08.read_histories(folder)
    (folder / "parts" / "histories_01.jsonl").unlink()
    with pytest.raises(NotReady, match=r"histories_01\.jsonl is missing"):
        avaxt08.read_histories(folder)
    (folder / "wallets.parquet").write_bytes(b"x")
    with pytest.raises(NotReady, match=r"wallets\.parquet is missing or does not match"):
        avaxt08.read_histories(folder)


@pytest.mark.parametrize("lines", [["0\thistories_00.jsonl\t" + "a" * 64], ["0\twallets.parquet\t" + "a" * 64],
                                   ["0\twallets.parquet\t" + "a" * 64, "1\twallets.parquet\t" + "b" * 64,
                                    "0\thistories_00.jsonl\t" + "a" * 64], []])
def test_an_index_without_one_wallets_file_and_a_part_is_not_ready(tmp_path: Path, lines: list[str]) -> None:
    (tmp_path / "index.tsv").write_text("".join(line + "\n" for line in lines))
    with pytest.raises(NotReady, match=r"index\.tsv: not one wallets\.parquet and at least one part$"):
        avaxt08.checked_files(tmp_path)


def test_lines_and_wallets_rows_must_be_the_same_entries(tmp_path: Path) -> None:
    parts = two_parts()
    folder = store(tmp_path / "h", parts, wallet_rows([*parts[0], item(NOT_SAMPLED, L1, []), item(SAMPLED[0], L2, [])]))
    with pytest.raises(NotReady, match=r"h: the lines' \(wallet, launch\) differ from wallets\.parquet's: 1 lines "
                                       r"without a row, 2 rows without a line$"):
        avaxt08.read_histories(folder)


def swap(launch: str, who: str, time: int, index: int, side: str = "buy") -> tuple:
    return ("avalanche", launch, time, time + 1, index, who, side, 100.0, 1.0, f"{launch}-curve")


def market_swaps() -> pl.DataFrame:
    rows = [swap(L1, SAMPLED[0], 5_000, 7), swap(L1, NOT_SAMPLED, 5_000, 9), swap(L1, SAMPLED[0], 6_000, 1),
            swap(L1, SAMPLED[1], 4_000, 2, "sell"), swap(L1, SAMPLED[1], 5_500, 3)]
    return pl.DataFrame(rows, schema=SWAPS, orient="row")


def test_entries_under_the_rule_all_keep_every_holder_and_count_the_left_out() -> None:
    wallets = wallet_rows([item(SAMPLED[0], L1, []), item(NOT_SAMPLED, L1, []), item(SAMPLED[1], L2, []),
                           item(ROUTER, L1, [])])
    found, left = avaxt08.entries(wallets, market_swaps(), "all", frozenset({ROUTER}))
    assert found.rows() == [("avalanche", L1, SAMPLED[0], False, 10), ("avalanche", L1, NOT_SAMPLED, False, 10)]
    assert found.schema == pl.Schema(t08_real.ENTRY)
    assert left == {"launch_not_in_market": 1, "labelled_address": 1}


def test_entries_under_the_rule_sampled_refuse_a_holder_outside_the_subsample() -> None:
    found, _ = avaxt08.entries(wallet_rows([item(SAMPLED[0], L1, [])]), market_swaps(), "sampled")
    assert found.height == 1
    with pytest.raises(ValueError, match=rf"^T-08: {NOT_SAMPLED} is not in the hashed subsample of holders, and the "
                                         r"rule is sampled$"):
        avaxt08.entries(wallet_rows([item(NOT_SAMPLED, L1, [])]), market_swaps(), "sampled")


def test_entries_refuse_another_rule_and_a_first_buy_off_the_market() -> None:
    with pytest.raises(ValueError, match=r"^T-08: holder rule 'some' is not one of \('all', 'sampled'\)$"):
        avaxt08.entries(wallet_rows([]), market_swaps(), "some")
    late = wallet_rows([item(SAMPLED[1], L1, [])])  # its first buy here is 5,500, the fetch counted from 5,000
    with pytest.raises(ValueError, match=rf"^T-08: {SAMPLED[1]} in {L1}: its first buy in the market is "
                                         r"\(5500, 5501, 3\), the history was fetched before 5000$"):
        avaxt08.entries(late, market_swaps(), "all")
    nobody = wallet_rows([item(TOKEN, L1, [])])
    with pytest.raises(ValueError, match=r"its first buy in the market is None"):
        avaxt08.entries(nobody, market_swaps(), "all")


def test_t08_reads_the_histories_unchanged(tmp_path: Path) -> None:
    parts = two_parts()
    folder = store(tmp_path / "h", parts, wallet_rows([*parts[0], *parts[1]]))
    held, _ = avaxt08.read_histories(folder)
    found, _ = avaxt08.entries(held.wallets.filter(pl.col("launch_id") == L1), market_swaps(), "all")
    got = t08_real.history(held.trades, found, market_swaps())
    assert got.select("chain", "launch_id", "holder_id", "token", "time", "side").rows() == [
        ("avalanche", L1, SAMPLED[0], TOKEN, 1_000, "buy")]


def test_five_entries_after_two_labelled_and_two_outside_the_market() -> None:
    """As many kept entries as ENTRY has columns (polars would guess the orientation), each count past 1, and a
    labelled address first so the rest are still read."""
    whos = [a for a in ADDRESSES if a not in SAMPLED and a != NOT_SAMPLED][:5]
    swaps = pl.DataFrame([swap(L1, who, 5_000, n) for n, who in enumerate(whos)], schema=SWAPS, orient="row")
    wallets = wallet_rows([item(ROUTER, L1, []), item(TOKEN, L1, []), item(whos[0], L2, []), item(whos[1], L2, []),
                           *(item(who, L1, []) for who in whos)])
    found, left = avaxt08.entries(wallets, swaps, "all", frozenset({ROUTER, TOKEN}))
    assert found.rows() == [("avalanche", L1, who, False, 10) for who in whos]
    assert left == {"launch_not_in_market": 2, "labelled_address": 2}
