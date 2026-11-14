"""Position and cost basis of each raw address in one launch (TODO 10.3), from the token harness's swaps and transfers.

Reads the frames of docs/TOKENHARNESS.md (TKH-01, TKH-03, TKH-04) and the `labels` frame. Amounts are in quote units
(SOL on Solana); USD is not used. Pure functions of their arguments: no clock (MOD-05), no network.

The rules (proposed by the coordinator, 2026-11-13; ruled by the ruling tier under Ghost's delegation, R-052 A, which
Ghost may overrule; held by `test/test_actors_costbasis.py`):

- A launch's events are processed in place order: time, then height, then index (TKH-01). A swap comes before a
  transfer of the same key (choice 5). A swap carries the price, so a transfer that is the token leg of a swap (same
  launch, same key, the swap's holder on one side, whatever the other side; TKH-03) is not processed again. A
  transfer from an address to itself changes nothing and gives no row.
- Two pools per holder. **Known basis**: tokens with a cost. **Unknown basis**: tokens whose cost is unknown.
  A buy adds `token_amount` to known and `quote_amount` to known cost. An incoming plain transfer (`from_id` not null)
  and a mint to a holder (`from_id` null) add to unknown.
- A sell, an outgoing plain transfer and a burn (`to_id` null) remove tokens from known and unknown in proportion to
  their sizes just before (choice 1; with one pool empty, all from the other, exactly); a transfer to a labelled
  address leaves the position like any other (choice 4, TKH-04). Known cost falls by avg_cost times the known part
  (average-cost method). `avg_cost` is known cost over known tokens: it describes the known part only, never the
  unknown-basis tokens, and is null with no known tokens. A sell's realized PnL is counted on its known part only:
  `proceeds_known - avg_cost * known_part`, the proceeds split pro rata by tokens; every other proceed, the unknown
  part's and the oversold excess's (choice 3 as overruled), goes to `proceeds_unknown_basis`, so a sell's proceeds
  are fully accounted for.
- A removal of more than is held is not refused (choice 2): the excess is added to `oversold` (the share the route
  could not return, F-17, R-045 (c)) when it exceeds the tolerance of TKH-04 (1e-9 times the launch's mints strictly
  earlier than the event, Precision 3; 0 with none; below it the excess is rounding and is not counted), and the
  position is floored at 0.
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
        """Take `tokens` out of both pools pro rata; a sell books the known part's PnL and every other proceed
        (the unknown part's and the oversold excess's) to `proceeds_unknown` (R-052 A)."""
        held = self.known + self.unknown
        taken = max(min(tokens, held), 0.0)
        if tokens - held > tolerance:
            self.oversold += tokens - held
        if taken >= held:
            known_part = self.known
        elif self.unknown == 0:
            known_part = taken  # exact: taken x known / held need not round-trip (R-052 A, defect 1)
        elif self.known == 0:
            known_part = 0.0
        else:
            known_part = taken * self.known / held
        unknown_part = taken - known_part
        avg = self.cost / self.known if self.known > 0 else 0.0
        if sold and tokens > 0:
            proceeds_known = proceeds * (known_part / tokens)
            self.realized += proceeds_known - avg * known_part
            self.proceeds_unknown += proceeds - proceeds_known
        if taken <= 0:
            return
        if taken >= held:
            self.known = self.unknown = self.cost = 0.0
            return
        self.known -= known_part
        self.unknown -= unknown_part
        self.cost -= avg * known_part
        if self.known <= 0:
            self.known = self.cost = 0.0
        if self.unknown <= 0:
            self.unknown = 0.0


def row(chain: str, launch: str, holder: str, place: tuple[int, int, int], state: Holder) -> tuple:
    """The output row of `state` just after the event at `place`; avg_cost is null with no known tokens."""
    avg = state.cost / state.known if state.known > 0 else None
    return (chain, launch, holder, *place, state.known, state.unknown, state.cost, avg, state.realized,
            state.proceeds_unknown, state.oversold)


def ordered_events(swaps: pl.DataFrame, transfers: pl.DataFrame, labels: pl.DataFrame) -> list[tuple]:
    """The events in place order per launch: (chain, launch, time, height, index, kind, payload), kind 0 a swap
    (who, side, tokens, quote) and 1 a transfer (from, to, amount); a swap's token leg is left out."""
    swap_holder = {(c, ln, t, h, i): who for c, ln, t, h, i, who in
                   swaps.select("chain", "launch_id", "time", "height", "index", "holder_id").iter_rows()}
    events = []
    for c, ln, t, h, i, who, side, tok, quote in swaps.select(
            "chain", "launch_id", "time", "height", "index", "holder_id", "side", "token_amount",
            "quote_amount").iter_rows():
        events.append((c, ln, t, h, i, 0, (who, side, tok, quote)))
    for c, ln, t, h, i, src, dst, amount in transfers.select(
            "chain", "launch_id", "time", "height", "index", "from_id", "to_id", "amount").iter_rows():
        who = swap_holder.get((c, ln, t, h, i))
        if who is not None and who in (src, dst):
            continue  # the token leg of a swap (TKH-03): the swap carries the price
        events.append((c, ln, t, h, i, 1, (src, dst, amount)))
    return sorted(events, key=lambda e: e[:6])


def positions(swaps: pl.DataFrame, transfers: pl.DataFrame, labels: pl.DataFrame) -> pl.DataFrame:
    """One row per event per affected holder, the state just after the event: the columns of COLUMNS, namely chain,
    launch_id, holder_id, time, height, index, known_qty, unknown_qty, known_cost, avg_cost, realized_pnl,
    proceeds_unknown_basis, oversold (the last three cumulative). Rows are in place order per launch."""
    labelled = set(labels.select("chain", "address").iter_rows())
    minted: dict[tuple[str, str], float] = {}  # running: the mints strictly earlier than the event (TKH-04)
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
        if src is None:
            minted[(c, ln)] = minted.get((c, ln), 0.0) + amount  # counts from the next event on
        if src is not None and src == dst:
            continue  # a self-transfer changes nothing (R-052 A, defect 4)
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
