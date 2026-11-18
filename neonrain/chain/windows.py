"""R-045 (a) and (b): the sample's daily creation windows and the hashed subsample of holders.

Pure functions of a seed: no clock (MOD-05), no network, no file. The seed's text is hashed with SHA-256 and its first
eight bytes, read big-endian, seed `random.Random`; Python's `hash()` is never used, so the draw is the same in every
process. The draw order is fixed: first the hours that get one extra window (a sample of `days % 24` of the 24 hours,
drawn with `rng.sample`), then the shuffle of the hour list (`rng.shuffle`: each hour `days // 24` times plus the
extras), then, day by day, the start second inside the hour (`rng.randint(0, 3600 - width)`). A change to any of these
steps changes the frame; `test/test_chain_windows.py` pins the first three starts.
"""
import hashlib
import random
from datetime import date, timedelta

import polars as pl

SAMPLE_FIRST_DAY = "2026-05-06"
SAMPLE_DAYS = 183  # to 2026-11-04 inclusive; each launch is then observed 7 days, to at most 2026-11-11
WINDOW_SECONDS = 64
SEED = "neon-rain-R-045-2026-11-13"
# R-045 (b): every fourth window's launches had their holders sampled (amended 2026-11-13); amended 2026-11-18, before
# any T-08 run: every window (all 183). The hash rule (HOLDER_MODULUS), the cap and L are unchanged.
HOLDER_WINDOW_EVERY = 1
HOLDER_MODULUS = 4  # R-045 (b): a quarter of the holders
SECONDS_PER_HOUR = 3600
SECONDS_PER_DAY = 86400
EPOCH = date(1970, 1, 1)


def rng_for(seed: str) -> random.Random:
    """The generator a seed names: SHA-256 of its text, the first eight bytes read big-endian."""
    return random.Random(int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "big"))


def balanced_hours(rng: random.Random, days: int) -> list[int]:
    """One hour of the day for each day: every hour `days // 24` times, `days % 24` hours once more, shuffled."""
    base, extra = divmod(days, 24)
    hours = [hour for hour in range(24) for _ in range(base)] + rng.sample(range(24), extra)
    rng.shuffle(hours)
    return hours


def windows(seed: str = SEED, first_day: str = SAMPLE_FIRST_DAY, days: int = SAMPLE_DAYS,
            width: int = WINDOW_SECONDS) -> pl.DataFrame:
    """One creation window a day: `day_index`, `day` (ISO), `start` and `end` (UTC epoch seconds, end exclusive),
    `hour`, `even` (day_index is even: fetched first), `holder_window` (every window: R-045 (b) as amended 2026-11-18;
    every fourth from 2026-11-13)."""
    rng = rng_for(seed)
    hours = balanced_hours(rng, days)
    first = date.fromisoformat(first_day)
    rows = []
    for index, hour in enumerate(hours):
        day = first + timedelta(days=index)
        start = (day - EPOCH).days * SECONDS_PER_DAY + hour * SECONDS_PER_HOUR
        start += rng.randint(0, SECONDS_PER_HOUR - width)
        rows.append({
            "day_index": index, "day": day.isoformat(), "start": start, "end": start + width, "hour": hour,
            "even": index % 2 == 0, "holder_window": index % HOLDER_WINDOW_EVERY == 0,
        })
    schema = {"day_index": pl.Int64, "day": pl.String, "start": pl.Int64, "end": pl.Int64, "hour": pl.Int64,
              "even": pl.Boolean, "holder_window": pl.Boolean}
    return pl.DataFrame(rows, schema=schema)


def holder_sampled(address: str, seed: str = SEED) -> bool:
    """R-045 (b): the wallet is in the subsample when `sha256(seed:address) % 4 == 0`, a hash independent of behaviour."""
    return int(hashlib.sha256(f"{seed}:{address}".encode()).hexdigest(), 16) % HOLDER_MODULUS == 0
