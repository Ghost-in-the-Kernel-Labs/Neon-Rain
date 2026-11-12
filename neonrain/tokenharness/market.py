"""What the token harness is given (docs/TOKENHARNESS.md, TKH-01 to TKH-05): time, the frames, holdings, stamps.

Time is integer UTC seconds; a chain's (height, index) only orders events within one second (TKH-01). `running_time`
is what every adapter does to block times (TKH-02); `check_token_market` refuses a frame without the documented
layout (TKH-03); `holdings` gives balances and the held supply at a cell (TKH-04); `check_token_stamps` refuses an
input whose stamp is not strictly earlier than its cell, or reaches behind the lookback (TKH-05, TKH-15).
Pure functions of their arguments: no clock, no network.
"""
from bisect import bisect_right
from typing import NamedTuple

import polars as pl

from neonrain.harness.market import LayoutRefused, StampRefused

LOOKBACK = 15_811_200  # L, 183 days in seconds (TKH-15, R-043)
NEGATIVE_TOLERANCE = 1e-9  # a balance below −1e−9 × minted is refused (TKH-04)
CLASSES = ("pool", "burn", "contract", "bridge", "exchange")
END_KINDS = ("alive", "dead", "rugged")

STRING, INT = pl.String, pl.Int64
LAUNCHES = {"chain": STRING, "launch_id": STRING, "created": INT, "end": INT, "end_kind": STRING,
            "observed_until": INT}
VENUES = {"chain": STRING, "launch_id": STRING, "venue_id": STRING, "kind": STRING, "order": INT, "start": INT,
          "quote_asset": STRING}
SWAPS = {"chain": STRING, "launch_id": STRING, "time": INT, "height": INT, "index": INT, "holder_id": STRING,
         "side": STRING, "token_amount": pl.Float64, "quote_amount": pl.Float64, "venue_id": STRING}
TRANSFERS = {"chain": STRING, "launch_id": STRING, "time": INT, "height": INT, "index": INT, "from_id": STRING,
             "to_id": STRING, "amount": pl.Float64}
LABELS = {"chain": STRING, "address": STRING, "class": STRING}
QUOTE_USD = {"quote_asset": STRING, "time": INT, "usd": pl.Float64}
NULLABLE = {"launches": ("end",), "transfers": ("from_id", "to_id")}
# The order a frame's first offending row is named in (precision 2).
ORDER = {"launches": ["chain", "launch_id"], "venues": ["chain", "launch_id", "order"],
         "swaps": ["chain", "time", "height", "index"], "transfers": ["chain", "time", "height", "index"],
         "labels": ["chain", "address"], "quote_usd": ["quote_asset", "time"]}
# The order each frame's rules read it in: a row's neighbour is the previous row of this order (time rules on a chain's
# key, venues by order); no join or reader relies on a frame's own row order.
KEY = {"venues": ["chain", "launch_id", "order"], "swaps": ["chain", "height", "index"],
       "transfers": ["chain", "height", "index"]}
STAMPS = ("_stamp_time", "_stamp_height", "_stamp_index", "_stamp_from")
INPUT_KEYS = {"chain": STRING, "launch_id": STRING, "t": INT}


class TokenMarket(NamedTuple):
    """What the token harness is given (TKH-03), the frames in the document's order."""

    launches: pl.DataFrame
    venues: pl.DataFrame
    swaps: pl.DataFrame
    transfers: pl.DataFrame
    labels: pl.DataFrame
    quote_usd: pl.DataFrame
    observed_until: int


class Holdings(NamedTuple):
    """Holdings of one launch at one cell (TKH-04): the holders' balances, the held supply Q, the labelled shares."""

    balances: dict[str, float]  # each holder (an unlabelled address with a positive balance) to its balance
    held: float  # Q(t), the sum of the holders' balances in address order
    shares: dict[str, float]  # "share_pool", ...: each class's share of all positive balances, 0 when there are none


# Decision: TKH-01 (a key only breaks ties within a second; two chains' same second has no order)
def strictly_earlier(s: int, sigma: tuple[str, int, int] | None, t: int, kappa: tuple[str, int, int] | None) -> bool:
    """Whether the stamp (s, σ) is strictly earlier than the cell (t, κ); σ None is another chain's data (no key),
    κ None is ⊤, after every key of second t (a grid cell): then the rule is s ≤ t."""
    if s < t:
        return True
    if s > t:
        return False
    if kappa is None:
        return True
    if sigma is None or sigma[0] != kappa[0]:
        return False
    return sigma[1:] < kappa[1:]


# Decision: TKH-02 (each block's time is the running maximum of the raw times; the count is a finding)
def running_time(heights: list[int], times: list[int | None]) -> tuple[list[int], int]:
    """One chain's block times, the running maximum of the raw ones, and how many blocks' times were not their own.

    Heights must be strictly ascending (a height twice is refused) and the first raw time present: heights
    [1, 2, 3, 4], raw [10, None, 9, 12] give [10, 10, 10, 12] and a count of 2.
    """
    if len(heights) != len(times):
        raise LayoutRefused(f"{len(heights)} heights and {len(times)} times")
    for before, after in zip(heights, heights[1:]):
        if after <= before:
            raise LayoutRefused(f"heights are not strictly ascending: {after} follows {before}")
    if times and times[0] is None:
        raise LayoutRefused(f"block {heights[0]} has no raw time: start from an earlier height")
    out: list[int] = []
    count = 0
    for raw in times:
        kept = raw if not out else max(out[-1], out[-1] if raw is None else raw)
        count += kept != raw
        out.append(kept)
    return out, count


def check_layout(name: str, frame: pl.DataFrame, schema: dict[str, type[pl.DataType]]) -> None:
    """Refuse a frame without exactly its columns and their types, or with a null where none is allowed."""
    if sorted(frame.columns) != sorted(schema):
        raise LayoutRefused(f"{name} frame has columns {frame.columns}, expected {list(schema)}")
    for column, dtype in schema.items():
        if frame.schema[column] != dtype:
            raise LayoutRefused(f"{name} frame's {column} column is {frame.schema[column]}, expected {dtype}")
    for column in schema:
        if column not in NULLABLE.get(name, ()):
            first_bad(name, frame, [(pl.col(column).is_null(), f"{column} is null")])


def first_bad(name: str, frame: pl.DataFrame, rules: list[tuple[pl.Expr, str]]) -> None:
    """Refuse the frame at the first rule some row breaks, naming that rule's first row in the frame's order."""
    frame = frame.sort(KEY[name]) if name in KEY else frame
    for broken, reason in rules:
        bad = frame.filter(broken)
        if bad.height:
            row = bad.sort(ORDER[name]).select(ORDER[name]).row(0)
            raise LayoutRefused(f"{name} frame refused at row {row}: {reason}")


def twice(columns: list[str]) -> pl.Expr:
    """Rows whose values in these columns appear on another row too."""
    return pl.struct(columns).is_duplicated()


def lower_chain() -> tuple[pl.Expr, str]:
    """The rule that a chain is a lowercase String."""
    return pl.col("chain") != pl.col("chain").str.to_lowercase(), "chain is not lowercase"


def with_launch(frame: pl.DataFrame, launches: pl.DataFrame) -> pl.DataFrame:
    """The frame with its launch's created, end and observed_until (prefixed launch_), null for no such launch."""
    own = launches.select("chain", "launch_id", *[pl.col(c).alias(f"launch_{c}") for c in
                                                  ("created", "end", "observed_until")])
    return frame.join(own, on=["chain", "launch_id"], how="left")


# Decision: TKH-03 (the launches: end null exactly when alive, each at or before its own observed_until)
def check_launches(launches: pl.DataFrame) -> None:
    """The launches frame's layout and rules (TKH-03, precision 2)."""
    check_layout("launches", launches, LAUNCHES)
    first_bad("launches", launches, [
        lower_chain(), (twice(["chain", "launch_id"]), "the launch appears twice"),
        (~pl.col("end_kind").is_in(END_KINDS), "end_kind is not alive, dead or rugged"),
        (pl.col("end").is_null() != (pl.col("end_kind") == "alive"), "end is null exactly when end_kind is alive"),
        (pl.col("end") < pl.col("created"), "end is before created"),
        (pl.col("observed_until") < pl.col("created"), "observed_until is before created"),
        (pl.col("end") > pl.col("observed_until"), "end is after the launch's observed_until"),
    ])


# Decision: TKH-03 (venues: 0, 1, ... with no gap, venue 0 at created, migrations strictly later, a curve only first)
def check_venues(venues: pl.DataFrame, launches: pl.DataFrame) -> None:
    """The venues frame's layout and rules, and every launch with a venue 0 (TKH-03, precision 2)."""
    check_layout("venues", venues, VENUES)
    keyed = with_launch(venues, launches)
    group = ["chain", "launch_id"]
    first_bad("venues", keyed, [
        lower_chain(), (pl.col("launch_created").is_null(), "the launch is not in launches"),
        (~pl.col("kind").is_in(["curve", "pool"]), "kind is not curve or pool"),
        (twice(["chain", "launch_id", "venue_id"]), "the venue appears twice"),
        (pl.col("order") != pl.int_range(pl.len()).over(group), "order is not 0, 1, ... with no gap"),
        ((pl.col("order") == 0) & (pl.col("start") != pl.col("launch_created")), "venue 0 does not start at created"),
        (pl.col("start") <= pl.col("start").shift(1).over(group), "start is not after the previous venue's start"),
        ((pl.col("kind") == "curve") & (pl.col("order") != 0), "a curve that is not venue 0"),
        (pl.col("start") > pl.col("launch_observed_until"), "start is after the launch's observed_until"),
    ])
    first = venues.filter(pl.col("order") == 0).select("chain", "launch_id")
    first_bad("launches", launches.join(first, on=["chain", "launch_id"], how="anti"), [(pl.lit(True), "no venue 0")])


def event_rules() -> list[tuple[pl.Expr, str]]:
    """The rules swaps and transfers share (TKH-03): a launch, a unique key, time non-decreasing in key per chain."""
    return [
        lower_chain(), (pl.col("launch_created").is_null(), "the launch is not in launches"),
        (twice(["chain", "height", "index"]), "the key (chain, height, index) appears twice"),
        (pl.col("time") < pl.col("time").shift(1).over("chain"), "time decreases as the key increases (TKH-02)"),
        (pl.col("time") > pl.col("launch_observed_until"), "time is after the launch's observed_until"),
    ]


# Decision: TKH-03 (swaps: positive amounts, on one of the launch's venues, within the launch's life)
def check_swaps(swaps: pl.DataFrame, venues: pl.DataFrame, launches: pl.DataFrame) -> None:
    """The swaps frame's layout and rules (TKH-03)."""
    check_layout("swaps", swaps, SWAPS)
    keyed = with_launch(swaps, launches)
    own = venues.select("chain", "launch_id", "venue_id", pl.lit(True).alias("venue_known"))
    keyed = keyed.join(own, on=["chain", "launch_id", "venue_id"], how="left")
    first_bad("swaps", keyed, event_rules() + [
        (~pl.col("side").is_in(["buy", "sell"]), "side is not buy or sell"),
        (~(pl.col("token_amount") > 0), "token_amount is not above 0"),
        (~(pl.col("quote_amount") > 0), "quote_amount is not above 0"),
        (pl.col("venue_known").is_null(), "venue_id is not one of the launch's venues"),
        (pl.col("time") < pl.col("launch_created"), "time is before the launch's created"),
        (pl.col("time") > pl.col("launch_end"), "time is after the launch's end"),
    ])


def check_transfers(transfers: pl.DataFrame, launches: pl.DataFrame) -> None:
    """The transfers frame's layout and rules (TKH-03)."""
    check_layout("transfers", transfers, TRANSFERS)
    keyed = with_launch(transfers, launches)
    first_bad("transfers", keyed, event_rules() + [(~(pl.col("amount") > 0), "amount is not above 0")])


def check_labels_and_quotes(labels: pl.DataFrame, quote_usd: pl.DataFrame, observed_until: int) -> None:
    """Labels: a known class, an address once per chain; quote_usd: a positive usd, time strictly ascending per asset."""
    check_layout("labels", labels, LABELS)
    first_bad("labels", labels, [
        lower_chain(), (~pl.col("class").is_in(CLASSES), f"class is not one of {list(CLASSES)}"),
        (twice(["chain", "address"]), "the address appears twice"),
    ])
    check_layout("quote_usd", quote_usd, QUOTE_USD)
    first_bad("quote_usd", quote_usd, [
        (~(pl.col("usd") > 0), "usd is not above 0"),
        (twice(["quote_asset", "time"]), "time is not strictly ascending for the asset"),
        (pl.col("time") > observed_until, "time is after observed_until"),
    ])


# Decision: TKH-03 (each frame exactly as documented; the first offending row named in the frame's order)
def check_token_market(market: TokenMarket) -> None:
    """Refuse a TokenMarket whose frames break TKH-03: launches, venues, swaps, transfers, labels, quote_usd, then
    observed_until, which must be the maximum of the launches' own."""
    check_launches(market.launches)
    check_venues(market.venues, market.launches)
    check_swaps(market.swaps, market.venues, market.launches)
    check_transfers(market.transfers, market.launches)
    check_labels_and_quotes(market.labels, market.quote_usd, market.observed_until)
    latest = market.launches["observed_until"].max()
    if latest != market.observed_until:
        raise LayoutRefused(f"observed_until is {market.observed_until}, the launches' latest is {latest}")


Transfer = tuple[int, int, int, str | None, str | None, float]  # time, height, index, from_id, to_id, amount


class Ledger:
    """Balances of one launch built forward in place order (TKH-04), for cells taken at ascending seconds."""

    def __init__(self, rows: list[Transfer]) -> None:
        """`rows` sorted by place (time, height, index), as `transfer_rows` gives them."""
        self.rows = rows
        self.next = 0
        self.balances: dict[str, float] = {}
        self.minted = 0.0

    def take(self, row: Transfer) -> None:
        """Apply one transfer: its amount leaves from_id (unless a mint) and reaches to_id (unless destroyed)."""
        _, _, _, source, target, amount = row
        if source is None:
            self.minted += amount
        else:
            self.balances[source] = self.balances.get(source, 0.0) - amount
        if target is not None:
            self.balances[target] = self.balances.get(target, 0.0) + amount

    def at(self, t: int, labels: dict[str, str], where: str) -> Holdings:
        """Holdings at the grid cell (t, ⊤): every transfer with time ≤ t taken; t never below the last call's."""
        end = bisect_right(self.rows, t, key=lambda row: row[0])
        for row in self.rows[self.next:end]:
            self.take(row)
        self.next = end
        return settle(self.balances, self.minted, labels, f"{where} at {t}")


# Decision: TKH-04 (holders are unlabelled positive balances; labelled classes are shares apart; Q excludes them)
def settle(balances: dict[str, float], minted: float, labels: dict[str, str], where: str) -> Holdings:
    """Holdings from raw balances: a balance below −1e−9 × minted is refused, one within it read as 0; sums run in
    address order. `labels` maps an address of the launch's chain to its class."""
    held, everything = 0.0, 0.0
    labelled = dict.fromkeys(CLASSES, 0.0)
    holders: dict[str, float] = {}
    for address in sorted(balances):
        balance = balances[address]
        if balance < -NEGATIVE_TOLERANCE * minted:
            raise LayoutRefused(f"{where}: {address} has balance {balance}, below −1e−9 × minted {minted}: the "
                                "transfers are incomplete")
        if balance <= 0:
            continue
        everything += balance
        if address in labels:
            labelled[labels[address]] += balance
        else:
            holders[address] = balance
            held += balance
    shares = {f"share_{c}": labelled[c] / everything if everything > 0 else 0.0 for c in CLASSES}
    return Holdings(holders, held, shares)


def transfer_rows(transfers: pl.DataFrame) -> list[Transfer]:
    """One launch's transfers as tuples sorted by place: (time, height, index, from_id, to_id, amount)."""
    ordered = transfers.sort("time", "height", "index")
    return list(ordered.select("time", "height", "index", "from_id", "to_id", "amount").iter_rows())


def chain_labels(labels: pl.DataFrame, chain: str) -> dict[str, str]:
    """One chain's labelled addresses to their class."""
    return dict(labels.filter(pl.col("chain") == chain).select("address", "class").iter_rows())


def holdings(market: TokenMarket, chain: str, launch_id: str, t: int, kappa: tuple[int, int] | None = None) -> Holdings:
    """Holdings of a launch at the cell (t, κ) (TKH-04): κ None is a grid cell (time ≤ t), else the (height, index)
    of the launch's chain, so a transfer counts when its place is strictly earlier (TKH-01)."""
    mine = market.transfers.filter((pl.col("chain") == chain) & (pl.col("launch_id") == launch_id))
    cell = None if kappa is None else (chain, *kappa)
    before = [row for row in transfer_rows(mine) if strictly_earlier(row[0], (chain, row[1], row[2]), t, cell)]
    return Ledger(before).at(t, chain_labels(market.labels, chain), f"{chain}:{launch_id}")


def stamp_columns(inputs: pl.DataFrame) -> list[str]:
    """The inputs' names, ascending; refuses missing keys, an input without its four stamps, or an orphan stamp."""
    for column, dtype in INPUT_KEYS.items():
        if inputs.schema.get(column) != dtype:
            raise LayoutRefused(f"input frame's {column} column is {inputs.schema.get(column)}, expected {dtype}")
    others = [c for c in inputs.columns if c not in INPUT_KEYS]
    stamps = {c for c in others if c.endswith(STAMPS)}
    names = sorted(c for c in others if c not in stamps)
    for name in names:
        if not inputs.schema[name].is_numeric():
            raise LayoutRefused(f"input {name!r} is {inputs.schema[name]}, expected a number")
        for suffix in STAMPS:
            if inputs.schema.get(name + suffix) != INT:
                raise LayoutRefused(f"input {name!r} has no Int64 column {name + suffix}")
    orphans = sorted(stamps - {name + suffix for name in names for suffix in STAMPS})
    if orphans:
        raise LayoutRefused(f"stamp column {orphans[0]!r} has no input")
    return names


def refused_cells(inputs: pl.DataFrame, name: str, lookback: int) -> pl.DataFrame:
    """The cells where input `name` breaks TKH-05 or the lookback (TKH-15), sorted by (launch key, t), with a reason;
    a cell breaking both gives the strict-earlier reason (precision 4). A null value is not checked."""
    time, height, index, start = (pl.col(name + suffix) for suffix in STAMPS)
    floor = pl.col("t") - lookback
    shown = [part.cast(pl.String).fill_null("None") for part in (height, index)]  # a null prints as None
    stamp = pl.format("stamp ({}, {}, {}) is not strictly earlier", time, *shown)
    reason = (pl.when(time.is_null()).then(pl.lit("value has no stamp"))
              .when(height.is_null() != index.is_null()).then(pl.lit("stamp height and index are not both null or both set"))
              .when(time > pl.col("t")).then(stamp)
              .when(start < floor).then(pl.format("stamp_from {} is before the lookback {}", start, floor)))
    keyed = inputs.filter(pl.col(name).is_not_null()).with_columns(
        reason.alias("reason"), pl.format("{}:{}", "chain", "launch_id").alias("launch_key"))
    return keyed.filter(pl.col("reason").is_not_null()).sort("launch_key", "t")


# Decision: TKH-05 (every stamp strictly earlier than its grid cell: s ≤ t), TKH-15 (stamp_from within the lookback)
def check_token_stamps(inputs: pl.DataFrame, lookback: int = LOOKBACK) -> None:
    """Refuse the first input (by name) with a cell whose stamp is not strictly earlier, or whose stamp_from is
    before t − L, naming the input and its first cell by (launch key, t): input 'f' refused at cell (solana:L1,
    3600): stamp (3601, 9, 0) is not strictly earlier (and 2 more cells)."""
    for name in stamp_columns(inputs):
        bad = refused_cells(inputs, name, lookback)
        if bad.height:
            first = bad.row(0, named=True)
            more = f" (and {bad.height - 1} more cells)" if bad.height > 1 else ""
            raise StampRefused(f"input {name!r} refused at cell ({first['launch_key']}, {first['t']}): "
                               f"{first['reason']}{more}")
