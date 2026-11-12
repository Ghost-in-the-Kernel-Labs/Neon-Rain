"""TKH-26 items 5 and 7 (and 7b, the coordinator's ruling at 9.6): exits read as survival records. Item 5: exits
alone understate the planted sell point, Kaplan–Meier over all positions recovers it. Item 7: an actor's own past exits
beat a pooled hazard (unrealized multiple, time held, age; roadmap 10.4(a)) only when its trait is stable; 7 is the
patience, 7b the level (the sell point) from what R-045(b) gives on real data. Split from test/test_tkh_adversarial.py
for the 400-line limit; its market, grid and helpers are imported from there."""
import functools
from bisect import bisect_right

import numpy as np
import polars as pl
import pytest
from test_tkh_adversarial import HOLDER, SMALL, Fit, Labelled, J, TARGET, golden, grid, spread

from neonrain.tokenharness import price as px
from neonrain.tokenharness import scoring, split
from neonrain.tokenharness import synthetic as sy
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket
from neonrain.tokenharness.scoring import Frames


# --- 5. Exits without the held positions (F-13); 7. traits recovered ---------------------------------------------

def positions(market: TokenMarket, truth: sy.Truth) -> list[tuple]:
    """Every actor's position, from its own address's buy to its next sell: (launch key, actor, opened, closed or
    None, cost, exit price or None, highest qualifying price seen while held, address)."""
    owner = {a: actor for actor, addresses in truth.addresses.items() for a in addresses}
    found = []
    for launch in px.launches(market):
        times, prices = px.qualifying(launch)
        opened: dict[str, px.Trade] = {}
        for trade in [*launch.trades, None]:
            if trade is not None and trade.holder_id in owner and trade.side == "buy":
                opened[trade.holder_id] = trade
            elif trade is None or trade.holder_id in opened:
                for address, bought in list(opened.items()) if trade is None else [(trade.holder_id, opened.pop(
                        trade.holder_id))]:
                    until = launch.observed_until if trade is None else trade.time
                    seen = max([p for t, p in zip(times, prices) if bought.time <= t <= until], default=0.0)
                    found.append((f"{launch.chain}:{launch.launch_id}", owner[address], bought.time,
                                  trade and trade.time, bought.price, trade and trade.price, seen, address))
    return found


def km(records: list[tuple[float, bool]]) -> tuple[list[float], list[float]]:
    """Kaplan–Meier: each event's value ascending and the survival just after it; a censored record at a tie leaves
    the risk set after the events."""
    values, survival, s, at_risk = [], [], 1.0, len(records)
    for value, event in sorted(records, key=lambda r: (r[0], not r[1])):
        if event:
            s *= 1 - 1 / at_risk
            values.append(value)
            survival.append(s)
        at_risk -= 1
    return values, survival


def surviving(curve: tuple[list[float], list[float]], x: float) -> float:
    found = bisect_right(curve[0], x)
    return curve[1][found - 1] if found else 1.0


KM_BAND = 0.10  # relative; measured: planted median 1.577, Kaplan–Meier 1.557 (1.3%), exits alone 1.477


def test_exits_alone_understate_the_sell_point_and_kaplan_meier_recovers_it() -> None:
    """Stable actors' positions: a profitable exit is an event at its multiple; any other is censored at the highest
    multiple its holder saw."""
    market, _, truth = golden()
    held = [p for p in positions(market, truth) if p[1] in truth.stable]
    observed = [(p[5] / p[4], True) if p[5] and p[5] > p[4] else (max(p[6], p[4]) / p[4], False) for p in held]
    planted = float(np.median([truth.sell_point[(p[1], p[0])] for p in held]))
    assert float(np.mean([o[0] for o in observed if o[1]])) < planted  # censoring: the high sell points unseen
    values, survival = km(observed)
    assert abs(values[next(n for n, s in enumerate(survival) if s <= 0.5)] - planted) <= KM_BAND * planted


# --- 7. A stable trait recovered, an absence reported (T-08's rehearsal); 7b. the level trait --------------------

H = TARGET.H
M_EDGES, T_EDGES, A_EDGES, Q_EDGES = [0.7, 0.9, 1.1, 1.4, 2.0], [H / 4, H / 2, H, 2 * H], [H / 2, H, 2 * H, 4 * H], \
    [0.25, 0.5, 0.75]
STRATUM = (0.05, 0.95)  # holder cells scored: the pooled hazard's probability within it (not degenerate)
STATES: dict[int, tuple] = {}


def state(labelled: Labelled) -> tuple[list[tuple], dict[tuple, tuple]]:
    """The positions and, for each holder cell of an actor's open position, (actor, launch key, unrealized multiple
    P_t / cost, time held, age)."""
    market, labels, truth = labelled
    if id(market) not in STATES:
        held, spans, found = positions(market, truth), {}, {}
        for p in held:
            spans.setdefault((p[0], p[7]), []).append(p)
        paths = {f"{x.chain}:{x.launch_id}": (px.qualifying(x), x.created) for x in px.launches(market)}
        for chain, lid, t, holder in labels.holders.select(HOLDER).iter_rows():
            k = f"{chain}:{lid}"
            p = next((p for p in spans.get((k, holder), []) if p[2] <= t and (p[3] is None or t < p[3])), None)
            if p is not None:
                (times, prices), created = paths[k]
                found[(chain, lid, t, holder)] = (p[1], k, px.last_print(times, prices, t) / p[4], t - p[2], t - created)
        STATES[id(market)] = (held, found)
    return STATES[id(market)]


def records(held: list[tuple], level: bool, cut: int) -> dict[str, list[tuple[str, float, bool]]]:
    """Each actor's survival records from positions opened before `cut`: (launch key, value, event). The patience
    (7): the time held, censored at `cut` while open. The level (7b, R-045(b)): the exit multiple at the wallet's own
    trade prices when above 1, else censored at 1 (no past launch's price path is read)."""
    found: dict[str, list[tuple[str, float, bool]]] = {}
    for k, actor, opened, closed, cost, price, _, _ in held:
        done = closed is not None and closed < cut
        if opened < cut and level:
            found.setdefault(actor, []).append((k, price / cost, True) if done and price > cost else (k, 1.0, False))
        elif opened < cut:
            found.setdefault(actor, []).append((k, (closed if done else cut) - opened, done))
    return found


def coordinates(info: tuple, own: dict, curves: dict, level: bool) -> tuple[tuple, int]:
    """A holder cell's pooled-hazard bins (multiple, time held, age) and its own-history bin: the chance, from the
    actor's survival records in other launches, of an exit within the next step (H for 7, a 25% rise for 7b)."""
    actor, k, multiple, time_held, age = info
    base = (bisect_right(M_EDGES, multiple), bisect_right(T_EDGES, time_held), bisect_right(A_EDGES, age))
    if (actor, k) not in curves:
        mine = [(v, e) for key, v, e in own.get(actor, []) if key != k]
        curves[(actor, k)] = km(mine) if len(mine) >= 3 else None
    if curves[(actor, k)] is None:
        return base, -1
    x, further = (multiple, 1.25 * multiple) if level else (time_held, time_held + H)
    before = surviving(curves[(actor, k)], x)
    return base, bisect_right(Q_EDGES, 1.0 if before == 0 else 1 - surviving(curves[(actor, k)], further) / before)


def trait(labelled: Labelled, level: bool) -> Fit:
    """LS skill of the own-history hazard over the pooled hazard on the stratum's test holder cells."""
    held, info = state(labelled)

    def fit(train: Frames, test: Frames) -> dict[str, float | None]:
        clim, curves = scoring.climatology(train, J), {}
        own = records(held, level, int(train.cells["t"].max()) + H + 1)
        coded = [[(*coordinates(info[tuple(r[:4])], own, curves, level), r[4], r[1]) for r in
                  f.filter(~pl.col("rugged_in_window")).select(*HOLDER, "y_h").iter_rows() if tuple(r[:4]) in info]
                 for f in (train.holders, test.holders)]
        tally: dict = {}
        for base, q, y, _ in coded[0]:
            tally.setdefault(base, []).append(y)
            tally.setdefault((base, q), []).append(y)
        pooled = {b: (sum(v) + 2 * clim.p_sell) / (len(v) + 2) for b, v in tally.items() if len(b) == 3}
        mine = {c: (sum(v) + 5 * pooled[c[0]]) / (len(v) + 5) for c, v in tally.items() if len(c) == 2}
        scored = [(pooled.get(b, clim.p_sell), mine.get((b, q), pooled.get(b, clim.p_sell)), y, launch)
                  for b, q, y, launch in coded[1]]
        kept = [s for s in scored if STRATUM[0] <= s[0] <= STRATUM[1]]
        if len({s[3] for s in kept}) < 2:
            return {"trait": None}
        ys = [s[2] for s in kept]
        return {"trait": scoring.skill(scoring.log_score([s[1] for s in kept], ys),
                                       scoring.log_score([s[0] for s in kept], ys))}
    return fit


# Measured at 9.6 (LS skill of own over pooled, group axis of 5, on WIDE; mean, sd per seed 0, 1, 2):
# patience π = 0.5: (0.070, 0.062), (0.042, 0.072), (0.068, 0.054); π = 0: (−0.018, 0.030), (−0.024, 0.011),
# (−0.024, 0.020). Level (7b) π = 0.5: (−0.006, 0.045), (0.007, 0.043), (−0.012, 0.044); π = 0: (−0.025, 0.027),
# (−0.022, 0.010), (−0.017, 0.009). The rule (chosen after measuring, reported): with a stable trait every seed's
# mean is above 0 and at least two of three beyond their sd; without, none beyond. 7b fails it: reported for Ghost.
TRAIT_SEEDS = range(3)
LEVEL_ABSENT = pytest.mark.xfail(strict=True, reason="7b: own trade prices alone do not recover the sell point")
WIDE = sy.TokenMarketConfig(**{**SMALL.__dict__, "launches": 120, "actors": 160, "span": 24 * sy.DAY})


@functools.cache
def wide(seed: int, pi_stable: float) -> Labelled:
    """SMALL twice as long and as wide (8.6 launches an actor still), so each held-out group has launches enough."""
    market, truth = sy.build(sy.TokenMarketConfig(**{**WIDE.__dict__, "pi_stable": pi_stable}), seed)
    return market, tg.labels(market, TARGET), truth


@pytest.mark.slow
@pytest.mark.parametrize(("level", "pi_stable"), [(False, 0.5), (False, 0.0), pytest.param(True, 0.5,
                                                  marks=LEVEL_ABSENT), (True, 0.0)])
def test_an_actors_own_exits_beat_the_pooled_hazard_only_when_the_trait_is_stable(level: bool,
                                                                                    pi_stable: float) -> None:
    found = []
    for seed in TRAIT_SEEDS:
        labelled = wide(seed, pi_stable)
        groups = spread(grid(labelled, trait(labelled, level), split.GROUPS), "trait").groups
        assert groups is not None and groups.sd is not None
        found.append(groups)
    beyond = sum(g.mean > g.sd for g in found)  # type: ignore[operator]
    assert (all(g.mean > 0 for g in found) and beyond >= 2) if pi_stable > 0 else beyond == 0, found
