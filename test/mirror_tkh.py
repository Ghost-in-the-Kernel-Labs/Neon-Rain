"""The blind mirror of the token harness (TKH-27), written from docs/TOKENHARNESS.md alone.

Plain loops over lists of dicts; the standard library and `math` only. Inputs are lists of dicts
whose keys are exactly the column names of TKH-03. Not a test file: it has no test functions.

Public functions: mirror_config, mirror_price, mirror_price_at, mirror_grid, mirror_holdings,
mirror_labels, mirror_climatology, mirror_scores (and the single-rule scorers it uses).
"""

import bisect
import math
from collections.abc import Callable
from typing import Any

Row = dict[str, Any]

DEFAULTS = {
    "H": 86400, "epsilon": 0.05, "w": 0.01, "M": 100.0, "q_min": 20.0,
    "grid_early": (60, 300, 900, 1800), "grid_step": 3600, "m_h": 1e-05, "delta": 0.01,
    "min_launches": 10,
}


def mirror_config(overrides: Row) -> Row:
    """Return the defaults of TKH-22 with the keys of the dict `overrides` (or None) replaced."""
    cfg = dict(DEFAULTS)
    cfg.update(overrides or {})
    return cfg


def mirror_J(cfg: Row | None) -> int:
    """TKH-09: J = ceil(ln(M) / log1p(w))."""
    return math.ceil(math.log(cfg["M"]) / math.log1p(cfg["w"]))


def _key(row: Row) -> str:
    return f"{row['chain']}:{row['launch_id']}"


def _place(row: Row) -> tuple[int, int, int]:
    return (row["time"], row["height"], row["index"])


def _usd_index(quote_usd: list[Row]) -> Row:
    """asset -> (times, usd) sorted by time."""
    raw = {}
    for r in quote_usd:
        raw.setdefault(r["quote_asset"], []).append((r["time"], r["usd"]))
    out = {}
    for asset, rows in raw.items():
        rows.sort()
        out[asset] = ([a for a, _ in rows], [b for _, b in rows])
    return out


def _usd_at(index: int, asset: str | None, s: int) -> float | None:
    """USD of `asset` at second s: the last row with time <= s, None before the first."""
    if asset not in index:
        return None
    times, values = index[asset]
    i = bisect.bisect_right(times, s)
    return values[i - 1] if i else None


def _active(vlist: Row, s: int) -> tuple | None:
    """The venue (start, venue_id, quote_asset) active at s: the last whose start <= s, else None."""
    chosen = None
    for v in vlist:
        if v[0] <= s:
            chosen = v
    return chosen


def mirror_price(launches: list[Row], venues: list[Row], swaps: list[Row], quote_usd: list[Row], q_min: float = 20.0) -> Row:
    """TKH-06. Input: the launches, venues, swaps and quote_usd frames as lists of dicts, q_min.

    Output dict: "paths": launch key -> {"created", "end", "end_kind", "times" (qualifying swap
    seconds, in place order), "prices" (their USD prices), "keys" (their places)}; "price": per
    swap (aligned with `swaps`) its USD price or None; "qualifies": per swap a bool;
    "_usd", "_vinfo": the quote index and the per-launch sorted venue lists (used by mirror_grid).
    """
    usd = _usd_index(quote_usd)
    vinfo = {}
    for v in sorted(venues, key=lambda r: (r["chain"], r["launch_id"], r["order"])):
        vinfo.setdefault(_key(v), []).append((v["start"], v["venue_id"], v["quote_asset"]))
    paths = {_key(L): {"created": L["created"], "end": L["end"], "end_kind": L["end_kind"],
                       "steps": []} for L in launches}
    price, qualifies = [], []
    for sw in swaps:
        p, ok = _swap_price(sw, vinfo[_key(sw)], usd, q_min)
        price.append(p)
        qualifies.append(ok)
        if ok:
            paths[_key(sw)]["steps"].append((_place(sw), p))
    for path in paths.values():
        path["steps"].sort(key=lambda s: s[0])
        path["times"] = [s[0][0] for s in path["steps"]]
        path["prices"] = [s[1] for s in path["steps"]]
        path["keys"] = [s[0] for s in path["steps"]]
    return {"paths": paths, "price": price, "qualifies": qualifies, "_usd": usd, "_vinfo": vinfo}


def _swap_price(sw: Row, vlist: Row, usd: Row, q_min: float) -> tuple[float | None, bool]:
    """(price in USD or None, qualifies) of one swap."""
    asset = None
    for v in vlist:
        if v[1] == sw["venue_id"]:
            asset = v[2]
    u = _usd_at(usd, asset, sw["time"])
    if u is None:
        return None, False
    price = (sw["quote_amount"] / sw["token_amount"]) * u
    active = _active(vlist, sw["time"])
    ok = active is not None and active[1] == sw["venue_id"] and sw["quote_amount"] * u >= q_min
    return price, ok


def mirror_price_at(path: Row, s: int) -> float | None:
    """P(s) for one entry of mirror_price()["paths"]: None when undefined, 0.0 after a rug."""
    end = path["end"]
    if end is not None and s >= end:
        if path["end_kind"] == "rugged":
            return 0.0
        s = end  # dead: the last price stands, P(end)
    i = bisect.bisect_right(path["times"], s)
    return path["prices"][i - 1] if i else None


def _offsets(cfg: Row | None, created: int, end: int | None, observed_until: int) -> list[int]:
    """TKH-07: the labelled offsets of one launch, ascending."""
    g, H = cfg["grid_step"], cfg["H"]
    # Precision 5: the grid is a set of offsets (one cell per second).
    cand = set(cfg["grid_early"])
    j = 1
    while created + j * g + H <= observed_until:
        cand.add(j * g)
        j += 1
    return sorted(a for a in cand if created + a + H <= observed_until
                  and (end is None or created + a < end))


def mirror_grid(launches: list[Row], price_out: Row, observed_until: int, cfg: Row | None = None) -> Row:
    """TKH-07. Input: launches, the output of mirror_price, observed_until, a config dict.

    Output: {"cells": [(chain, launch_id, t)] sorted by (launch key, t), "counts": {...}} with
    counts dropped_no_price, dropped_no_quote, died_in_window, rugged_in_window, n_cells.
    """
    cfg = mirror_config(cfg)
    counts = {"dropped_no_price": 0, "dropped_no_quote": 0, "died_in_window": 0,
              "rugged_in_window": 0, "n_cells": 0}
    cells = []
    for L in sorted(launches, key=_key):
        path = price_out["paths"][_key(L)]
        vlist = price_out["_vinfo"][_key(L)]
        for a in _offsets(cfg, L["created"], L["end"], observed_until):
            t = L["created"] + a
            if mirror_price_at(path, t) is None:
                # Precision 5: neither price nor quote counts once, as no_price.
                counts["dropped_no_price"] += 1
            elif _usd_at(price_out["_usd"], _active(vlist, t)[2], t) is None:
                counts["dropped_no_quote"] += 1
            else:
                cells.append((L["chain"], L["launch_id"], t))
                _count_death(counts, L, t, cfg["H"])
    counts["n_cells"] = len(cells)
    return {"cells": cells, "counts": counts}


def _count_death(counts: Row, L: Row, t: int, H: int) -> None:
    if L["end"] is not None and t < L["end"] <= t + H:
        counts["died_in_window"] += 1
        if L["end_kind"] == "rugged":
            counts["rugged_in_window"] += 1


def mirror_holdings(transfers: list[Row], label_map: Row, t: int) -> Row:
    """TKH-04. Input: the transfers of ONE launch (dicts), label_map {(chain, address): class}, t.

    Output: {"balances": {holder address: balance > 0, unlabelled only}, "Q": held supply,
    "shares": {"share_pool": ..., ...}}. Raises ValueError on a balance below -1e-9 x minted.
    """
    rows = sorted((r for r in transfers if r["time"] <= t), key=lambda r: (r["height"], r["index"]))
    bal, minted = {}, 0.0
    for r in rows:
        if r["from_id"] is None:
            minted += r["amount"]
        else:
            a = (r["chain"], r["from_id"])
            bal[a] = bal.get(a, 0.0) - r["amount"]
        if r["to_id"] is not None:
            a = (r["chain"], r["to_id"])
            bal[a] = bal.get(a, 0.0) + r["amount"]
    # Precision 3: total minted is the mints strictly earlier than the cell.
    for a, b in bal.items():
        if b < -1e-9 * minted:
            raise ValueError(f"incomplete transfers: balance of {a} is {b}")
    pos = {a: b for a, b in bal.items() if b > 0}
    holders = {a[1]: b for a, b in pos.items() if a not in label_map}
    total = sum(pos.values())
    shares = {}
    for cls in ("pool", "burn", "contract", "bridge", "exchange"):
        part = sum(b for a, b in pos.items() if label_map.get(a) == cls)
        shares["share_" + cls] = part / total if total > 0 else 0.0  # Precision 3
    return {"balances": holders, "Q": sum(holders.values()), "shares": shares}


def _bin(num: float, den: float, w: float, J: int) -> int:
    """TKH-09, exactly as written: min(floor(ln(num/den) / log1p(w)), J)."""
    return min(math.floor(math.log(num / den) / math.log1p(w)), J)


def _window_prices(path: Row, t: int, H: int) -> list[float]:
    """TKH-08: the price of every qualifying swap in (t, t+H], and the death price if t < end <= t+H."""
    out = [p for tau, p in zip(path["times"], path["prices"]) if t < tau <= t + H]
    end = path["end"]
    if end is not None and t < end <= t + H:
        out.append(mirror_price_at(path, end))
    return out


def _group(rows: list[Row], keyfn: Callable[[Row], str]) -> dict[str, list[Row]]:
    out = {}
    for r in rows:
        out.setdefault(keyfn(r), []).append(r)
    return out


def mirror_labels(launches: list[Row], venues: list[Row], swaps: list[Row], transfers: list[Row], labels: list[Row], quote_usd: list[Row], cells: list[Row], cfg: Row | None = None, price_out: Row | None = None) -> tuple[list[Row], list[Row]]:
    """TKH-08 to TKH-11. Input: the frames (lists of dicts), `cells` = mirror_grid()["cells"].

    Output (cell_frame, holder_frame), the label frames of Precision 7. cell_frame rows: chain,
    launch_id, t, created, y_top, y_bot, j_star, k_star, S_top, S_bot (lists of length J+1, None in
    a bin not reached, the whole list None when Q = 0), rugged_in_window; plus extras P_t, U, D, Q,
    shares, died_in_window, no_holders, sales_unpriced, dropped_dust_holders. holder_frame rows:
    chain, launch_id, t, holder_id, y_h, rugged_in_window (plus balance).
    """
    cfg = mirror_config(cfg)
    po = price_out or mirror_price(launches, venues, swaps, quote_usd, cfg["q_min"])
    info = {_key(L): L for L in launches}
    sells = {}
    for i, sw in enumerate(swaps):
        if sw["side"] == "sell":
            sells.setdefault(_key(sw), []).append((sw, po["price"][i]))
    for lst in sells.values():
        lst.sort(key=lambda x: _place(x[0]))
    trs = _group(transfers, _key)
    lab = {(r["chain"], r["address"]): r["class"] for r in labels}
    cell_frame, holder_frame = [], []
    for chain, lid, t in cells:
        k = f"{chain}:{lid}"
        cell, hrows = _label_cell(info[k], po["paths"][k], sells.get(k, []), trs.get(k, []), lab, t, cfg)
        cell_frame.append(cell)
        holder_frame.extend(hrows)
    return cell_frame, holder_frame


def _label_cell(L: Row, path: Row, sells: list[Row], trs: list[Row], lab: Row, t: int, cfg: Row | None) -> tuple[Row, list[Row]]:
    H, w, J = cfg["H"], cfg["w"], mirror_J(cfg)
    p_t = mirror_price_at(path, t)
    cand = [p_t] + _window_prices(path, t, H)
    top, bottom = max(cand), min(cand)
    j_star = _bin(top, p_t, w, J)
    k_star = J if bottom == 0 else _bin(p_t, bottom, w, J)
    hold = mirror_holdings(trs, lab, t)
    end = L["end"]
    died = end is not None and t < end <= t + H
    cell = {"chain": L["chain"], "launch_id": L["launch_id"], "t": t, "created": L["created"], "P_t": p_t, "U": top,
            "D": bottom, "y_top": 1 if top <= p_t * (1 + cfg["epsilon"]) else 0,
            "y_bot": 1 if bottom >= p_t / (1 + cfg["epsilon"]) else 0, "j_star": j_star,
            "k_star": k_star, "Q": hold["Q"], "shares": hold["shares"], "died_in_window": died,
            "rugged_in_window": died and L["end_kind"] == "rugged", "no_holders": hold["Q"] <= 0}
    hrows = []
    cell.update({"S_top": None, "S_bot": None, "sales_unpriced": 0, "dropped_dust_holders": 0})
    if not cell["no_holders"]:
        sel = _selling(sells, hold, p_t, (j_star, k_star), t, cfg)
        cell.update({k: sel[k] for k in ("S_top", "S_bot", "sales_unpriced", "dropped_dust_holders")})
        for h in sel["holders"]:
            hrows.append(dict(h, chain=L["chain"], launch_id=L["launch_id"], t=t,
                              rugged_in_window=cell["rugged_in_window"]))
    return cell, hrows


def _selling(sells: list[Row], hold: Row, p_t: float, stars: tuple[int, int], t: int, cfg: Row | None) -> Row:
    """TKH-10 and TKH-11 for one cell with Q > 0."""
    H, w, J = cfg["H"], cfg["w"], mirror_J(cfg)
    j_star, k_star = stars
    remaining = dict(hold["balances"])
    sold = {}
    s_top, s_bot = [0.0] * (j_star + 1), [0.0] * (k_star + 1)
    unpriced = 0
    for sw, p in sells:
        if not t < sw["time"] <= t + H:
            continue
        c = min(sw["token_amount"], remaining.get(sw["holder_id"], 0.0))
        if c <= 0:
            continue  # Precision 6
        remaining[sw["holder_id"]] -= c
        sold[sw["holder_id"]] = sold.get(sw["holder_id"], 0.0) + c
        if p is None:
            unpriced += 1
        elif p >= p_t:
            s_top[min(_bin(p, p_t, w, J), j_star)] += c
        else:
            s_bot[min(_bin(p_t, p, w, J), k_star)] += c
    Q = hold["Q"]
    holders, dust = _holder_events(hold, sold, cfg)
    return {"S_top": [x / Q for x in s_top] + [None] * (J - j_star),
            "S_bot": [x / Q for x in s_bot] + [None] * (J - k_star),
            "sales_unpriced": unpriced, "holders": holders, "dropped_dust_holders": dust}


def _holder_events(hold: Row, sold: Row, cfg: Row | None) -> tuple[list[Row], int]:
    holders, dust = [], 0
    for h in sorted(hold["balances"]):
        b = hold["balances"][h]
        if b >= cfg["m_h"] * hold["Q"]:
            # Precision 6: the counted amounts, priced or not.
            holders.append({"holder_id": h, "balance": b,
                            "y_h": 1 if sold.get(h, 0.0) >= cfg["delta"] * b else 0})
        else:
            dust += 1
    return holders, dust


# ---------------------------------------------------------------- scores (TKH-17 to TKH-20)


# The scores live in test/mirror_tkh_scores.py (the 400-line limit); re-exported so callers keep one name.
from mirror_tkh_scores import (  # noqa: E402
    mirror_binary_log,
    mirror_brier,
    mirror_climatology,
    mirror_dist_log,
    mirror_reliability,
    mirror_rps,
    mirror_scores,
    mirror_sell_se,
)

__all__ = [
    "mirror_binary_log", "mirror_brier", "mirror_climatology", "mirror_dist_log", "mirror_reliability",
    "mirror_rps", "mirror_scores", "mirror_sell_se",
]
