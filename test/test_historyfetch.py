"""TODO 10.2/10.4: the holders' histories, offline: a fake Helius behind the transport and rows made by hand.

Addresses are made up (the builders of test_chain_pump); a real transaction never enters the repository (CLAUDE.md,
"Market data never enters this repository")."""
import base64
import json
from collections import Counter
from pathlib import Path

import polars as pl
import pytest
from test_chain_pump import (
    ALICE,
    ALICE_ATA,
    BOB,
    BOB_ATA,
    CURVE,
    CURVE_ATA,
    MINT,
    POOL,
    POOL_TOKEN,
    POOL_WSOL,
    addr,
    amm_log,
    bal,
    checked,
    row,
    trade_log,
)

from neonrain.chain import pump, tx
from neonrain.chain.windows import holder_sampled, windows
from scripts.checks import historyfetch as hf
from scripts.checks import launchfetch, quoteusd

ENTRY = 10_000_000
LOOKBACK = 183 * 86400
OTHER_MINT = addr(77)
OTHER_ATA = addr(78)


def put_user(line: str, user: str, at: int) -> str:
    """A `Program data:` line with the 32 bytes at `at` replaced by `user` (the builders write zeros there)."""
    raw = bytearray(base64.b64decode(line[14:]))
    raw[at:at + 32] = tx.b58decode(user)
    return "Program data: " + base64.b64encode(bytes(raw)).decode()


def curve_log(user: str, sol: int, tokens: int, buy: bool, reserve: int, mint: str = MINT) -> str:
    return put_user(trade_log(sol, tokens, buy, reserve, mint), user, hf.CURVE_USER)


def pool_log(user: str, buy: bool, tokens: int, quote: int, reserve: int) -> str:
    return put_user(amm_log(buy, tokens, quote, reserve), user, hf.POOL_USER)


class Clock:
    """A clock that moves a second each time it is read."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1.0
        return self.now


class Helius:
    """A fake `getTransactionsForAddress` for one address's rows: applies the status and blockTime filters and the
    sort order and the limit it is sent, tokens as offsets. `honest` False ignores the blockTime filter."""

    def __init__(self, chain: dict[str, list[dict]], honest: bool = True) -> None:
        self.chain = chain
        self.honest = honest
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        assert body is not None
        address, options = json.loads(body)["params"]
        self.calls.append((address, options))
        assert options["transactionDetails"] == "full" and options["encoding"] == "jsonParsed"
        assert options["maxSupportedTransactionVersion"] == 1 and options["filters"]["status"] == "succeeded"
        assert options["sortOrder"] == "desc" and options["limit"] == 100
        window = options["filters"]["blockTime"]
        rows = [r for r in self.chain.get(address, []) if not self.honest or window["gte"] <= r["blockTime"] < window["lt"]]
        rows.sort(key=lambda r: -r["blockTime"])
        first = int(options.get("paginationToken") or 0)
        result: dict = {"data": rows[first:first + 100]}
        if first + 100 < len(rows):
            result["paginationToken"] = str(first + 100)
        return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}).encode()


def fetcher_for(helius: Helius) -> hf.HistoryFetcher:
    return hf.HistoryFetcher(quoteusd.Client(helius, Clock(), lambda _s: None), lambda _s: None)


def stub(time: int) -> dict:
    """A row `history` reads only the second of."""
    return {"blockTime": time, "slot": time, "transactionIndex": 0, "meta": {"err": None, "logMessages": []}}


# the hash sample and the first buy

def swap(holder: str, launch: str, time: int, height: int, index: int, side: str = "buy") -> dict:
    return {"chain": "solana", "launch_id": launch, "time": time, "height": height, "index": index, "holder_id": holder,
            "side": side, "token_amount": 1.0, "quote_amount": 0.1, "venue_id": CURVE}


def write_universe(folder: Path, swaps: list[dict], labelled: list[str] = ()) -> None:
    folder.mkdir(parents=True)
    pl.DataFrame(swaps, schema={"chain": pl.String, "launch_id": pl.String, "time": pl.Int64, "height": pl.Int64,
                                "index": pl.Int64, "holder_id": pl.String, "side": pl.String,
                                "token_amount": pl.Float64, "quote_amount": pl.Float64,
                                "venue_id": pl.String}).write_parquet(folder / "swaps.parquet")
    pl.DataFrame([{"chain": "solana", "address": a, "class": "pool"} for a in labelled],
                 schema={"chain": pl.String, "address": pl.String, "class": pl.String}
                 ).write_parquet(folder / "labels.parquet")


def pick(n: int, want: bool) -> list[str]:
    """The first n made-up addresses whose hash sample is `want`."""
    return [a for a in (addr(i) for i in range(20, 250)) if holder_sampled(a) == want][:n]


def test_sampled_wallets_keeps_the_hash_sample_buyers_not_labelled(tmp_path: Path) -> None:
    kept, dropped = pick(3, True), pick(3, False)
    swaps = [swap(a, "L1", 1000, 10, i) for i, a in enumerate(kept + dropped)]
    swaps.append(swap(kept[0], "L1", 1001, 11, 0, "sell"))
    write_universe(tmp_path / "w", swaps, labelled=[kept[2]])
    got = hf.sampled_wallets(tmp_path / "w")
    assert [w.wallet for w in got] == kept[:2]
    only_sells = [swap(kept[0], "L1", 1000, 10, 0, "sell")]
    write_universe(tmp_path / "s", only_sells)
    assert hf.sampled_wallets(tmp_path / "s") == []


def test_sampled_wallets_first_buy_by_place_per_launch(tmp_path: Path) -> None:
    who = pick(1, True)[0]
    swaps = [swap(who, "L1", 1003, 13, 5), swap(who, "L1", 1002, 12, 9002), swap(who, "L1", 1002, 12, 9001),
             swap(who, "L2", 1010, 20, 1), swap(who, "L2", 1009, 19, 7000)]
    write_universe(tmp_path / "w", swaps)
    got = hf.sampled_wallets(tmp_path / "w")
    assert got == [hf.Wallet(who, "L1", 1002, 12, 9001), hf.Wallet(who, "L2", 1009, 19, 7000)]


def test_sampled_wallets_unreadable_folder_is_a_history_error(tmp_path: Path) -> None:
    with pytest.raises(hf.HistoryError):
        hf.sampled_wallets(tmp_path / "nope")


# the history call

def test_history_asks_strictly_before_the_entry_and_not_before_the_lookback() -> None:
    helius = Helius({"w": [stub(ENTRY - LOOKBACK - 1), stub(ENTRY - LOOKBACK), stub(ENTRY - 1), stub(ENTRY),
                           stub(ENTRY + 5)]})
    rows, capped = hf.history(fetcher_for(helius), "w", ENTRY)
    assert [r["blockTime"] for r in rows] == [ENTRY - 1, ENTRY - LOOKBACK]  # newest first; t itself is out
    assert not capped
    window = helius.calls[0][1]["filters"]["blockTime"]
    assert window == {"gte": ENTRY - LOOKBACK, "lt": ENTRY}


def test_history_drops_a_row_outside_the_interval_a_server_sends_anyway() -> None:
    helius = Helius({"w": [stub(ENTRY - LOOKBACK - 1), stub(ENTRY - 3), stub(ENTRY), stub(ENTRY + 1)]}, honest=False)
    rows, _ = hf.history(fetcher_for(helius), "w", ENTRY)
    assert [r["blockTime"] for r in rows] == [ENTRY - 3]


@pytest.mark.parametrize(("available", "returned", "capped", "requests"),
                         [(250, 200, True, 2), (200, 200, True, 2), (199, 199, False, 2), (150, 150, False, 2),
                          (100, 100, False, 1), (0, 0, False, 1)])
def test_history_cap_counts_back_from_the_entry(available: int, returned: int, capped: bool, requests: int) -> None:
    helius = Helius({"w": [stub(ENTRY - 1 - i) for i in range(available)]})
    fetcher = fetcher_for(helius)
    rows, got = hf.history(fetcher, "w", ENTRY)
    assert (len(rows), got, fetcher.client.requests) == (returned, capped, requests)
    assert fetcher.transactions == returned
    assert [r["blockTime"] for r in rows] == [ENTRY - 1 - i for i in range(returned)]  # the 200 nearest the entry


def test_history_from_both_ways() -> None:
    rows = [stub(ENTRY - 1), stub(ENTRY - 50), stub(ENTRY - 20)]
    assert hf.history_from(rows, True, ENTRY) == ENTRY - 50
    assert hf.history_from(rows, False, ENTRY) == ENTRY - LOOKBACK
    assert hf.history_from([], False, ENTRY) == ENTRY - LOOKBACK


def test_history_reuses_the_fetchers_retries() -> None:
    class Flaky(Helius):
        def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
            if not self.calls:
                self.calls.append(("x", {}))
                return 429, b"slow"
            return super().__call__(method, url, headers, body)

    fetcher = fetcher_for(Flaky({"w": [stub(ENTRY - 1)]}))
    rows, _ = hf.history(fetcher, "w", ENTRY)
    assert len(rows) == 1 and fetcher.client.requests == 2


# the wallet's own trades

def curve_buy(user: str, ata: str, tokens: int, ti: int = 9, time: int = 1001) -> dict:
    return row(101, ti, time, [checked(CURVE_ATA, ata, tokens)],
               [curve_log(user, 100_000_000, tokens, True, 350_000_000)],
               pre=[bal(CURVE_ATA, CURVE, 1)], post=[bal(CURVE_ATA, CURVE, 1), bal(ata, user, tokens)])


def test_own_trades_takes_a_curve_buy_and_sell_of_the_wallet() -> None:
    buy = curve_buy(ALICE, ALICE_ATA, 1_000_000_000_000)
    sell = row(102, 3, 1002, [checked(ALICE_ATA, CURVE_ATA, 500_000_000_000)],
               [curve_log(ALICE, 40_000_000, 500_000_000_000, False, 310_000_000)],
               pre=[bal(ALICE_ATA, ALICE, 1_000_000_000_000), bal(CURVE_ATA, CURVE, 1)],
               post=[bal(ALICE_ATA, ALICE, 500_000_000_000), bal(CURVE_ATA, CURVE, 1)])
    got = hf.own_trades([sell, buy], ALICE)
    assert got == [
        {"wallet": ALICE, "launch_id": MINT, "time": 1002, "height": 102, "index": 3000, "side": "sell",
         "token_amount": 500_000.0, "quote_amount": 0.04, "venue_kind": "curve"},
        {"wallet": ALICE, "launch_id": MINT, "time": 1001, "height": 101, "index": 9000, "side": "buy",
         "token_amount": 1_000_000.0, "quote_amount": 0.1, "venue_kind": "curve"}]


def test_own_trades_takes_a_pool_buy_and_sell_of_the_wallet_and_finds_its_mint() -> None:
    buy = row(107, 4, 1101, [checked(POOL_TOKEN, ALICE_ATA, 300_000_000_000)],
              [pool_log(ALICE, True, 300_000_000_000, 20_000_000, 1_000_000_000)],
              pre=[bal(POOL_TOKEN, POOL, 1), bal(POOL_WSOL, POOL, 1_000_000_000, pump.WSOL, 9),
                   bal(OTHER_ATA, ALICE, 5, OTHER_MINT)],
              post=[bal(POOL_TOKEN, POOL, 1), bal(ALICE_ATA, ALICE, 1), bal(OTHER_ATA, ALICE, 5, OTHER_MINT),
                    bal(POOL_WSOL, POOL, 1_020_000_000, pump.WSOL, 9)])
    sell = row(108, 6, 1102, [checked(ALICE_ATA, POOL_TOKEN, 100_000_000_000)],
               [pool_log(ALICE, False, 100_000_000_000, 7_000_000, 1_020_000_000)],
               pre=[bal(POOL_TOKEN, POOL, 1), bal(ALICE_ATA, ALICE, 300_000_000_000)],
               post=[bal(POOL_TOKEN, POOL, 1), bal(ALICE_ATA, ALICE, 200_000_000_000)])
    got = hf.own_trades([buy, sell], ALICE)
    assert [(t["launch_id"], t["side"], t["venue_kind"], t["index"], t["token_amount"], t["quote_amount"])
            for t in got] == [(MINT, "buy", "pool", 4000, 300_000.0, 0.02),
                              (MINT, "sell", "pool", 6000, 100_000.0, 0.007)]


def test_own_trades_leaves_another_wallets_trade_in_the_same_transaction() -> None:
    same = 1_000_000_000_000  # the same amount, so only the owner tells the two apart
    both = row(101, 9, 1001, [checked(CURVE_ATA, BOB_ATA, same), checked(CURVE_ATA, ALICE_ATA, same)],
               [curve_log(BOB, 100_000_000, same, True, 350_000_000),
                curve_log(ALICE, 100_000_000, same, True, 450_000_000)],
               pre=[bal(CURVE_ATA, CURVE, 1)],
               post=[bal(CURVE_ATA, CURVE, 1), bal(BOB_ATA, BOB, same), bal(ALICE_ATA, ALICE, same)])
    mine = hf.own_trades([both], ALICE)
    assert [(t["wallet"], t["index"]) for t in mine] == [(ALICE, 9001)]  # her transfer is the second instruction
    assert [(t["wallet"], t["index"]) for t in hf.own_trades([both], BOB)] == [(BOB, 9000)]
    assert hf.own_trades([both], addr(99)) == []


def test_own_trades_counts_what_it_cannot_place_and_ignores_failed_rows() -> None:
    nothing = row(101, 9, 1001, [], [curve_log(ALICE, 100_000_000, 7, True, 350_000_000)])  # no transfer
    failed = {**curve_buy(ALICE, ALICE_ATA, 5), "meta": {**curve_buy(ALICE, ALICE_ATA, 5)["meta"], "err": {"x": 1}}}
    skipped: Counter = Counter()
    assert hf.own_trades([nothing, failed], ALICE, skipped) == []
    assert skipped == {"trade_without_transfer": 1}


def test_user_is_read_from_where_the_event_keeps_it() -> None:
    event = curve_buy(ALICE, ALICE_ATA, 5)
    assert [u for _, u in hf.user_events(event)] == [ALICE]
    short = row(1, 1, 1, [], [trade_log(1, 1, True, 1)[:-60]])
    assert hf.user_events(short) == []


# the window

def test_fetch_wallets_and_run_write_the_frames_resume_and_limit(tmp_path: Path) -> None:
    first, second = pick(2, True)
    swaps = [swap(first, "L1", ENTRY, 10, 1), swap(second, "L2", ENTRY + 5, 11, 1), swap(pick(1, False)[0], "L1", 1, 1, 1)]
    write_universe(tmp_path / "uni" / "day_000", swaps)
    table = windows().head(21)
    chain = {first: [curve_buy(first, ALICE_ATA, 1_000_000_000_000, time=ENTRY - 100)],
             second: [stub(ENTRY - i) for i in range(1, 300)]}
    helius = Helius(chain)
    out = tmp_path / "out"
    done = hf.run(fetcher_for(helius), table.filter(pl.col("day_index") == 0), tmp_path / "uni", out, Clock(), None, 1)
    assert done == [(0, "fetched")]
    counts = json.loads((out / "day_000" / "counts.json").read_text())
    assert (counts["wallets_in_window"], counts["wallets"], counts["limit_wallets"]) == (2, 1, 1)
    assert not hf.is_done(out / "day_000")  # a cut run is not whole: a rerun fetches again
    whole = hf.run(fetcher_for(helius), table.filter(pl.col("day_index") == 0), tmp_path / "uni", out, Clock())
    assert whole == [(0, "fetched")]
    wallets = pl.read_parquet(out / "day_000" / "wallets.parquet")
    trades = pl.read_parquet(out / "day_000" / "wallet_trades.parquet")
    assert wallets.schema == pl.Schema(hf.WALLETS) and trades.schema == pl.Schema(hf.TRADES)
    by = {r["wallet"]: r for r in wallets.iter_rows(named=True)}
    assert by[first]["capped"] is False and by[first]["rows"] == 1 and by[first]["history_from"] == ENTRY - LOOKBACK
    assert by[second]["capped"] is True and by[second]["rows"] == 200 and by[second]["history_from"] == ENTRY - 200
    assert trades["wallet"].to_list() == [first]  # its one curve buy, on the stored row of its own history
    again = hf.run(fetcher_for(helius), table.filter(pl.col("day_index") == 0), tmp_path / "uni", out, Clock())
    assert again == [(0, "skipped")]


def test_run_extracts_the_sampled_wallets_own_trade(tmp_path: Path) -> None:
    who = pick(1, True)[0]
    write_universe(tmp_path / "uni" / "day_000", [swap(who, "L1", ENTRY, 10, 1)])
    buy = curve_buy(who, ALICE_ATA, 1_000_000_000_000, time=ENTRY - 100)
    out = tmp_path / "out"
    hf.run(fetcher_for(Helius({who: [buy]})), windows().head(1), tmp_path / "uni", out, Clock())
    trades = pl.read_parquet(out / "day_000" / "wallet_trades.parquet")
    assert trades.to_dicts() == [{"wallet": who, "entry_launch_id": "L1", "launch_id": MINT, "time": ENTRY - 100, "height": 101, "index": 9000,
                                  "side": "buy", "token_amount": 1_000_000.0, "quote_amount": 0.1,
                                  "venue_kind": "curve"}]


def test_run_takes_every_window_since_r045_was_amended_2026_11_18(tmp_path: Path) -> None:
    # R-045 (b) as amended 2026-11-18: every window is a holder window; day 1 (once outside, % 4) is fetched now,
    # and a window already whole is skipped, so the 46 fetched before resume and the 137 are added
    who = pick(1, True)[0]
    for day in (0, 1):
        write_universe(tmp_path / "uni" / f"day_{day:03d}", [swap(who, "L1", ENTRY, 10, 1)])
    buy = curve_buy(who, ALICE_ATA, 1_000_000_000_000, time=ENTRY - 100)
    out = tmp_path / "out"
    assert hf.run(fetcher_for(Helius({who: [buy]})), windows().head(1), tmp_path / "uni", out, Clock()) == [
        (0, "fetched")]
    done = hf.run(fetcher_for(Helius({who: [buy]})), windows().head(2), tmp_path / "uni", out, Clock())
    assert done == [(0, "skipped"), (1, "fetched")]
    assert pl.read_parquet(out / "day_001" / "wallets.parquet")["wallet"].to_list() == [who]


def test_run_stores_the_three_files_and_skips_a_stored_window(tmp_path: Path) -> None:
    from test_launchfetch import Bucket

    who = pick(1, True)[0]
    write_universe(tmp_path / "uni" / "day_000", [swap(who, "L1", ENTRY, 10, 1)])
    bucket = Bucket()
    out = tmp_path / "out"
    args = (windows().head(1), tmp_path / "uni", out, Clock(), (bucket, "acct123"))
    assert hf.run(fetcher_for(Helius({})), *args) == [(0, "fetched")]
    lines = (out / "index.tsv").read_text().splitlines()
    assert sorted(line.split("\t")[1] for line in lines) == sorted(hf.FILES)
    assert hf.run(fetcher_for(Helius({})), *args) == [(0, "skipped")]
    assert bucket.puts == 3


def test_run_without_the_windows_universe_fails(tmp_path: Path) -> None:
    with pytest.raises(hf.HistoryError):
        hf.run(fetcher_for(Helius({})), windows().head(1), tmp_path / "uni", tmp_path / "out", Clock())


def test_a_failing_page_fails_the_window_whole(tmp_path: Path) -> None:
    who = pick(1, True)[0]
    write_universe(tmp_path / "uni" / "day_000", [swap(who, "L1", ENTRY, 10, 1)])

    def broken(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        return 500, b"boom"

    fetcher = hf.HistoryFetcher(quoteusd.Client(broken, Clock(), lambda _s: None), lambda _s: None)
    with pytest.raises(launchfetch.FetchError):
        hf.run(fetcher, windows().head(1), tmp_path / "uni", tmp_path / "out", Clock())
    assert not (tmp_path / "out" / "day_000").exists()


class Budget(Helius):
    """Helius answering 429 "max usage reached" once `allowed` calls are spent (J-168: the free plan's budget)."""

    def __init__(self, chain: dict[str, list[dict]], allowed: int) -> None:
        super().__init__(chain)
        self.allowed = allowed

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        if len(self.calls) >= self.allowed:
            self.calls.append(("refused", {}))
            return 429, b"max usage reached"
        return super().__call__(method, url, headers, body)


def test_a_window_cut_by_the_budget_resumes_wallet_by_wallet(tmp_path: Path) -> None:
    first, second = pick(2, True)
    write_universe(tmp_path / "uni" / "day_000", [swap(first, "L1", ENTRY, 10, 1), swap(second, "L2", ENTRY + 5, 11, 1)])
    table = windows().head(21).filter(pl.col("day_index") == 0)
    chain = {first: [curve_buy(first, ALICE_ATA, 1_000_000_000_000, time=ENTRY - 100)],
             second: [stub(ENTRY - i) for i in range(1, 300)]}
    out = tmp_path / "out"
    whole = hf.run(fetcher_for(Helius(chain)), table, tmp_path / "uni", tmp_path / "whole", Clock())
    assert whole == [(0, "fetched")]
    cut = Budget(chain, 1)  # the first wallet's one page, then the budget is spent
    with pytest.raises(launchfetch.FetchError):
        hf.run(fetcher_for(cut), table, tmp_path / "uni", out, Clock())
    cache = out / "day_000" / hf.WALLET_CACHE
    assert len(list(cache.glob("*.json"))) == 1 and not (out / "day_000" / "counts.json").exists()
    resumed = Helius(chain)
    assert hf.run(fetcher_for(resumed), table, tmp_path / "uni", out, Clock()) == [(0, "fetched")]
    assert {address for address, _ in resumed.calls} == {second}  # the kept wallet costs no request
    for name in ("wallets.parquet", "wallet_trades.parquet"):
        assert pl.read_parquet(out / "day_000" / name).equals(pl.read_parquet(tmp_path / "whole" / "day_000" / name))
    assert json.loads((out / "day_000" / "counts.json").read_text())["transactions"] == \
        json.loads((tmp_path / "whole" / "day_000" / "counts.json").read_text())["transactions"]
    assert not cache.exists()  # a whole window keeps no wallet files
