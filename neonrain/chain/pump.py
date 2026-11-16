"""One pump.fun launch's Helius transactions as rows of the token harness's frames (TODO 10.2, TKH-03).

Input: the rows of Helius `getTransactionsForAddress` for the launch's mint (`transactionDetails: "full"`,
`encoding: "jsonParsed"`, `maxSupportedTransactionVersion: 1`, succeeded only), the create transaction among them.
Output (`Extract`): plain row dicts for `launches` (created only: `end`, `end_kind` and `observed_until` are decided
later), `venues`, `swaps`, `transfers` and `labels`, and `skipped`, a count by reason. Pure: no clock, no network,
no polars; the caller builds the frames. Reading one row is `neonrain.chain.tx`'s.

Keys. `chain` is "solana", `time` the transaction's `blockTime`, `height` its slot, `index` the Helius
`transactionIndex` * 1000 + the place of the event's instruction among all the transaction's instructions
(execution order, top-level then inner), so a key is unique and ordered across launches too (one transaction may
touch two mints); a swap shares its transfer's key. Amounts are whole tokens and whole SOL (raw / 10^decimals). A
transaction whose event sits at instruction place 1000 or later is refused.

Transfers (every change of a balance, TKH-03): the mint's token events as `neonrain.chain.tx.token_ops` reads them
(owners from the pre/post token balances; a mint has `from_id` null, a burn `to_id` null; a move inside one owner and
a zero amount are left out, counted `self_transfer` and `zero_amount`).

Venues. Venue 0 is the bonding curve (account named by the create instruction), from `created`, quote "SOL". If
the launch migrates (a `CreatePool` of PumpSwap for the mint against wrapped SOL, in a transaction that also runs a
pump `Migrate*`), venue 1 is that pool from the migration transaction's time, quote "SOL" (WSOL counts as SOL). The
curve's and the pool's address are labelled `pool`; any other address minted the launch's tokens is labelled
`contract` (R-057 (1), `neonrain.chain.labels`). TKH-03 wants a venue to start strictly after the one before: a
migration in the create's own second gives no pool venue (counted `migration_not_after_create`; its pool trades
`pool_event_no_venue`), their transfers are still written.

Swaps. A transfer of the mint between the venue (the owner of the account) and another holder, matched in order, by
side and raw token amount, to the venue's own trade event in the logs (`Program data:`): pump's TradeEvent for the
curve, PumpSwap's BuyEvent and SellEvent for the pool. Side is the holder's: buy when the venue sends tokens.
`holder_id` is the owner on the other side of the transfer. `quote_amount` is the event's SOL amount, the amount that
moved in the venue's own account, which is exactly what is checked:
  * curve: TradeEvent `sol_amount`. For a buy the fees are paid on top, outside the curve; for a sell the fees are
    taken out of what the seller receives, so `sol_amount` is the SOL that left the curve. Fees are therefore
    excluded in both. Checked: the events' `real_sol_reserves` chain (each equals the one before plus or minus its
    `sol_amount`; a launch's first starts at its own amount) and, when the curve existed before the transaction,
    the curve's lamport delta equals the signed sum (it may be more: a rent top-up, a note, never less).
  * pool: BuyEvent `quote_amount_in_with_lp_fee` (the pool's WSOL delta: the liquidity fee stays in the pool,
    protocol and creator fees go to others) and SellEvent `quote_amount_out_without_lp_fee` (what the pool paid
    out, the protocol and creator fees included). Checked: the `pool_quote_token_reserves` chain, the first equal to
    the pool's WSOL balance before, and the signed sum equal to the delta of the pool's WSOL accounts.
A lamport or balance delta cannot split two trades of one venue in one transaction; the events do, and the checks
above must then hold for the transaction as a whole. A check that fails refuses that venue's swaps in that
transaction (never a guess): its transfers are still written, so the balances stay complete, and the reason is
counted. A transfer of the mint to or from a venue with no event (the migration's own moves, a liquidity deposit,
tokens sent to the curve) is a transfer only and is counted `venue_transfer_without_trade` unless it is in the
migration transaction.

`skipped` reasons (a count of transactions per reason): failed_tx, no_block_time, no_transaction_index,
too_many_events (these leave the transaction out whole); unresolved_token_account, no_decimals, self_transfer,
zero_amount, owner_change, bad_event (an event too short to read); venue_transfer_without_trade,
trade_event_unmatched, buy_and_burn_trade (a pool trade whose tokens are burned: the burn is a transfer, there is no
holder for a swap), foreign_pool_event, pool_event_no_venue, curve_chain_mismatch, curve_lamport_mismatch,
curve_not_in_tx, pool_chain_mismatch, pool_balance_mismatch, non_positive_quote (these withhold swaps, not
transfers); migration_not_after_create, second_migration; and curve_extra_lamports, a note: the swaps are kept.

Decision: TODO 10.2 (the brief: owners from token balances, the exact SOL from the venue's event, a counted refusal
over a guess). Never a real transaction in a test (CLAUDE.md: market data never enters the repository).
"""
import hashlib
from collections import Counter
from typing import Any, NamedTuple

from neonrain.chain.labels import mint_labels
from neonrain.chain.tx import Accounts, Event, Op, account_keys, b58decode, decode_events, instructions, logs, token_ops

CHAIN = "solana"
PUMP = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
PUMPSWAP = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
MINT_AUTHORITY = "TSLvdd1pWpHVjahSpsvCXUbgwsL3JAcvokwaKt1eokM"
WSOL = "So11111111111111111111111111111111111111112"
QUOTE_ASSET = "SOL"
CREATE_LOGS = ("Program log: Instruction: CreateV2", "Program log: Instruction: Create")
CREATE_POOL = hashlib.sha256(b"global:create_pool").digest()[:8]
MAX_EVENTS = 1000
SOL_DECIMALS = 9


class Create(NamedTuple):
    """A pump.fun create: the mint and the bonding curve's account."""
    mint: str
    curve: str


class Launch(NamedTuple):
    """What the rows of one launch are read against: its mint, curve, pool (None before a migration) and a pool that
    cannot be a venue (a migration in the create's own second)."""
    mint: str
    curve: str
    pool: str | None
    unusable: str | None


class Extract(NamedTuple):
    """Rows of the token harness's frames, as dicts keyed by TKH-03's columns, and the counted skips."""
    launches: list[dict]
    venues: list[dict]
    swaps: list[dict]
    transfers: list[dict]
    labels: list[dict]
    skipped: dict[str, int]


def find_create(row: dict) -> Create | None:
    """The launch a transaction creates, else None: the log line `Instruction: CreateV2` (older `Create`) and a pump
    instruction naming the mint authority second; its first account is the mint, its third the bonding curve."""
    if not any(line in CREATE_LOGS for line in logs(row)):
        return None
    for ins in instructions(row):
        accounts = ins.get("accounts") or []
        if ins.get("programId") == PUMP and len(accounts) > 2 and accounts[1] == MINT_AUTHORITY:
            return Create(accounts[0], accounts[2])
    return None


def find_migration(row: dict, mint: str) -> str | None:
    """The PumpSwap pool this transaction creates for `mint` against wrapped SOL, when it also runs a pump `Migrate*`."""
    if not any(line.startswith("Program log: Instruction: Migrate") for line in logs(row)):
        return None
    for ins in instructions(row):
        accounts = ins.get("accounts") or []
        if ins.get("programId") == PUMPSWAP and len(accounts) > 4 and accounts[3] == mint and accounts[4] == WSOL:
            try:
                data = b58decode(ins.get("data") or "")
            except ValueError:
                continue
            if data[:8] == CREATE_POOL:
                return accounts[0]
    return None


def match(candidates: list[Op], events: list[Event], venue: str) -> tuple[list[tuple[Op, Event]], list[Event], int]:
    """Pair each event, in order, with the first unused candidate transfer of its side and raw token amount; the
    pairs, the events left unpaired and the number of candidates left unpaired."""
    used: set[int] = set()
    pairs: list[tuple[Op, Event]] = []
    unmatched: list[Event] = []
    for event in events:
        for op in candidates:
            if op.pos in used or op.raw != event.tokens or (op.from_owner == venue) != event.buy:
                continue
            used.add(op.pos)
            pairs.append((op, event))
            break
        else:
            unmatched.append(event)
    return pairs, unmatched, len(candidates) - len(used)


def signed(pairs: list[tuple[Op, Event]]) -> list[int]:
    """Each paired event's raw quote amount, plus for a buy and minus for a sell."""
    return [(e.quote if e.buy else -e.quote) for _, e in pairs]


def curve_check(pairs: list[tuple[Op, Event]], keys: list[str], row: dict, curve: str, notes: Counter) -> str | None:
    """None when the curve's events hold together and with its lamports, else the reason (see the module docstring).
    The curve may gain lamports beyond the trades (an ExtendAccount top-up of its rent: counted `curve_extra_lamports`),
    never fewer."""
    delta = signed(pairs)
    reserves = [e.reserve for _, e in pairs]
    if any(reserves[k] != reserves[k - 1] + delta[k] for k in range(1, len(pairs))):
        return "curve_chain_mismatch"
    if curve not in keys:
        return "curve_not_in_tx"
    index = keys.index(curve)
    before, after = row["meta"]["preBalances"][index], row["meta"]["postBalances"][index]
    if before == 0:  # created here: the first trade starts the real reserves from nothing
        return None if reserves[0] == delta[0] else "curve_chain_mismatch"
    extra = after - before - sum(delta)
    if extra > 0:
        notes["curve_extra_lamports"] += 1
    return None if extra >= 0 else "curve_lamport_mismatch"


def pool_check(pairs: list[tuple[Op, Event]], acc: Accounts, pool: str) -> str | None:
    """None when the pool's events hold together and with its WSOL accounts, else the reason."""
    delta = signed(pairs)
    reserves = [e.reserve for _, e in pairs]
    if any(reserves[k] != reserves[k - 1] + delta[k - 1] for k in range(1, len(pairs))):
        return "pool_chain_mismatch"
    before, change = acc.delta(pool, WSOL)
    return None if reserves[0] == before and change == sum(delta) else "pool_balance_mismatch"


def extract_launch(rows: list[dict]) -> Extract:
    """The frames' rows of the one launch whose create transaction is among `rows` (Helius rows, any order);
    ValueError when none is. See the module docstring for what each row means and each skip."""
    stream = LaunchStream()
    stream.feed(sorted(rows, key=lambda r: (r["slot"], r.get("transactionIndex") or 0)))
    return stream.result()


class LaunchStream:
    """`extract_launch` fed a page at a time, so a launch of a hundred thousand transactions is never held whole: rows
    arrive in place order (slot, then transactionIndex; ValueError when one goes back), and each is read and dropped.
    Rows before the create are held until it comes; the pool is a venue from its migration on, which is the same
    reading as the whole list's, since no swap on a pool precedes the transaction that makes it."""

    def __init__(self) -> None:
        self.skipped: Counter = Counter()
        self.waiting: list[dict] = []
        self.last: tuple[int, int] | None = None
        self.mint = self.curve = self.pool = self.unusable = None
        self.created: int | None = None
        self.migrated: int | None = None
        self.swaps: list[dict] = []
        self.transfers: list[dict] = []

    def feed(self, rows: list[dict]) -> None:
        """Read the next rows, in place order."""
        for row in rows:
            place = (row["slot"], row.get("transactionIndex") or 0)
            if self.last is not None and place < self.last:
                raise ValueError(f"rows out of place order at slot {row['slot']}")
            self.last = place
            if self.mint is None:
                self.wait_for_create(row)
            else:
                self.read(row)

    def wait_for_create(self, row: dict) -> None:
        """Hold rows until the create; at it, read the held rows and the create."""
        found = find_create(row) if row.get("blockTime") is not None else None
        self.waiting.append(row)
        if found is None:
            return
        (self.mint, self.curve), self.created = found, row["blockTime"]
        held, self.waiting = self.waiting, []
        for earlier in held:
            self.read(earlier)

    def read(self, row: dict) -> None:
        """One row: a migration first (the first after the create second is the pool; one in the create second gives no
        venue, its pool kept so its trades are told apart; a later one is counted `second_migration`), then its swaps
        and transfers."""
        found = find_migration(row, self.mint) if row["meta"].get("err") is None and row.get("blockTime") else None
        if found is not None:
            if self.pool is not None or self.unusable is not None:
                self.skipped["second_migration"] += 1
            elif row["blockTime"] > self.created:
                self.pool, self.migrated = found, row["blockTime"]
            else:
                self.skipped["migration_not_after_create"] += 1
                self.unusable = found
        one = transaction_rows(row, Launch(self.mint, self.curve, self.pool, self.unusable), self.skipped)
        if one is not None:
            self.swaps += one[0]
            self.transfers += one[1]

    def result(self) -> Extract:
        """The launch's frames' rows; ValueError when no create came."""
        if self.mint is None:
            raise ValueError("no pump.fun create transaction among the rows")
        venues = [{"chain": CHAIN, "launch_id": self.mint, "venue_id": self.curve, "kind": "curve", "order": 0,
                   "start": self.created, "quote_asset": QUOTE_ASSET}]
        labels = [{"chain": CHAIN, "address": self.curve, "class": "pool"}]
        if self.pool is not None:
            venues.append({"chain": CHAIN, "launch_id": self.mint, "venue_id": self.pool, "kind": "pool", "order": 1,
                           "start": self.migrated, "quote_asset": QUOTE_ASSET})
            labels.append({"chain": CHAIN, "address": self.pool, "class": "pool"})
        named = {label["address"] for label in labels}
        labels += [label for label in mint_labels(self.transfers, venues) if label["address"] not in named]
        launches = [{"chain": CHAIN, "launch_id": self.mint, "created": self.created}]
        return Extract(launches, venues, self.swaps, self.transfers, labels, dict(self.skipped))


def left_out(row: dict) -> str | None:
    """The reason a transaction is left out whole (failed, no time, no index), else None."""
    if row["meta"].get("err") is not None:
        return "failed_tx"
    if row.get("blockTime") is None:
        return "no_block_time"
    return "no_transaction_index" if row.get("transactionIndex") is None else None


def venue_swaps(row: dict, ops: list[Op], events: list[Event], launch: Launch, kind: str, notes: Counter) -> list[dict]:
    """The swap rows of one venue ("curve" or "pool") in one transaction: its events paired with its transfers and
    the pair checked; a refusal is counted in `notes` and gives no rows."""
    address = launch.curve if kind == "curve" else launch.pool
    own = [e for e in events if e.venue == kind and e.key == (launch.mint if kind == "curve" else address)]
    candidates = [op for op in ops if op.from_owner and op.to_owner and address in (op.from_owner, op.to_owner)]
    pairs, unmatched, loose = match(candidates, own, address)
    for event in unmatched:  # a buy that burns what it buys has no holder to be a swap's
        burned = any(op.to_owner is None and op.from_owner == address and op.raw == event.tokens for op in ops)
        notes["buy_and_burn_trade" if burned else "trade_event_unmatched"] += 1
    if loose and find_migration(row, launch.mint) is None:
        notes["venue_transfer_without_trade"] += 1
    if not pairs:
        return []
    refusal = curve_check(pairs, account_keys(row), row, address, notes) if kind == "curve" \
        else pool_check(pairs, Accounts(row), address)
    if refusal is None and any(e.quote <= 0 for _, e in pairs):
        refusal = "non_positive_quote"
    if refusal is not None:
        notes[refusal] += 1
        return []
    base = {"chain": CHAIN, "launch_id": launch.mint, "time": row["blockTime"], "height": row["slot"]}
    return [{**base, "index": row["transactionIndex"] * 1000 + op.pos,
             "holder_id": op.to_owner if op.from_owner == address else op.from_owner,
             "side": "buy" if event.buy else "sell", "token_amount": op.amount,
             "quote_amount": event.quote / 10 ** SOL_DECIMALS, "venue_id": address} for op, event in pairs]


def transaction_rows(row: dict, launch: Launch, skipped: Counter) -> tuple[list[dict], list[dict]] | None:
    """The swap and transfer rows of one transaction, None when it is left out whole (see `left_out`)."""
    reason = left_out(row)
    if reason is not None:
        skipped[reason] += 1
        return None
    notes: Counter = Counter()
    ops = token_ops(row, launch.mint, notes)
    if any(op.pos >= MAX_EVENTS for op in ops):
        skipped["too_many_events"] += 1
        return None
    events = decode_events(row, notes)
    base = {"chain": CHAIN, "launch_id": launch.mint, "time": row["blockTime"], "height": row["slot"]}
    transfers = [{**base, "index": row["transactionIndex"] * 1000 + op.pos, "from_id": op.from_owner,
                  "to_id": op.to_owner, "amount": op.amount} for op in ops]
    swaps = venue_swaps(row, ops, events, launch, "curve", notes)
    if launch.pool is not None:
        swaps += venue_swaps(row, ops, events, launch, "pool", notes)
    if any(e.venue == "pool" and e.key == launch.unusable for e in events):
        notes["pool_event_no_venue"] += 1
    if any(e.venue == "pool" and e.key not in (launch.pool, launch.unusable) for e in events):
        notes["foreign_pool_event"] += 1
    skipped.update({reason: 1 for reason in notes})
    return swaps, transfers


def merge(parts: list[Extract]) -> Extract:
    """Several launches' extracts as one: rows joined in order, an address labelled once, the skips added."""
    seen: set[str] = set()
    labels: list[dict] = []
    skipped: Counter = Counter()
    for part in parts:
        skipped.update(part.skipped)
        for label in part.labels:
            if label["address"] not in seen:
                seen.add(label["address"])
                labels.append(label)

    def join(name: str) -> list[dict]:
        rows: list[Any] = []
        for part in parts:
            rows += getattr(part, name)
        return rows

    return Extract(join("launches"), join("venues"), join("swaps"), join("transfers"), labels, dict(skipped))
