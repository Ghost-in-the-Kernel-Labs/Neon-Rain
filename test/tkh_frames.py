"""Hand-built token markets for the token harness's tests: rows as tuples, frames typed as TKH-03 says."""
import polars as pl

from neonrain.tokenharness.market import LABELS, LAUNCHES, QUOTE_USD, SWAPS, TRANSFERS, VENUES, TokenMarket


def frame(rows: list[tuple], schema: dict) -> pl.DataFrame:
    """A frame of the given rows, in the schema's column order."""
    return pl.DataFrame(rows, schema=schema, orient="row")


def market(launches: list[tuple], venues: list[tuple], swaps: list[tuple] | None = None,
           transfers: list[tuple] | None = None, labels: list[tuple] | None = None,
           quote_usd: list[tuple] | None = None) -> TokenMarket:
    """A TokenMarket of these rows; observed_until is the launches' latest, as TKH-03 asks.

    launches (chain, launch_id, created, end, end_kind, observed_until); venues (chain, launch_id, venue_id, kind,
    order, start, quote_asset); swaps (chain, launch_id, time, height, index, holder_id, side, token_amount,
    quote_amount, venue_id); transfers (chain, launch_id, time, height, index, from_id, to_id, amount); labels
    (chain, address, class); quote_usd (quote_asset, time, usd).
    """
    made = frame(launches, LAUNCHES)
    return TokenMarket(made, frame(venues, VENUES), frame(swaps or [], SWAPS), frame(transfers or [], TRANSFERS),
                       frame(labels or [], LABELS), frame(quote_usd or [], QUOTE_USD), made["observed_until"].max())


def swap(time: int, index: int, holder: str, side: str, tokens: float, quote: float, venue: str,
         launch: str = "L1", chain: str = "solana") -> tuple:
    """One swap row; its height is its time (a slot a second, enough for a test)."""
    return (chain, launch, time, time, index, holder, side, tokens, quote, venue)


def move(time: int, index: int, source: str | None, target: str | None, amount: float, launch: str = "L1",
         chain: str = "solana") -> tuple:
    """One transfer row; its height is its time."""
    return (chain, launch, time, time, index, source, target, amount)
