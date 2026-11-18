"""Slice (x), the past exits of a launch's holders (R-059's sixth amendment), offline: hand-built history rows and frames
in a temporary folder (made-up addresses, never a real row), each AVAX side and standing worked by hand."""
import json
from pathlib import Path

import polars as pl
import pytest

from neonrain.chain.arena import LAUNCHPAD, POOL_MANAGER
from scripts import exits_index
from scripts.checks import exitsindex, frontcolumn, frontheat, portable
from scripts.checks import frontexits as fx

ZERO = "0x" + "0" * 40
W1, W2, W3, OTHER = ("0x" + c * 40 for c in "abcd")
X = "0x" + "1" * 40  # the launch on the page
T, U = "0x" + "2" * 40, "0x" + "3" * 40  # two other tokens of the launchpad
FOREIGN = "0x" + "4" * 40  # a token the launchpad never traded
E18 = 10 ** 18
ROOT = Path(__file__).resolve().parents[1]


def leg(token: str, src: str, dst: str, tokens: float, index: int) -> dict:
    return {"from": {"address": src}, "to": {"address": dst}, "logIndex": index, "value": str(int(tokens * E18)),
            "erc20Token": {"address": token, "decimals": 18}}


def move(src: str, dst: str, avax: float, reverted: bool = False) -> dict:
    return {"from": {"address": src}, "to": {"address": dst}, "value": str(int(avax * E18)), "isReverted": reverted}


def row(place: tuple[int, int], sender: str, to: str, value: float, legs: list[dict], moves: list[dict],
        method: str = "0x12345678", ok: str = "1") -> dict:
    return {"nativeTransaction": {"blockNumber": str(place[1]), "blockTimestamp": place[0], "txStatus": ok,
                                  "from": {"address": sender}, "to": {"address": to}, "value": str(int(value * E18)),
                                  "method": {"methodHash": method}},
            "erc20Transfers": legs, "internalTransactions": moves}


def buy(place: tuple[int, int], wallet: str, token: str, tokens: float, avax: float, refund: float = 0.0) -> dict:
    return row(place, wallet, LAUNCHPAD, avax, [leg(token, ZERO, wallet, tokens, 1)],
               [move(LAUNCHPAD, wallet, refund)] if refund else [])


def sell(place: tuple[int, int], wallet: str, token: str, tokens: float, avax: float) -> dict:
    return row(place, wallet, LAUNCHPAD, 0.0, [leg(token, wallet, ZERO, tokens, 2)], [move(LAUNCHPAD, wallet, avax)])


def line(wallet: str, rows: list[dict], capped: bool = False) -> dict:
    return {"wallet": wallet, "launch_id": X, "first_buy_time": 500, "history_from": 1, "capped": capped,
            "rows": rows, "height": 50, "index": 0, "holder_sampled": False}


def frame(rows: list[dict], wallet: str = W1) -> pl.DataFrame:
    return pl.DataFrame(fx.entry_legs(line(wallet, rows))[1], schema=fx.LEG_SCHEMA)


def test_a_buy_is_its_value_less_the_refund_and_a_sell_the_launchpad_paying() -> None:
    _, legs = fx.entry_legs(line(W1, [buy((10, 1), W1, T, 100.0, 1.0, refund=0.25), sell((20, 2), W1, T, 100.0, 0.5)]))
    assert [(x["kind"], x["avax"], x["token_amount"]) for x in legs] == [("buy", 0.75, 100.0), ("sell", 0.5, 100.0)]
    assert legs[0] | {"avax": 0} == {"wallet": W1, "entry": X, "token": T, "time": 10, "height": 1, "index": 1,
                                     "kind": "buy", "token_amount": 100.0, "avax": 0}


def test_a_smart_account_pays_by_internal_transaction_and_a_create_pays_its_fee() -> None:
    inner = row((10, 1), OTHER, OTHER, 0.0, [leg(T, ZERO, W1, 5.0, 1)], [move(W1, LAUNCHPAD, 2.0),
                                                                          move(W1, LAUNCHPAD, 9.0, reverted=True)])
    create = row((11, 2), W1, LAUNCHPAD, 1.25, [leg(U, ZERO, W1, 5.0, 1)], [], method=fx.CREATE_METHODS[1])
    assert frame([inner, create])["avax"].to_list() == [2.0, 1.0]
    fee_only = row((12, 3), W1, LAUNCHPAD, 0.25, [leg(U, ZERO, W1, 5.0, 3)], [], method=fx.CREATE_METHODS[0])
    assert frame([fee_only])["avax"].to_list() == [None]


def test_unpriced_legs_keep_their_group_and_direction() -> None:
    both = row((10, 1), W1, LAUNCHPAD, 1.0, [leg(T, ZERO, W1, 5.0, 1), leg(U, W1, ZERO, 5.0, 2)], [move(LAUNCHPAD, W1, 1)])
    routed = row((11, 2), W1, OTHER, 1.0, [leg(T, OTHER, W1, 5.0, 1)], [])
    sold = row((12, 3), W1, OTHER, 0.0, [leg(T, W1, OTHER, 5.0, 1)], [move(OTHER, W1, 2.0)])
    given = row((13, 4), OTHER, OTHER, 0.0, [leg(T, OTHER, W1, 5.0, 1), leg(T, W1, POOL_MANAGER, 1.0, 2)], [])
    failed = row((14, 5), W1, LAUNCHPAD, 1.0, [leg(T, ZERO, W1, 5.0, 1)], [], ok="0")
    repeat = row((10, 1), W1, LAUNCHPAD, 1.0, [leg(T, ZERO, W1, 5.0, 1)], [])
    stray = row((15, 6), W1, OTHER, 0.0, [leg(T, OTHER, W2, 5.0, 1), leg(T, OTHER, W1, 0.0, 2)], [])
    found = frame([both, routed, sold, given, failed, repeat, stray])
    assert found.select("kind", "avax").rows() == [("buy", None), ("sell", None), ("router_in", None),
                                                   ("router_out", None), ("transfer_in", None), ("pool_out", None)]


def standing(rows: list[dict]) -> dict:
    return fx.positions(frame(rows)).row(0, named=True)


@pytest.mark.parametrize(("sold", "want"), [(100.0, "closed"), (90.0, "closed"), (89.0, "open"), (101.0, "oversold")])
def test_closed_is_ninety_to_one_hundred_percent_sold(sold: float, want: str) -> None:
    found = standing([buy((10, 1), W1, T, 100.0, 1.0), sell((20, 2), W1, T, sold, 2.0 * sold / 100)])
    assert found["status"] == want
    assert found["multiple"] == (pytest.approx(2.0) if want == "closed" else None)


def test_an_unpriced_inflow_or_exit_is_counted_never_read() -> None:
    gift = row((15, 3), OTHER, OTHER, 0.0, [leg(T, OTHER, W1, 1.0, 5)], [])
    assert standing([buy((10, 1), W1, T, 100.0, 1.0), gift, sell((20, 2), W1, T, 100.0, 2.0)])["status"] \
        == "unpriced_entry"
    assert standing([sell((20, 2), W1, T, 100.0, 2.0)])["status"] == "no_buy"
    pooled = row((20, 2), OTHER, OTHER, 0.0, [leg(T, W1, POOL_MANAGER, 100.0, 5)], [])
    given = row((20, 2), OTHER, OTHER, 0.0, [leg(T, W1, OTHER, 100.0, 5)], [])
    routed = row((20, 2), W1, OTHER, 0.0, [leg(T, W1, OTHER, 100.0, 5)], [move(OTHER, W1, 1.0)])
    assert [standing([buy((10, 1), W1, T, 100.0, 1.0), r])["status"] for r in (pooled, routed, given)] == \
        ["pool", "router", "transfer"]


def test_a_round_trip_is_an_unmoved_price_and_reads_the_fees() -> None:
    trip = standing([buy((10, 1), W1, T, 100.0, 1.0), sell((20, 2), W1, T, 95.0, 0.95 * 79 / 81)])
    assert trip["multiple"] == pytest.approx(0.97531, abs=1e-5) and trip["round_trip"]
    assert not standing([buy((10, 1), W1, T, 100.0, 1.0), sell((20, 2), W1, T, 100.0, 1.0)])["round_trip"]


def known(count: int) -> pl.DataFrame:
    return pl.DataFrame({"wallet": [f"w{i}" for i in range(count)], "known_qty": [1.0] * count})


def closed_legs(count: int) -> pl.DataFrame:
    rows = []
    for i in range(count):
        for kind, avax in (("buy", 1.0), ("sell", 1.0 + i)):
            rows.append({"wallet": f"w{i}", "entry": X, "token": T, "time": 1, "height": 1, "index": 0, "kind": kind,
                         "token_amount": 10.0, "avax": avax})
    return pl.DataFrame(rows, schema=fx.LEG_SCHEMA)


def entries(count: int) -> pl.DataFrame:
    return pl.DataFrame([{"wallet": f"w{i}", "entry": X, "first_buy_time": 9, "history_from": 1, "capped": i == 0,
                          "rows": 2} for i in range(count)], schema=fx.ENTRY_SCHEMA)


def test_twenty_holders_before_a_distribution() -> None:
    few = fx.summary(known(20), entries(19), closed_legs(19), {})
    assert few["with_exit"] == 19 and few["no_history"] == 1 and not few["enough"]
    assert few["medians"] is None and few["exits_per_holder"] is None and few["too_few"] == fx.TOO_FEW
    enough = fx.summary(known(21), entries(20), closed_legs(20), {"histories": {"sha256": "h"}})
    assert enough["enough"] and enough["coverage"] == pytest.approx(20 / 21) and enough["capped"] == 1
    assert enough["medians"] == {"q10": 3.0, "q25": 6.0, "q50": 11.0, "q75": 15.0, "q90": 18.0}
    assert enough["exits_per_holder"]["q50"] == 1.0 and enough["largest_share"] == pytest.approx(1 / 20)
    assert enough["built_from"] == {"sha256": "h"} and enough["positions"]["closed"] == 20


def census(data: Path) -> None:
    """X: W1 buys at 0.01, W2 at 0.02 later, OTHER sells nothing; each swap's token leg a transfer from the pool."""
    folder = data / "avax/census/batch_1"
    folder.mkdir(parents=True)
    pl.DataFrame([{"chain": "avalanche", "launch_id": X, "created": 100, "observed_until": 900}]).write_parquet(
        folder / "launches.parquet")
    swaps = [(500, 50, W1, 100.0, 1.0), (700, 70, W2, 100.0, 2.0), (12, 2, W3, 5.0, 0.0)]
    pl.DataFrame([{"chain": "avalanche", "launch_id": X if t > 100 else T, "time": t, "height": h, "index": 1,
                   "holder_id": w, "side": "buy", "token_amount": k, "quote_amount": q, "venue_id": "v"}
                  for t, h, w, k, q in swaps]).write_parquet(folder / "swaps.parquet")
    pl.DataFrame([{"chain": "avalanche", "launch_id": X, "time": t, "height": h, "index": 1, "from_id": "pool",
                   "to_id": w, "amount": k} for t, h, w, k, _ in swaps[:2]]).write_parquet(folder / "transfers.parquet")
    pl.DataFrame([{"chain": "avalanche", "address": "pool", "class": "pool"}]).write_parquet(folder / "labels.parquet")


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """A census of X and the histories of its two buyers: W1 closed one exit on T (bought 1.0, sold 2.0), W2 one on U
    (a round trip), and legs on X itself and on a foreign token, which the index leaves out."""
    census(tmp_path)
    folder = tmp_path / "avax/histories"
    folder.mkdir(parents=True)
    w1 = [buy((10, 1), W1, T, 100.0, 1.0), sell((20, 2), W1, T, 100.0, 2.0), buy((30, 3), W1, X, 1.0, 1.0),
          row((40, 4), OTHER, OTHER, 0.0, [leg(FOREIGN, OTHER, W1, 1.0, 1)], [])]
    w2 = [buy((10, 5), W2, U, 81.0, 1.0), sell((600, 6), W2, U, 81.0, 79 / 81)]
    lines = [line(W1, w1, capped=True), {**line(W2, w2), "first_buy_time": 700}]
    (folder / "histories.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    return tmp_path


def test_the_index_is_built_with_its_sources_hash(data: Path) -> None:
    record = exitsindex.build(data / "avax/histories/histories.jsonl", data / "avax/census", data / "avax/exits")
    text = (data / "avax/histories/histories.jsonl").read_bytes()
    assert record["histories"]["bytes"] == len(text) and len(record["histories"]["sha256"]) == 64
    assert json.loads((data / "avax/exits/index.json").read_text()) == record
    legs = pl.read_parquet(data / "avax/exits/legs.parquet")
    assert sorted(set(legs["token"])) == [T, U] and record["launchpad_tokens"] == 3  # T, U and X: not FOREIGN
    assert pl.read_parquet(data / "avax/exits/entries.parquet")["rows"].to_list() == [4, 2]
    assert record["census_check"] == {"overlap": 0, "matching": 0, "buys": 0, "sells": 0}
    assert not list((data / "avax/exits").glob("*.part"))


def test_the_cli_builds_the_index_and_refuses_the_repository(data: Path, root: Path) -> None:
    assert exits_index.main(["--data", str(data)]) == 0 and (data / "avax/exits/index.json").is_file()
    assert exits_index.main(["--data", str(root)]) == 1


def test_the_census_check_reads_the_overlap_with_the_fee_taken_out() -> None:
    legs = frame([buy((10, 1), W1, T, 100.0, 0.81), sell((20, 2), W1, T, 100.0, 0.79), buy((30, 3), W1, U, 1.0, 1.0)])
    swaps = pl.DataFrame([{"launch_id": T, "height": 1, "index": 1, "side": "buy", "holder_id": W1, "quote_amount": 0.8},
                          {"launch_id": T, "height": 2, "index": 2, "side": "sell", "holder_id": W1, "quote_amount": 0.8},
                          {"launch_id": U, "height": 3, "index": 1, "side": "buy", "holder_id": W1, "quote_amount": 0.9},
                          {"launch_id": U, "height": 9, "index": 1, "side": "buy", "holder_id": W1, "quote_amount": 1.0}])
    assert fx.census_check(legs, swaps) == {"overlap": 3, "matching": 2, "buys": 2, "sells": 1}


def page(data: Path, as_of: int | None = None) -> dict:
    return frontheat.heatmap(data, "avalanche", X, as_of)["exits"]


def test_the_panel_reads_the_holders_at_the_moment(data: Path) -> None:
    assert page(data) == fx.blank(fx.NO_INDEX)
    exits_index.main(["--data", str(data)])
    found = page(data)
    assert found["empty"] is None and found["moment"] == 700 and found["holders"] == 2 and found["with_exit"] == 2
    assert found["exits"] == 2 and found["round_trips"] == 1 and found["coverage"] == 1.0 and not found["enough"]
    assert found["capped"] == 1 and found["entries"] == 2 and found["largest_share"] == 0.5
    cut = page(data, 650)  # the as-of cut: W2 buys X at 700, so it is no holder yet
    assert cut["moment"] == 500 and cut["holders"] == 1 and cut["with_exit"] == 1 and cut["round_trips"] == 0


def test_the_cut_drops_legs_after_the_moment(data: Path) -> None:
    exits_index.main(["--data", str(data)])
    legs = fx.read_index(data, X, [W2], 599)[2]
    assert legs["kind"].to_list() == ["buy"]


def test_a_live_launch_reads_no_index(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    exits_index.main(["--data", str(data)])
    def refuse(data: Path, launch_id: str, wallets: list[str], t: int) -> None:
        pytest.fail(f"the index was read for {launch_id}")

    monkeypatch.setattr(fx, "read_index", refuse)
    assert fx.panel(data, "avalanche", X, True, pl.DataFrame(), [[1, 1.0]], 9) == fx.blank(fx.LIVE)
    assert fx.panel(data, "solana", X, False, pl.DataFrame(), [], 9)["empty"] == fx.AVALANCHE_ONLY


def test_the_answer_holds_no_wallet_and_no_supply_split(data: Path) -> None:
    exits_index.main(["--data", str(data)])
    text = json.dumps(page(data)).lower()
    assert W1 not in text and W2 not in text and "\"wallet\"" not in text
    assert set(page(data)) == {*fx.blank(None), "holders", "with_exit", "no_exit", "no_history", "coverage", "entries",
                               "capped", "row_cap", "positions", "exits", "round_trips", "largest_share", "enough",
                               "medians", "exits_per_holder", "built_from", "moment"}


def test_the_page_says_what_it_is_and_draws_nothing_on_the_axis(root: Path) -> None:
    html = (root / "scripts/frontend/index.html").read_text(encoding="utf-8")
    body = html[html.index("function drawExits"):html.index("function mix(")]
    assert "svg" not in body and "heat" not in body.replace("heat.exits", "") and "rect(" not in body
    assert 'id="exits-panel"' in html and html.index('id="exits-panel"') > html.index('id="heat-tip"')
    for words in ("closed at the fees, price unmoved", "too_few", "-row cap", "largest holder", "coverage"):
        assert words in body
    assert "history, not a forecast" in fx.NOTE and "history, not a forecast" in fx.TITLE
    assert "0.975" in fx.STATED[0] and "near 1" in fx.STATED[1] and "first buy here" in fx.STATED[2]
    assert "not today's" in fx.STATED[3]
    assert frontcolumn.FORECAST.startswith("Take-profit and stop-loss levels from each holder's past exits")


RESEARCH = ["scripts/t08.py", "scripts/t07.py", *sorted(
    p.relative_to(ROOT).as_posix() for p in (ROOT / "neonrain/tokenharness").glob("*.py"))]


@pytest.mark.parametrize("entry", RESEARCH)
def test_nothing_on_the_research_path_imports_the_reader(entry: str) -> None:
    files = {p.as_posix() for p in portable.closure(ROOT, entry)}
    assert files and not files & {"scripts/checks/frontexits.py", "scripts/checks/exitsindex.py"}
    assert len(RESEARCH) > 10
