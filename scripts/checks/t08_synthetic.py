"""T-08's synthetic inputs (R-053 (4)): the rehearsal's market (test/test_tkh_traits.py's WIDE) after a history-only
warm-up, as a T-08 run reads it. The real run never imports this module (R-053 (6))."""
from bisect import bisect_left
from statistics import median

import polars as pl

from neonrain.tokenharness import split
from neonrain.tokenharness import synthetic as sy
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket
from scripts.checks.t08 import MIN_PAST, Inputs, first_buys, histories, past_positions

# The rehearsal's target and spans (test/test_tkh_traits.py's TARGET, SPANS)
SYNTHETIC_TARGET = tg.TargetConfig(H=21_600, w=0.1, grid_step=3_600)
SYNTHETIC_SPANS = {"design": 8 * sy.DAY, "min_train": 2 * sy.DAY, "step": 2 * sy.DAY}
SAMPLE_DAYS = 24  # the universe left after the warm-up is WIDE's: 120 launches over 24 days, 160 actors
LAUNCHES_A_DAY = 5
WARMUPS = (8, 16, 24)  # the warm-up lengths measured, in days (R-053 (4))
# Decision: R-053 (4) (the warm-up's length by one count only, never by S, then frozen): the median past positions
# of scored wallet-entries (planted market, seeds 0, 1, 2; measured 2026-11-14 before any run of this setup) against
# the real uncapped median of 7: 8 days 4, 4, 4; 16 days 4, 4, 4; 24 days 5, 5, 5. The nearest is 24 days.
# Corrected 2026-11-16 (R-057 (2)): the 7 was a scratch count of 2026-11-13 with no command; the rule as built
# gives 20 (quartiles 9 and 27): synthetic 5 against real 20. The warm-up stands, frozen; the probe is not rerun.
WARMUP_DAYS = 24
# Decision: R-057 (2) 3 (the second probe's warm-up, by the median count alone, the nearest to the real median, ties
# to the shorter): seeds 0, 1, 2 give 5, 6, 6 at 32 days; 7, 8, 8 at 48; 9, 10, 10 at 64; 13, 14, 15 at 96. The real
# uncapped median of record is 17 (20 when the rule was written): 96 is the nearest to either (2026-12-22, J-173).
SECOND_WARMUPS = (32, 48, 64, 96)
SECOND_WARMUP_DAYS = 96


def market(warmup_days: int = WARMUP_DAYS, pi_stable: float = 0.5) -> sy.TokenMarketConfig:
    """WIDE's market with `warmup_days` of launches before it at the same rate; π the stable share (0: absent)."""
    days = SAMPLE_DAYS + warmup_days
    return sy.TokenMarketConfig(launches=LAUNCHES_A_DAY * days, actors=160, span=days * sy.DAY, age=2 * sy.DAY,
                                participants=(8, 16), patience=(SYNTHETIC_TARGET.H / 2, 1.0), pi_stable=pi_stable)


def synthetic(seed: int, warmup_days: int = WARMUP_DAYS, pi_stable: float = 0.5) -> Inputs:
    """The synthetic market as a T-08 run reads it: the launches created in the first `warmup_days` are history
    only; every holder address with a buy in a launch after them is a sampled, uncapped wallet-entry, its history
    its swaps in the chain's other launches strictly before its first buy here, within the lookback L."""
    config = market(warmup_days, pi_stable)
    built, _ = sy.build(config, seed)
    swaps = built.swaps.sort("time", "height", "index")
    by_address: dict[tuple[str, str], list[tuple]] = {}
    for c, ln, h, *rest in swaps.select("chain", "launch_id", "holder_id", "time", "height", "index", "side",
                                        "token_amount").iter_rows():
        by_address.setdefault((c, h), []).append((ln, *rest))
    kept = built.launches.filter(pl.col("created") >= config.start + warmup_days * sy.DAY).select("chain",
                                                                                                  "launch_id")
    market_left = TokenMarket(*(frame.join(kept, on=["chain", "launch_id"], how="semi") for frame in built[:4]),
                              built.labels, built.quote_usd, built.observed_until)
    entries, history = [], []
    for (c, ln, h), first in sorted(first_buys(market_left.swaps).items()):
        entries.append((c, ln, h, False, first[0] - split.LOOKBACK))
        trades = by_address[(c, h)]
        for row in trades[:bisect_left([r[1:4] for r in trades], first)]:
            if row[0] != ln and row[1] >= first[0] - split.LOOKBACK:
                history.append((c, ln, h, *row))
    entry_schema = {"chain": pl.String, "launch_id": pl.String, "holder_id": pl.String, "capped": pl.Boolean,
                    "history_from": pl.Int64}
    history_schema = {"chain": pl.String, "launch_id": pl.String, "holder_id": pl.String, "token": pl.String,
                      "time": pl.Int64, "height": pl.Int64, "index": pl.Int64, "side": pl.String,
                      "token_amount": pl.Float64}
    manifest = {"synthetic": f"seed={seed}; warmup_days={warmup_days}; pi_stable={pi_stable}"}
    return Inputs(market_left, pl.DataFrame(entries, schema=entry_schema, orient="row"),
                  pl.DataFrame(history, schema=history_schema, orient="row"), manifest)


def scored_past_median(inputs: Inputs) -> float | None:
    """The median count of past positions over the scored wallet-entries (at least MIN_PAST): the one count the
    warm-up's length is chosen by (R-053 (4))."""
    firsts, kept = first_buys(inputs.market.swaps), histories(inputs)
    counts = []
    for c, ln, h in inputs.entries.select("chain", "launch_id", "holder_id").iter_rows():
        if (c, ln, h) in firsts:
            n = len(past_positions([r for r in kept.get((c, ln, h), []) if r[0] != ln], firsts[(c, ln, h)][0]))
            counts.append(n)
    scored = [n for n in counts if n >= MIN_PAST]
    return float(median(scored)) if scored else None
