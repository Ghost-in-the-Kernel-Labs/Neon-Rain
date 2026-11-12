"""Hand-computed cases for the blind token mirror (TKH-27): the mirror against numbers worked out here."""

import math
from typing import Any

import mirror_tkh as m
import pytest

Row = dict[str, Any]

SOL = [{"quote_asset": "SOL", "time": 0, "usd": 100.0}]
CFG = {"H": 500, "grid_early": (60,), "grid_step": 100000, "min_launches": 1}


def launch(lid: str, end: int | None = None, kind: str = "alive") -> Row:
    return {"chain": "c", "launch_id": lid, "created": 1000, "end": end, "end_kind": kind}


def venue(lid: str) -> Row:
    return {"chain": "c", "launch_id": lid, "venue_id": "v0", "kind": "curve", "order": 0,
            "start": 1000, "quote_asset": "SOL"}


def swap(lid: str, time: int, index: int, holder: str, side: str, tok: float, quote: float) -> Row:
    return {"chain": "c", "launch_id": lid, "time": time, "height": time, "index": index,
            "holder_id": holder, "side": side, "token_amount": tok, "quote_amount": quote,
            "venue_id": "v0"}


def transfer(lid: str, time: int, index: int, frm: str | None, to: str, amount: float) -> Row:
    return {"chain": "c", "launch_id": lid, "time": time, "height": time, "index": index,
            "from_id": frm, "to_id": to, "amount": amount}


POOL = [{"chain": "c", "address": "pool0", "class": "pool"}]


def run(launches: list[Row], swaps: list[Row], transfers: list[Row], observed: int, cfg: Row | None) -> tuple:
    venues = [venue(L["launch_id"]) for L in launches]
    po = m.mirror_price(launches, venues, swaps, SOL, 20.0)
    grid = m.mirror_grid(launches, po, observed, cfg)
    cells, holders = m.mirror_labels(launches, venues, swaps, transfers, POOL, SOL, grid["cells"], cfg, po)
    return po, grid, cells, holders


def three_swaps(sell_tokens: float, sell_quote: float) -> list[Row]:
    # Swap 1: 0.2 SOL for 10 tokens = 0.02 SOL each x 100 USD = 2.0 USD; value 0.2 x 100 = 20.0,
    #   exactly q_min, so it qualifies.  Swap 2: 0.2 SOL / 5 = 0.04 x 100 = 4.0, value 20, qualifies.
    # Swap 3: a sale at 5.0 USD.
    return [swap("A", 1010, 0, "h1", "buy", 10, 0.2), swap("A", 1100, 0, "h2", "buy", 5, 0.2),
            swap("A", 1500, 0, "h1", "sell", sell_tokens, sell_quote)]


TRANSFERS_A = [transfer("A", 1010, 1, None, "h1", 10.0), transfer("A", 1100, 1, None, "h2", 5.0),
               transfer("A", 1500, 1, "h1", "pool0", 4.0)]


def test_three_swap_launch() -> None:
    sw = three_swaps(4, 0.2)  # swap 3: 0.2 / 4 = 0.05 x 100 = 5.0 USD, value 20
    po, grid, cells, holders = run([launch("A")], sw, TRANSFERS_A, 2000, CFG)
    assert po["price"] == pytest.approx([2.0, 4.0, 5.0]) and po["qualifies"] == [True] * 3
    # Cell t = 1000 + 60 = 1060 (1060 + 500 <= 2000). P_t = 2.0. Window (1060, 1560]: 4.0, 5.0.
    assert grid["cells"] == [("c", "A", 1060)]
    c = cells[0]
    assert (c["P_t"], c["U"], c["D"]) == (2.0, 5.0, 2.0)
    # y_top: U = 5 > 2 x 1.05 = 2.1 -> 0; y_bot: D = 2 >= 2 / 1.05 -> 1.
    assert (c["y_top"], c["y_bot"]) == (0, 1)
    # J = ceil(ln 100 / ln 1.01) = ceil(462.8) = 463; j* = floor(ln 2.5 / ln 1.01) =
    # floor(0.91629 / 0.0099503) = floor(92.09) = 92; k* = floor(ln 1 / u) = 0.
    assert m.mirror_J(m.mirror_config(CFG)) == 463
    assert (c["j_star"], c["k_star"]) == (92, 0)
    # Holdings at 1060: only h1's mint of 10 -> Q = 10. h1 sells 4 (<= 10 held) at 5.0, bin 92
    # (its own bin, clamped by j* = 92): S_top[92] = 4 / 10 = 0.4. y_h: 4 >= 0.01 x 10.
    # Label frame: S_top has J + 1 = 464 entries, None from bin 93 on (not reached).
    assert c["Q"] == 10.0 and len(c["S_top"]) == 464 and c["S_bot"] == [0.0] + [None] * 463
    assert c["S_top"][92] == pytest.approx(0.4) and c["S_top"][93:] == [None] * 371
    assert sum(x for x in c["S_top"] if x is not None) == pytest.approx(0.4) and c["created"] == 1000
    assert holders == [{"holder_id": "h1", "balance": 10.0, "y_h": 1, "chain": "c", "launch_id": "A",
                        "t": 1060, "rugged_in_window": False}]
    assert c["rugged_in_window"] is False and c["sales_unpriced"] == 0


def test_sale_clamped_to_remaining_balance() -> None:
    # h1 sells 25 tokens at 0.05 x 100... 1.25 / 25 = 0.05 -> 5.0 USD, but holds only 10 at t:
    # counted 10, so S_top[92] = 10 / 10 = 1.0.
    po, grid, cells, holders = run([launch("A")], three_swaps(25, 1.25), TRANSFERS_A, 2000, CFG)
    assert cells[0]["S_top"][92] == pytest.approx(1.0)


def test_grid_offsets_and_dropped_no_price() -> None:
    # H = 1000, g = 3600, observed 9200: offsets 60, 300, 900, 1800, 3600, 7200 (7200 + 1000 <= 8200);
    # 10800 would need 1000 + 10800 + 1000 <= 9200: no.
    cfg = {"H": 1000, "grid_step": 3600, "min_launches": 1}
    sw = [swap("A", 1010, 0, "h1", "buy", 10, 0.2), swap("B", 1500, 0, "h1", "buy", 10, 0.2)]
    launches = [launch("A"), launch("B")]
    venues = [venue("A"), venue("B")]
    po = m.mirror_price(launches, venues, sw, SOL, 20.0)
    grid = m.mirror_grid(launches, po, 9200, cfg)
    ts = [1000 + a for a in (60, 300, 900, 1800, 3600, 7200)]
    assert [c[2] for c in grid["cells"] if c[1] == "A"] == ts
    # B's first price is at 1500: t = 1060 and 1300 have none (2 dropped); 1900 on are kept.
    assert grid["counts"]["dropped_no_price"] == 2
    assert [c[2] for c in grid["cells"] if c[1] == "B"] == ts[2:]


def test_rug_and_dust() -> None:
    # t = 1060, H = 1000: window (1060, 2060] holds the end 1800. Swap 1: price 2.0 (value 20).
    # Swap 2 (1200): 0.15 / 5 = 0.03 x 100 = 3.0 but value 15 < 20: dust, no price. The rug sets
    # the death price 0: U = 2.0, D = 0. y_top = (2.0 <= 2.1) = 1; y_bot = (0 >= 2/1.05) = 0.
    # j* = 0; k* = J = 463 (D = 0). Selling: no sells; S_bot has 464 zero entries. Counts:
    # died_in_window 1, rugged_in_window 1.
    sw = [swap("R", 1010, 0, "h1", "buy", 10, 0.2), swap("R", 1200, 0, "h2", "buy", 5, 0.15)]
    trs = [transfer("R", 1010, 1, None, "h1", 10.0), transfer("R", 1200, 1, None, "h2", 5.0)]
    cfg = {"H": 1000, "grid_early": (60,), "min_launches": 1}
    po, grid, cells, holders = run([launch("R", end=1800, kind="rugged")], sw, trs, 3000, cfg)
    assert po["qualifies"] == [True, False]
    assert grid["cells"] == [("c", "R", 1060)]
    assert grid["counts"]["died_in_window"] == 1 and grid["counts"]["rugged_in_window"] == 1
    c = cells[0]
    assert (c["U"], c["D"], c["y_top"], c["y_bot"], c["j_star"], c["k_star"]) == (2.0, 0, 1, 0, 0, 463)
    assert c["S_top"] == [0.0] + [None] * 463 and c["S_bot"] == [0.0] * 464 and c["rugged_in_window"]
    assert holders[0]["y_h"] == 0 and holders[0]["rugged_in_window"] is True


def test_extremes_read_every_print_of_a_second() -> None:
    # t = 1060 (P_t = 2.0). At second 1200 two qualifying prints: 4.0 (0.2 / 5 x 100) then 3.0
    # (0.3 / 10 x 100, value 30). TKH-08: the top is the highest print, 4.0, not the last of the second.
    sw = [swap("A", 1010, 0, "h1", "buy", 10, 0.2), swap("A", 1200, 0, "h2", "buy", 5, 0.2),
          swap("A", 1200, 1, "h3", "buy", 10, 0.3)]
    po, grid, cells, holders = run([launch("A")], sw, [], 2000, CFG)
    assert (cells[0]["U"], cells[0]["D"], cells[0]["no_holders"], cells[0]["S_top"]) == (4.0, 2.0, True, None)
    assert holders == []


def test_death_price_of_a_dead_launch_stands() -> None:
    po = m.mirror_price([launch("D", end=1500, kind="dead")], [venue("D")],
                        [swap("D", 1010, 0, "h1", "buy", 10, 0.2)], SOL)
    path = po["paths"]["c:D"]
    assert m.mirror_price_at(path, 999) is None and m.mirror_price_at(path, 5000) == pytest.approx(2.0)


def test_simple_scores() -> None:
    # Brier: p = (0.81, 0.85, 0.3), y = (1, 0, 0): (0.0361 + 0.7225 + 0.09) / 3 = 0.2828666...
    p, y = [0.81, 0.85, 0.3], [1, 0, 0]
    assert m.mirror_brier(p, y) == pytest.approx((0.19**2 + 0.85**2 + 0.3**2) / 3)
    # REL: bin 8 holds 0.81 and 0.85 (mean 0.83, rate 0.5): 2 x 0.33^2 = 0.2178; bin 3: 0.3^2 = 0.09;
    # (0.2178 + 0.09) / 3 = 0.1026.
    assert m.mirror_reliability(p, y)[1] == pytest.approx(0.1026)
    # Binary log: -(ln 0.81 + ln 0.15 + ln 0.7) / 3
    assert m.mirror_binary_log(p, y) == pytest.approx(-(math.log(0.81) + math.log(0.15) + math.log(0.7)) / 3)
    # RPS, J = 2, q = (0.5, 0.3, 0.2), r = 1: F = (0.5, 0.8, 1), O = (0, 1, 1): 0.25 + 0.04 + 0 = 0.29.
    assert m.mirror_rps([[0.5, 0.3, 0.2]], [1]) == pytest.approx(0.29)
    assert m.mirror_dist_log([[0.5, 0.3, 0.2]], [1]) == pytest.approx(-math.log(0.3))
    # SE: j* = 1: forecasts (0.5, 0.2) vs S (0.4, 0.1): 0.01 + 0.01; bottom k* = 0: 0.3 vs 0: 0.09;
    # mean over 3 = 0.11 / 3.
    cell = {"S_top": [0.4, 0.1, None], "S_bot": [0.0, None, None], "sell_top": [0.5, 0.2, 0.0], "sell_bot": [0.3, 0.0, 0.0]}
    assert m.mirror_sell_se([cell]) == pytest.approx(0.11 / 3)


HT = [{"y_h": 1}, {"y_h": 0}, {"y_h": 0}, {"y_h": 0},
      {"y_h": 1, "rugged_in_window": True}]  # the rugged row is in no p_h (TKH-18)


def test_climatology_and_skill() -> None:
    # J = 2. Two training cells with j* = 0, 1: top_clim = (n_j + 1) / (2 + 3) = (0.4, 0.4, 0.2).
    tr = [{"y_top": 1, "y_bot": 0, "j_star": 0, "k_star": 0, "S_top": [0.2, None, None], "S_bot": [0.0, None, None]},
          {"y_top": 0, "y_bot": 0, "j_star": 1, "k_star": 2, "S_top": [0.4, 0.2, None], "S_bot": [0.0] * 3}]
    clim = m.mirror_climatology(tr, HT, 2)
    assert clim["top_clim"] == pytest.approx([0.4, 0.4, 0.2]) and clim["p_top"] == 0.5
    assert clim["bot_clim"] == pytest.approx([0.4, 0.2, 0.4])
    # sell_clim_top: bin 0 mean(0.2, 0.4) = 0.3; bin 1 only the second cell: 0.2; bin 2 none: 0.
    assert clim["sell_clim_top"] == pytest.approx([0.3, 0.2, 0.0]) and clim["p_h"] == 0.25
    # A forecaster identical to climatology has skill 0; BSS = 1 - BS / BS_clim.
    test = [dict(tr[0], p_top_now=0.5, p_bot_now=0.0, top_dist=clim["top_clim"],
                 bot_dist=clim["bot_clim"], sell_top=clim["sell_clim_top"],
                 sell_bot=clim["sell_clim_bot"], chain="c", launch_id="A")]
    hold = [{"chain": "c", "launch_id": "A", "p_sell": 0.25, "y_h": 1, "rugged_in_window": False}]
    out = m.mirror_scores(test, hold, tr, HT, 2, 1)
    assert out["BSS_top_now"] == pytest.approx(0.0) and out["RPSS_top_dist"] == pytest.approx(0.0)
    assert out["BS_top_now"] == pytest.approx(0.25)  # (0.5 - 1)^2
    assert out["LS_holder"] == pytest.approx(-math.log(0.25)) and out["LSS_holder"] == pytest.approx(0.0)
    assert out["LS_holder_rugged"] is None
