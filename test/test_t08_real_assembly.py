"""T-08's real-data assembler on stored windows (scripts/checks/t08_real.py; R-057 (5), J-125): the holder windows
read back, the dry assembly's report with and without the labels, the index checks before reading, and the history's
order. Hand-built fixtures written as the fetchers write them; no real data."""
from pathlib import Path

import polars as pl
import pytest

from neonrain.tokenharness.market import LABELS, SWAPS
from scripts.checks import historyfetch, launchfetch, t08_real
from test_t08_real import CREATED, SAMPLED, UNTIL, frames, index_of, labelled, quote, trades, wallet, wallets


def stored(tmp_path: Path, limited: bool = False) -> tuple[Path, Path, Path, Path]:
    """The universe's window 0, two holder windows (0: one wallet with three past tokens; 4: another), the quote and
    the labelling pass's file, written as the fetchers write them."""
    windows, held = tmp_path / "windows", tmp_path / "histories"
    plain = {name: getattr(frames(), name) for name in launchfetch.SCHEMAS}
    launchfetch.write_window(launchfetch.window_folder(windows, 0), launchfetch.Window(plain, {"n": 0}))
    rows = [(SAMPLED[0], "L1", tok, CREATED + k, 40 + k, 0, "buy") for k, tok in enumerate("ABC")]
    for day, who, launch, first, mine in ((0, SAMPLED[0], "L1", CREATED + 10, rows), (4, SAMPLED[2], "L2", CREATED + 40, [])):
        one = wallets([wallet(day, who, launch, first)]).drop("day_index")
        counts = {"limit_wallets": 1} if limited and day == 4 else {"n": day}
        historyfetch.write_window(launchfetch.window_folder(held, day),
                                  historyfetch.Fetched({"wallets": one, "wallet_trades": trades(mine)}, counts))
    quote_path, labels_path = tmp_path / "quote.parquet", tmp_path / "labels.parquet"
    quote(last=UNTIL + 86_400).write_parquet(quote_path)
    labelled().write_parquet(labels_path)
    return windows, held, quote_path, labels_path


def test_the_histories_are_every_finished_holder_window_with_its_day(tmp_path: Path) -> None:
    _, held, _, _ = stored(tmp_path)
    found = t08_real.read_histories(held)
    assert found.wallets.select("day_index", "wallet").rows() == [(0, SAMPLED[0]), (4, SAMPLED[2])]
    assert found.trades.columns == list(historyfetch.TRADES) and found.trades.height == 3


def test_a_cut_holder_window_or_none_is_not_ready(tmp_path: Path) -> None:
    _, held, _, _ = stored(tmp_path, limited=True)
    with pytest.raises(t08_real.NotReady, match="day_004.*--limit-wallets"):
        t08_real.read_histories(held)
    with pytest.raises(t08_real.NotReady, match="no holders' history window"):
        t08_real.read_histories(tmp_path / "empty")


NONE_CAPPED = {"entries": 0, "scored": 0, "launches": 0, "wallets": 0, "median_past": None}


# Worked by hand: one universe window (L1 priced, L2 not), two holder windows; the wallet of L1 has three past tokens
def test_the_dry_assembly_reports_the_counts_and_refuses_without_the_labels(tmp_path: Path) -> None:
    windows, held, quote_path, _ = stored(tmp_path)
    report, inputs = t08_real.assemble(windows, held, quote_path, None, {"a": "1"})
    assert inputs is None
    assert report == {
        "windows": 1, "history_windows": 2, "all_launches": 2,
        "left_out": {"launch_not_in_market": 0, "labelled_address": 0},
        "contract_swaps": {"swaps": 0, "of": 4, "share": 0.0, "latest_age": None},
        "before_labels": {"launches": 2, "entries": 2, "history_rows": 3, "capped": NONE_CAPPED,
                          "uncapped": {"entries": 2, "scored": 1, "launches": 1, "wallets": 1, "median_past": 3.0}},
        "refused": [t08_real.NO_LABELS]}
    report, _ = t08_real.assemble(windows, held, tmp_path / "no-quote.parquet", None, {})
    assert report["refused"][1].startswith("the SOL/USD series spans empty")


def test_with_the_labels_the_assembly_gives_the_inputs_and_the_markets_counts(tmp_path: Path) -> None:
    windows, held, quote_path, labels_path = stored(tmp_path)
    report, inputs = t08_real.assemble(windows, held, quote_path, labels_path, {"a": "1"})
    assert report["refused"] == [] and inputs is not None
    assert report["market"] == {"launches": 1, "entries": 1, "history_rows": 3, "capped": NONE_CAPPED,
                                "uncapped": {"entries": 1, "scored": 1, "launches": 1, "wallets": 1, "median_past": 3.0}}
    assert report["market_contract_swaps"] == {"swaps": 0, "of": 3, "share": 0.0, "latest_age": None}
    assert inputs.manifest == {"a": "1", "address_labels": t08_real.labels_hash(inputs.market.labels)}
    assert inputs.entries.rows() == [("sol", "L1", SAMPLED[0], False, CREATED - 990)]
    assert inputs.history.height == 3 and inputs.market.launches["launch_id"].to_list() == ["L1"]


def test_the_assembly_checks_both_indexes_before_reading(tmp_path: Path) -> None:
    windows, held, quote_path, labels_path = stored(tmp_path)
    universe = index_of(windows, [0], launchfetch.FILES)
    histories = index_of(held, [0, 4], historyfetch.FILES)
    assert t08_real.assemble(windows, held, quote_path, labels_path, {}, (universe, histories))[1] is not None
    (launchfetch.window_folder(held, 4) / "wallets.parquet").write_bytes(b"changed")
    with pytest.raises(t08_real.NotReady, match="day_004/wallets.parquet.*index"):
        t08_real.assemble(windows, held, quote_path, labels_path, {}, (universe, histories))
    (launchfetch.window_folder(windows, 0) / "swaps.parquet").write_bytes(b"changed")
    with pytest.raises(t08_real.NotReady, match="day_000/swaps.parquet.*index"):
        t08_real.assemble(windows, held, quote_path, labels_path, {}, (universe, None))


def test_the_histories_day_is_an_int64_column(tmp_path: Path) -> None:
    _, held, _, _ = stored(tmp_path)
    assert t08_real.read_histories(held).wallets.schema["day_index"] == pl.Int64


def test_the_dry_assembly_leaves_out_a_labelled_wallet(tmp_path: Path) -> None:
    windows, held, quote_path, _ = stored(tmp_path)
    plain = {name: getattr(frames(), name) for name in launchfetch.SCHEMAS}
    plain["labels"] = pl.DataFrame([("sol", SAMPLED[2], "contract")], schema=LABELS, orient="row")
    launchfetch.write_window(launchfetch.window_folder(windows, 0), launchfetch.Window(plain, {"n": 0}))
    report, _ = t08_real.assemble(windows, held, quote_path, None, {})
    assert report["left_out"] == {"launch_not_in_market": 0, "labelled_address": 1}


def test_the_history_is_ordered_by_entry_then_place(tmp_path: Path) -> None:
    a, b = sorted(SAMPLED[:2])
    rows = [("eth", "L9", 5, 1, 0, b), ("sol", "L1", 5, 1, 0, a), ("sol", "L1", 6, 1, 0, b), ("sol", "L2", 7, 1, 0, a)]
    swapped = pl.DataFrame([(c, ln, t, h, i, who, "buy", 100.0, 1.0, f"{ln}-curve") for c, ln, t, h, i, who in rows],
                           schema=SWAPS, orient="row")
    entry, _ = t08_real.entries(wallets([wallet(0, who, ln, t) for _, ln, t, _, _, who in rows]), swapped)
    trade_rows = [(a, "L1", "X", 4, 1, 0, "buy"), (a, "L1", "X", 3, 9, 0, "buy"), (a, "L1", "Y", 3, 2, 5, "buy"),
                  (a, "L1", "Z", 3, 2, 1, "buy"), (a, "L2", "X", 1, 1, 0, "buy"), (b, "L1", "X", 2, 1, 0, "buy"),
                  (b, "L9", "X", 3, 1, 0, "buy")]
    for order in (trade_rows, trade_rows[::-1]):
        found = t08_real.history(trades(order).with_columns(pl.col("time") - 1000), entry.with_columns(
            history_from=pl.lit(-10_000, pl.Int64)), swapped)
        assert found.select("chain", "launch_id", "holder_id", "token", "time", "height", "index").rows() == [
            ("eth", "L9", b, "X", -997, 1, 0),
            ("sol", "L1", a, "Z", -997, 2, 1), ("sol", "L1", a, "Y", -997, 2, 5), ("sol", "L1", a, "X", -997, 9, 0),
            ("sol", "L1", a, "X", -996, 1, 0), ("sol", "L1", b, "X", -998, 1, 0), ("sol", "L2", a, "X", -999, 1, 0)]
