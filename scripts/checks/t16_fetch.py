"""T-16's new launches (R-067 (1), (5)): the 105 creation windows, and a fetcher that stops at the credit cap.

The windows are numbered in the order they are fetched: every day's first window, then every day's second, then the
third, so a stopped fetch is still an even sample. Helius bills `getTransactionsForAddress` with full transactions at
10 credits per 100 returned, rounded up, 10 at least (docs/ACCESS-ROUTES.md section 3); `Capped` counts them so in a
ledger file that outlives the process, and asks for no page once the cap is reached.
"""
from collections.abc import Callable
from pathlib import Path

import polars as pl

from neonrain.chain.windows import windows
from scripts.checks import launchfetch, quoteusd

SEEDS = ("neon-rain-T-16-1", "neon-rain-T-16-2", "neon-rain-T-16-3")
FIRST_DAY = "2026-11-05"
DAYS = 35
# Decision: R-067 (5) (at the cap the fetch stops and Ghost is asked)
CREDIT_CAP = 400_000


def table() -> pl.DataFrame:
    """The 105 windows, `day_index` 0 to 104 in fetch order."""
    every = pl.concat([windows(seed, FIRST_DAY, DAYS) for seed in SEEDS])
    return every.with_columns(day_index=pl.int_range(pl.len()))


def credits_of(returned: int) -> int:
    """What one answered page costs: 10 credits per 100 transactions returned, rounded up, 10 at least."""
    return 10 * max(1, -(-returned // 100))


class Capped(launchfetch.Fetcher):
    """A Fetcher that adds each page's credits to `ledger` and raises FetchError in place of a page past the cap."""

    def __init__(self, client: quoteusd.Client, sleep: Callable[[float], None], ledger: Path) -> None:
        super().__init__(client, sleep)
        self.ledger = ledger

    def spent(self) -> int:
        """The credits in the ledger; 0 when there is none yet."""
        return int(self.ledger.read_text()) if self.ledger.exists() else 0

    def page(self, address: str, start: int, end: int, token: str | None) -> tuple[list[dict], str | None]:
        """One page, unless the ledger is at the cap."""
        before = self.spent()
        if before >= CREDIT_CAP:
            raise launchfetch.FetchError(f"stopped at {before} Helius credits, the cap of {CREDIT_CAP} (R-067 (5)): "
                                         f"ask Ghost before going on")
        data, following = super().page(address, start, end, token)
        self.ledger.write_text(f"{before + credits_of(len(data))}\n")
        return data, following
