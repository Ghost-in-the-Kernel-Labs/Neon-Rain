"""Position and cost basis of each raw address in one launch (TODO 10.3), from the token harness's swaps and transfers.

Reads the frames of docs/TOKENHARNESS.md (TKH-01, TKH-03, TKH-04) and the `labels` frame. Amounts are in quote units
(SOL on Solana); USD is not used. Pure functions of their arguments: no clock (MOD-05), no network.

The rules (proposed by the coordinator, 2026-11-13, awaiting Ghost with the module; held by `test/test_actors_costbasis.py`):

- A launch's events are processed in place order: time, then height, then index (TKH-01). A swap comes before a
  transfer of the same key. A swap carries the price, so a transfer that is the token leg of a swap (same launch,
  same key, the swap's holder on one side, a `pool`-labelled address on the other) is not processed again.
- Two pools per holder. **Known basis**: tokens with a cost. **Unknown basis**: tokens whose cost is unknown.
  A buy adds `token_amount` to known and `quote_amount` to known cost. An incoming plain transfer (`from_id` not null)
  and a mint to a holder (`from_id` null) add to unknown.
- A sell, an outgoing plain transfer (a transfer to a labelled address included) and a burn (`to_id` null) remove
  tokens from known and unknown in proportion to their sizes just before; known cost falls by avg_cost times the
  known part (average-cost method). A sell's realized PnL is counted on its known part only:
  `proceeds_known - avg_cost * known_part`, the proceeds split pro rata by tokens; the unknown part's proceeds are
  added apart to `proceeds_unknown_basis`.
- A removal of more than is held is not refused: the excess is added to `oversold` (the share the route could not
  return, F-17, R-045 (c)) when it exceeds the tolerance of TKH-04 (1e-9 times the launch's total minted; below it
  the excess is rounding and is dropped), and the position is floored at 0. The excess earns no proceeds.
- Labelled addresses (any class) are not positions: they are skipped as holders; an event of theirs gives no row.

`positions` gives one row per event per affected holder (the state just after the event), `position_at` the state of
every holder at a grid cell (TKH-01: the last event with time <= t), `unknown_basis_share` the share of held tokens
whose cost is unknown.
"""
import math

import polars as pl

NEGATIVE_TOLERANCE = 1e-9  # TKH-04: a balance below -1e-9 x total minted is the route's incompleteness
COLUMNS = {"chain": pl.String, "launch_id": pl.String, "holder_id": pl.String, "time": pl.Int64, "height": pl.Int64,
           "index": pl.Int64, "known_qty": pl.Float64, "unknown_qty": pl.Float64, "known_cost": pl.Float64,
           "avg_cost": pl.Float64, "realized_pnl": pl.Float64, "proceeds_unknown_basis": pl.Float64,
           "oversold": pl.Float64}
HOLDER = ["chain", "launch_id", "holder_id"]
PLACE = ["time", "height", "index"]


class Holder:
    """One address's running state in one launch."""

    def __init__(self) -> None:
        self.known = 0.0
        self.unknown = 0.0
        self.cost = 0.0
        self.realized = 0.0
        self.proceeds_unknown = 0.0
        self.oversold = 0.0

    def buy(self, tokens: float, quote: float) -> None:
        self.known += tokens
        self.cost += quote

    def receive(self, tokens: float) -> None:
        self.unknown += tokens

    def remove(self, tokens: float, tolerance: float, proceeds: float = 0.0, sold: bool = False) -> None:
        """Take `tokens` out of both pools pro rata; a sell also books its PnL and proceeds (known part only)."""
        held = self.known + self.unknown
        taken = min(tokens, held)
        if tokens - held > tolerance:
            self.oversold += tokens - held
        if taken <= 0:
            return
        known_part = self.known if taken >= held else taken * self.known / held
        unknown_part = taken - known_part
        avg = self.cost / self.known if self.known > 0 else 0.0
        if sold:
            self.realized += proceeds * known_part / tokens - avg * known_part
            self.proceeds_unknown += proceeds * unknown_part / tokens
        if taken >= held:
            self.known = self.unknown = self.cost = 0.0
            return
        self.known -= known_part
        self.unknown -= unknown_part
        self.cost -= avg * known_part
        if self.known <= 0:
            self.known = self.cost = 0.0


def row(chain: str, launch: str, holder: str, place: tuple[int, int, int], state: Holder) -> tuple:
    """The output row of `state` just after the event at `place`; avg_cost is null with no known tokens."""
    avg = state.cost / state.known if state.known > 0 else None
    return (chain, launch, holder, *place, state.known, state.unknown, state.cost, avg, state.realized,
            state.proceeds_unknown, state.oversold)


def ordered_events(swaps: pl.DataFrame, transfers: pl.DataFrame, labels: pl.DataFrame) -> list[tuple]:
    """The events in place order per launch: (chain, launch, time, height, index, kind, payload), kind 0 a swap
    (who, side, tokens, quote) and 1 a transfer (from, to, amount); a swap's token leg is left out."""
    pools = set(labels.filter(pl.col("class") == "pool").select("chain", "address").iter_rows())
    swap_holder = {(c, ln, h, i): who for c, ln, h, i, who in
                   swaps.select("chain", "launch_id", "height", "index", "holder_id").iter_rows()}
    events = []
    for c, ln, t, h, i, who, side, tok, quote in swaps.select(
            "chain", "launch_id", "time", "height", "index", "holder_id", "side", "token_amount",
            "quote_amount").iter_rows():
        events.append((c, ln, t, h, i, 0, (who, side, tok, quote)))
    for c, ln, t, h, i, src, dst, amount in transfers.select(
            "chain", "launch_id", "time", "height", "index", "from_id", "to_id", "amount").iter_rows():
        who = swap_holder.get((c, ln, h, i))
        if who is not None and ((src == who and (c, dst) in pools) or (dst == who and (c, src) in pools)):
            continue  # the token leg of a swap: the swap carries the price
        events.append((c, ln, t, h, i, 1, (src, dst, amount)))
    return sorted(events, key=lambda e: e[:6])


def positions(swaps: pl.DataFrame, transfers: pl.DataFrame, labels: pl.DataFrame) -> pl.DataFrame:
    """One row per event per affected holder, the state just after the event: the columns of COLUMNS, namely chain,
    launch_id, holder_id, time, height, index, known_qty, unknown_qty, known_cost, avg_cost, realized_pnl,
    proceeds_unknown_basis, oversold (the last three cumulative). Rows are in place order per launch."""
    labelled = set(labels.select("chain", "address").iter_rows())
    mints = transfers.filter(pl.col("from_id").is_null()).group_by("chain", "launch_id").agg(pl.col("amount").sum())
    minted = {(c, ln): total for c, ln, total in mints.iter_rows()}
    states: dict[tuple[str, str, str], Holder] = {}
    out = []
    for c, ln, t, h, i, kind, data in ordered_events(swaps, transfers, labels):
        tolerance = NEGATIVE_TOLERANCE * minted.get((c, ln), 0.0)
        if kind == 0:
            who, side, tok, quote = data
            if (c, who) not in labelled:
                state = states.setdefault((c, ln, who), Holder())
                state.buy(tok, quote) if side == "buy" else state.remove(tok, tolerance, proceeds=quote, sold=True)
                out.append(row(c, ln, who, (t, h, i), state))
            continue
        src, dst, amount = data
        if src is not None and (c, src) not in labelled:
            state = states.setdefault((c, ln, src), Holder())
            state.remove(amount, tolerance)
            out.append(row(c, ln, src, (t, h, i), state))
        if dst is not None and (c, dst) not in labelled:
            state = states.setdefault((c, ln, dst), Holder())
            state.receive(amount)
            out.append(row(c, ln, dst, (t, h, i), state))
    return pl.DataFrame(out, schema=COLUMNS, orient="row")


def position_at(frame: pl.DataFrame, t: int) -> pl.DataFrame:
    """The state of every holder at the grid cell of second t: its row after its last event with time <= t (TKH-01).
    A holder with no event by t is absent. Sorted by chain, launch_id, holder_id."""
    last = frame.filter(pl.col("time") <= t).sort([*HOLDER, *PLACE]).group_by(HOLDER, maintain_order=True).last()
    return last.sort(HOLDER).select(frame.columns)


def unknown_basis_share(frame_at_t: pl.DataFrame) -> float:
    """Unknown tokens over all held tokens, summed over the holders of `frame_at_t` (the result of `position_at`);
    NaN when nothing is held, since the share is then undefined."""
    unknown = float(frame_at_t["unknown_qty"].sum())
    total = unknown + float(frame_at_t["known_qty"].sum())
    return unknown / total if total > 0 else math.nan
