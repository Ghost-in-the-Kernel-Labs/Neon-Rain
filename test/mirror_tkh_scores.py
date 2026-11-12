"""The blind mirror's scores (TKH-17 to TKH-21), split from test/mirror_tkh.py for the 400-line limit; written blind
from docs/TOKENHARNESS.md alone, never edited (TKH-27)."""
import bisect
import math
from typing import Any

Row = dict[str, Any]


def mirror_brier(forecasts: list[float], outcomes: list[float]) -> float | None:
    """TKH-18: (1/n) sum (p - y)^2; None for no rows."""
    n = len(forecasts)
    return math.fsum((p - y) ** 2 for p, y in zip(forecasts, outcomes)) / n if n else None


def mirror_binary_log(forecasts: list[float], outcomes: list[float]) -> float | None:
    """TKH-18: -(1/n) sum [y ln p + (1-y) ln(1-p)]; None for no rows."""
    n = len(forecasts)
    if not n:
        return None
    return -math.fsum(math.log(p) if y == 1 else math.log(1 - p)
                      for p, y in zip(forecasts, outcomes)) / n


def _rel_bin(p: float) -> int:
    return bisect.bisect_right([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9], p)


def mirror_reliability(forecasts: list[float], outcomes: list[float]) -> tuple[list, float | None]:
    """TKH-18: (curve, REL). curve = list of 10 (n_b, mean forecast, outcome rate) (None if n_b=0)."""
    n = len(forecasts)
    members = [[] for _ in range(10)]
    for p, y in zip(forecasts, outcomes):
        members[_rel_bin(p)].append((p, y))
    curve, total = [], 0.0
    for m in members:
        if not m:
            curve.append((0, None, None))
            continue
        pb = math.fsum(p for p, _ in m) / len(m)
        yb = math.fsum(y for _, y in m) / len(m)
        curve.append((len(m), pb, yb))
        total += len(m) * (pb - yb) ** 2
    return curve, (total / n if n else None)


def mirror_dist_log(dists: list[list[float]], realized: list[int]) -> float | None:
    """TKH-19: mean of -ln q[r] over rows; None for no rows."""
    n = len(dists)
    return -math.fsum(math.log(q[r]) for q, r in zip(dists, realized)) / n if n else None


def mirror_rps(dists: list[list[float]], realized: list[int]) -> float | None:
    """TKH-19: mean over rows of sum_m (F_m - O_m)^2, F the running sum of q, O_m = 1 for m >= r."""
    if not dists:
        return None
    per_row = []
    for q, r in zip(dists, realized):
        f, s = 0.0, 0.0
        for m in range(len(q)):
            f += q[m]
            s += (f - (1.0 if m >= r else 0.0)) ** 2
        per_row.append(s)
    return math.fsum(per_row) / len(per_row)


def mirror_sell_se(cells: list[Row]) -> float | None:
    """TKH-20: mean of (forecast - S)^2 over every defined (row, side, bin)."""
    errs = []
    for c in cells:
        for side in ("top", "bot"):
            for j, s in enumerate(c["S_" + side] or []):
                if s is not None:  # a bin not reached has no label
                    errs.append((c["sell_" + side][j] - s) ** 2)
    return math.fsum(errs) / len(errs) if errs else None


def mirror_climatology(train_cells: list[Row], train_holders: list[Row], J: int) -> Row:
    """TKH-17. Input: training cell dicts (mirror_labels output) and training holder rows
    (dicts with y_h), J. Output: p_top, p_bot, top_clim, bot_clim, sell_clim_top,
    sell_clim_bot (lists of length J+1), p_h (clipped to [1e-6, 1-1e-6])."""
    n = len(train_cells)
    train_holders = [h for h in train_holders if not h.get("rugged_in_window")]  # TKH-18
    if n == 0 or not train_holders:
        raise ValueError("climatology needs training cells and training holder cells")
    out = {"p_top": math.fsum(c["y_top"] for c in train_cells) / n,
           "p_bot": math.fsum(c["y_bot"] for c in train_cells) / n}
    for side, star in (("top", "j_star"), ("bot", "k_star")):
        counts = [0] * (J + 1)
        for c in train_cells:
            counts[c[star]] += 1
        out[side + "_clim"] = [(x + 1) / (n + J + 1) for x in counts]
        out["sell_clim_" + side] = _mean_defined([c.get("S_" + side) for c in train_cells], J)
    ph = math.fsum(h["y_h"] for h in train_holders) / len(train_holders)
    out["p_h"] = min(max(ph, 1e-6), 1 - 1e-6)
    return out


def _mean_defined(vectors: list[list[float] | None], J: int) -> list[float]:
    out = []
    for j in range(J + 1):
        vals = [v[j] for v in vectors if v is not None and j < len(v) and v[j] is not None]
        out.append(math.fsum(vals) / len(vals) if vals else 0.0)
    return out


def _with_clim(cells: list[Row], holders: list[Row], clim: Row) -> tuple[list[Row], list[Row]]:
    cells2 = [dict(c, p_top_now=clim["p_top"], p_bot_now=clim["p_bot"],
                   top_dist=clim["top_clim"], bot_dist=clim["bot_clim"],
                   sell_top=clim["sell_clim_top"], sell_bot=clim["sell_clim_bot"]) for c in cells]
    return cells2, [dict(h, p_sell=clim["p_h"]) for h in holders]


def _score_set(cells: list[Row], holders: list[Row]) -> Row:
    """Every TKH-18 to TKH-20 score of forecasts in the rows (see mirror_scores)."""
    out = {}
    for side, star in (("top", "j_star"), ("bot", "k_star")):
        p = [c[f"p_{side}_now"] for c in cells]
        y = [c["y_" + side] for c in cells]
        out[f"BS_{side}_now"] = mirror_brier(p, y)
        out[f"REL_{side}_now"] = mirror_reliability(p, y)[1]
        d = [c[side + "_dist"] for c in cells]
        r = [c[star] for c in cells]
        out[f"LS_{side}_dist"] = mirror_dist_log(d, r)
        out[f"RPS_{side}_dist"] = mirror_rps(d, r)
    out["SE_sell"] = mirror_sell_se(cells)
    main = [h for h in holders if not h["rugged_in_window"]]
    p, y = [h["p_sell"] for h in main], [h["y_h"] for h in main]
    out["LS_holder"] = mirror_binary_log(p, y)
    out["BS_holder"] = mirror_brier(p, y)
    out["REL_holder"] = mirror_reliability(p, y)[1]
    rug = [h for h in holders if h["rugged_in_window"]]  # TKH-18: LS only
    out["LS_holder_rugged"] = mirror_binary_log([h["p_sell"] for h in rug], [h["y_h"] for h in rug])
    return out


def _skill(score: float | None, ref: float | None) -> float | None:
    if score is None or ref is None or ref == 0:
        return None
    return 1 - score / ref


def mirror_scores(test_cells: list[Row], test_holders: list[Row], train_cells: list[Row], train_holders: list[Row], J: int, min_launches: int = 10) -> Row:
    """TKH-17 to TKH-21 for one (fold, group) grid cell.

    Input: test_cells: list of dicts = a mirror_labels cell (truth: y_top, y_bot, j_star, k_star,
    S_top, S_bot) plus the forecasts p_top_now, p_bot_now, top_dist, bot_dist, sell_top, sell_bot
    (lists of length J+1; sell_* is indexed by bin, and only bins up to j_star / k_star are
    scored); test_holders: dicts with chain, launch_id, p_sell, y_h, rugged_in_window (bool);
    train_cells / train_holders: the same truth fields of the purged training rows (for the
    climatology); J; min_launches.
    Output dict: BS/REL_{top,bot}_now, LS/RPS_{top,bot}_dist, SE_sell, BS/LS/REL_holder,
    LS_holder_rugged, and skills BSS_{top,bot}_now, LSS_/RPSS_{top,bot}_dist, SES_sell,
    LSS_holder (None where the reference is 0). The cell metrics are None when the test cells
    come from fewer than min_launches launches, the holder metrics likewise on the holder rows'.
    """
    own = _score_set(test_cells, test_holders)
    clim = mirror_climatology(train_cells, train_holders, J)
    ref = _score_set(*_with_clim(test_cells, test_holders, clim))
    out = dict(own)
    for side in ("top", "bot"):
        out[f"BSS_{side}_now"] = _skill(own[f"BS_{side}_now"], ref[f"BS_{side}_now"])
        out[f"LSS_{side}_dist"] = _skill(own[f"LS_{side}_dist"], ref[f"LS_{side}_dist"])
        out[f"RPSS_{side}_dist"] = _skill(own[f"RPS_{side}_dist"], ref[f"RPS_{side}_dist"])
    out["SES_sell"] = _skill(own["SE_sell"], ref["SE_sell"])
    out["LSS_holder"] = _skill(own["LS_holder"], ref["LS_holder"])
    # Precision 9: min_launches applies to each frame's own rows.
    for names, rows in ((("BS_top_now", "REL_top_now", "BS_bot_now", "REL_bot_now", "LS_top_dist",
                           "RPS_top_dist", "LS_bot_dist", "RPS_bot_dist", "SE_sell", "BSS_top_now",
                           "BSS_bot_now", "LSS_top_dist", "LSS_bot_dist", "RPSS_top_dist",
                           "RPSS_bot_dist", "SES_sell"), test_cells),
                        (("BS_holder", "REL_holder", "LS_holder", "LS_holder_rugged", "LSS_holder"),
                         test_holders)):
        if len({(r["chain"], r["launch_id"]) for r in rows}) < min_launches:
            out.update({k: None for k in names})
    return out
