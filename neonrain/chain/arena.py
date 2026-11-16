"""One launch of Avalanche's bonding-curve launchpad `0x8315f1eb…` as rows of the token harness's frames (TKH-03;
R-055, R-056; `docs/ROADMAP.md` §6 "Avalanche's C-Chain"). Named for Arena Launch, whose published shape it matches;
that name is not read from chain (NR-F-18). Pure: no clock, no network, no polars; the caller builds the frames.
Reading logs is `neonrain.chain.evm`'s; the rows' shape and `Extract` are `neonrain.chain.pump`'s.

Input (`extract_launch`): the token's address; the receipts (`eth_getTransactionReceipt` results) of its create and of
every transaction that holds one of its mints or burns; its Data API token transfer rows; the PoolManager's logs for
its pool id (`eth_getLogs`, any topic 0); the seconds of blocks no transfer row gives (the create's, a pool log's).

Keys. `chain` "avalanche", `time` the block's second, `height` the block number, `index` the log's `logIndex`, so
blocks that share a second are ordered by (block, logIndex) (TKH-01). A curve swap shares its mint's or burn's key;
a pool swap has its Swap log's. Amounts are whole tokens and whole AVAX (18 decimals each; another token's decimals
are refused).

The launchpad's events (layouts read from NR-F-18's raw receipts; what is not read is named):
  * create `0x9d75ceea…`, 12 words: 0 the token id, 8 the creator, 10 the token; 1, 2 (curve parameters), 3 to 7,
    9 and 11 (10^28, the cap) are not read. Its two create methods (`0xa9b3f3e5`, `0x30f51a46`) are not told apart
    here: what differs between them, and whether a launch can have a quote other than AVAX (`dropped_no_quote`,
    R-050's mirror), is the pilot's (R-056 4).
  * buy `0xeb68657f…` and sell `0x7c4bd1ad…`, 9 words: 0 the caller (a router or smart account, never the holder by
    itself), 1 the token id, 2 the tokens in whole units, 3 the AVAX gross in wei, 4 the curve's supply after the
    trade in whole units, 5 a referrer, 6 its fee in wei, 7 not read, 8 the protocol fee in wei.
    The fee convention (pump.py's; R-056 4): `quote_amount` is the AVAX that entered or left the curve. On four
    receipts read offline, a buy's word 3 is what the buyer paid, fees included (fees = 1/81 of it, 1.25% on top of
    the net), and a sell's word 3 is what left the curve before its fee (fee = 1/80 of it; the seller got 98.75%).
    So a buy's quote is word 3 − word 6 − word 8 and a sell's is word 3. The pilot confirms this against each
    transaction's value and the fee transfer to `0x0ab4def8…` (R-056 4); until then it is read from four receipts.
  * migration `0xdcc4fdba…`, 4 words: 0 the token id, 1 the tokens put in the pool (base units), 2 the AVAX (wei);
    3 not read. The pool is the PoolManager's Initialize in the same transaction pairing the token with WAVAX.
A launchpad event with another word count is counted `unknown_layout` and not read.

Swaps. Curve: each trade event of the launch's token id matched, in log order, to the first unused mint (buy) or
burn (sell) in its transaction of exactly its tokens; the holder is the mint's recipient or the burn's source (the
transfer's own party, as pump.py; a router that forwards the tokens holds them for that instant). Pool: a V4 Swap of
the pool id, amounts the event's (NR-F-18: the swapper's), its holder the one address outside `not_holders` whose net
token flow in the transaction has the swap's sign; none or several withholds it (`pool_holder_ambiguous`), and two
swaps of the pool in one transaction are withheld (`pool_multi_swap`): which holder and which amounts in multi-hop
and multi-swap transactions, and the hook's cut (ruling 3: the swapper's net differs from the event's), are the
pilot's (R-056 4); `pool_holder_net_differs` counts swaps kept whose holder's net token flow is not the event's
amount, the measure the pilot reads.

`skipped` (events by reason): withheld swaps (their transfers are kept): trade_event_unmatched, non_positive_quote,
no_block_time, pool_multi_swap, pool_holder_ambiguous, pool_swap_not_a_trade, pool_event_no_venue; transfers counted
but kept: mint_without_event, burn_without_event (a mint or burn outside the migration with no trade event in a
receipt that was read), receipt_missing (its receipt not given), negative_balance (a balance below 0 in base units:
the transfers are incomplete; TKH-04 refuses them); left out: zero_amount, self_transfer, duplicate_row,
foreign_token_transfer; read but not used: unknown_layout, second_migration, migration_without_pool,
migration_not_after_create; notes: supply_chain_break (word 4 does not follow the trades before it: a trade missing,
or a layout the pilot confirms on sells), pool_holder_net_differs, liquidity_add, liquidity_pull, fee_collection
(the pool's ModifyLiquidity after the migration by `neonrain.chain.evm.liquidity_kind`: a negative delta a pull, 0 a
fee collection). Never a real response in a test (CLAUDE.md: market data never enters the repository).
"""
from collections import Counter, defaultdict
from typing import NamedTuple

from neonrain.chain import evm
from neonrain.chain.pump import Extract

CHAIN = "avalanche"
QUOTE_ASSET = "AVAX"
LAUNCHPAD = "0x8315f1eb449dd4b779495c3a0b05e5d194446c6e"
POOL_MANAGER = "0x06380c0e0912312b5150364b9dc4542ba0dbbc85"
POSITION_MANAGER = "0xb74b1f14d2754acfcbbe1a221023a5cf50ab8acd"
PERMIT2 = "0x000000000022d473030f116ddee9f6b43ac78ba3"
RESERVE = "0x568289b3f3ba28042c5fc527b31cd37fa138e131"
WAVAX = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"
CREATE = "0x9d75ceea73ecd0b028445324402292e1672e8569a4baef809067e859e205df03"
BUY = "0xeb68657f670820f65b6385298d56db7b60b219dd3551d3547929aa5025ff2b6a"
SELL = "0x7c4bd1adb75dab36ac07befc2f34e5a9a6d44ceaa2d770c10b568640508048b7"
MIGRATE = "0xdcc4fdba730d4140e09644dcf79f9f343a8b7d60341eb38ef5ef5315f0b513c9"
DUPLICATE = "0xb8b26cb164ca3ed6e34e10a7033252fa64523361f0dfd876faab3329c54efbb6"  # a second copy of Transfer: not one
WORDS = {CREATE: 12, BUY: 9, SELL: 9, MIGRATE: 4}
DECIMALS = 18
UNIT = 10 ** DECIMALS
LABELS = {LAUNCHPAD: "pool", POOL_MANAGER: "pool", RESERVE: "contract", POSITION_MANAGER: "contract",
          PERMIT2: "contract"}


class Create(NamedTuple):
    """A launchpad create: its place, the token id, the creator and the token (lowercase hex)."""
    block: int
    index: int
    tx: str
    token_id: int
    creator: str
    token: str


class Trade(NamedTuple):
    """A launchpad buy or sell: tokens in whole units, AVAX amounts in wei (see the module docstring)."""
    block: int
    index: int
    tx: str
    buy: bool
    caller: str
    token_id: int
    tokens: int
    gross: int
    supply_after: int
    referral_fee: int
    fee: int


class Migration(NamedTuple):
    """A launchpad migration: the token id, the tokens (base units) and AVAX (wei) put in the pool."""
    block: int
    index: int
    tx: str
    token_id: int
    tokens: int
    avax: int


def decode_launchpad(log: evm.Log) -> Create | Trade | Migration | str | None:
    """A launchpad log as its event; "unknown_layout" for a known topic with another word count; None otherwise."""
    if log.address != LAUNCHPAD or not log.topics or log.topics[0] not in WORDS:
        return None
    topic, w = log.topics[0], log.words
    if len(w) != WORDS[topic]:
        return "unknown_layout"
    head = (log.block, log.index, log.tx)
    if topic == CREATE:
        return Create(*head, w[0], evm.word_address(w[8]), evm.word_address(w[10]))
    if topic == MIGRATE:
        return Migration(*head, w[0], w[1], w[2])
    return Trade(*head, topic == BUY, evm.word_address(w[0]), w[1], w[2], w[3], w[4], w[6], w[8])


def trade_quote(trade: Trade) -> int:
    """The AVAX (wei) that entered or left the curve: a buy's gross less its fees, a sell's gross before its fee."""
    return trade.gross - trade.referral_fee - trade.fee if trade.buy else trade.gross


class Inputs(NamedTuple):
    """What one launch is read from, decoded: logs by transaction, the launchpad's events, transfers, block times."""
    logs: dict[str, list[evm.Log]]
    events: list
    transfers: list[evm.Transfer]
    times: dict[int, int]


def read_inputs(token: str, receipts: list[dict], rows: list[dict], times: dict[int, int],
                skipped: Counter) -> Inputs:
    """Decode the receipts and the Data API rows of `token`; ValueError for a token not of 18 decimals."""
    logs: dict[str, list[evm.Log]] = {}
    events: list = []
    for receipt in receipts:
        for log in evm.receipt_logs(receipt):
            logs.setdefault(log.tx, []).append(log)
            found = decode_launchpad(log)
            if found == "unknown_layout" or evm.known_layout_broken(log):
                skipped["unknown_layout"] += 1
            elif found is not None:
                events.append(found)
    transfers = read_transfers(token, rows, skipped)
    known = {t.block: t.time for t in transfers if t.time is not None}
    return Inputs(logs, sorted(events, key=evm.place), transfers, {**known, **times})


def read_transfers(token: str, rows: list[dict], skipped: Counter) -> list[evm.Transfer]:
    """The token's transfers in place order, each place once; a zero amount, a self-transfer and another token's row
    are left out and counted."""
    seen: dict[tuple[int, int], evm.Transfer] = {}
    for row in rows:
        if int(row["erc20Token"].get("decimals", DECIMALS)) != DECIMALS:
            raise ValueError(f"token {token} is not of {DECIMALS} decimals")
        moved = evm.glacier_transfer(row)
        reason = "foreign_token_transfer" if moved.token != token else "zero_amount" if moved.raw == 0 \
            else "self_transfer" if moved.src is not None and moved.src == moved.dst \
            else "duplicate_row" if evm.place(moved) in seen else None
        if reason is not None:
            skipped[reason] += 1
        else:
            seen[evm.place(moved)] = moved
    return sorted(seen.values(), key=evm.place)


def find_pool(logs: list[evm.Log], token: str) -> evm.V4Pool | None:
    """The PoolManager's Initialize in a transaction's logs that pairs `token` with WAVAX."""
    for log in logs:
        found = evm.decode_v4(log) if log.address == POOL_MANAGER else None
        if isinstance(found, evm.V4Pool) and {found.currency0, found.currency1} == {token, WAVAX}:
            return found
    return None


class Launch(NamedTuple):
    """What a launch's rows are read against: the token, its create, its migration and pool (None before one)."""
    token: str
    create: Create
    created: int
    migration: Migration | None
    pool: evm.V4Pool | None
    migrated: int | None


def swap_row(launch: Launch, moved: evm.Transfer | evm.V4Swap, time: int, holder: str, buy: bool, tokens: int,
             quote: int, venue_id: str) -> dict:
    """One swaps row (TKH-03) at the place of `moved`."""
    return {"chain": CHAIN, "launch_id": launch.token, "time": time, "height": moved.block, "index": moved.index,
            "holder_id": holder, "side": "buy" if buy else "sell", "token_amount": tokens / UNIT,
            "quote_amount": quote / UNIT, "venue_id": venue_id}


def curve_swaps(launch: Launch, inputs: Inputs, skipped: Counter) -> list[dict]:
    """The curve's swap rows: each trade of the launch's id paired, in log order, with the first unused mint (buy)
    or burn (sell) of its transaction and exactly its tokens; then every mint or burn left unpaired counted."""
    by_tx: dict[str, list[evm.Transfer]] = defaultdict(list)
    for moved in inputs.transfers:
        by_tx[moved.tx].append(moved)
    used: set[tuple[int, int]] = set()
    rows: list[dict] = []
    venue = f"{LAUNCHPAD}:{launch.create.token_id}"
    for trade in (e for e in inputs.events if isinstance(e, Trade) and e.token_id == launch.create.token_id):
        hit = next((t for t in by_tx[trade.tx] if evm.place(t) not in used and t.raw == trade.tokens * UNIT
                    and (t.src is None if trade.buy else t.dst is None)), None)
        if hit is None:
            skipped["trade_event_unmatched"] += 1
            continue
        used.add(evm.place(hit))
        if trade_quote(trade) <= 0:
            skipped["non_positive_quote"] += 1
            continue
        holder = hit.dst if trade.buy else hit.src
        rows.append(swap_row(launch, hit, hit.time, holder, trade.buy, hit.raw, trade_quote(trade), venue))
    count_unpaired(launch, inputs, used, skipped)
    return rows


def count_unpaired(launch: Launch, inputs: Inputs, used: set[tuple[int, int]], skipped: Counter) -> None:
    """Count each mint or burn that no trade event took, outside the migration's transaction (whose own mints to the
    launchpad and the reserve have none): `receipt_missing` when its receipt was not given."""
    migration_tx = launch.migration.tx if launch.migration else None
    for moved in inputs.transfers:
        if evm.place(moved) in used or moved.tx == migration_tx or None not in (moved.src, moved.dst):
            continue
        if moved.tx not in inputs.logs:
            skipped["receipt_missing"] += 1
        else:
            skipped["mint_without_event" if moved.src is None else "burn_without_event"] += 1


def supply_breaks(trades: list[Trade]) -> int:
    """Trades whose supply-after word does not follow the one before (the first: its own tokens on a buy)."""
    breaks, supply = 0, 0
    for trade in trades:
        supply += trade.tokens if trade.buy else -trade.tokens
        if trade.supply_after != supply:
            breaks += 1
            supply = trade.supply_after
    return breaks


def end_party(moves: list[evm.Transfer], buy: bool, not_holders: frozenset[str]) -> tuple[str, int] | None:
    """The one address outside `not_holders` whose net token flow in the transaction has the swap's sign (in on a
    buy, out on a sell), with its net; None when there is not exactly one."""
    net: Counter = Counter()
    for moved in moves:
        if moved.src is not None:
            net[moved.src] -= moved.raw
        if moved.dst is not None:
            net[moved.dst] += moved.raw
    found = [(a, abs(n)) for a, n in net.items() if a not in not_holders and n != 0 and (n > 0) == buy]
    return found[0] if len(found) == 1 else None


def pool_trade(swap: evm.V4Swap, launch: Launch) -> tuple[bool, int, int] | None:
    """(buy, tokens, AVAX) of a V4 Swap of the launch's pool, from the swapper's side; None unless the two amounts
    move opposite ways."""
    token, quote = (swap.amount0, swap.amount1) if launch.pool.currency0 == launch.token else (swap.amount1, swap.amount0)
    if token == 0 or quote == 0 or (token > 0) == (quote > 0):
        return None
    return token > 0, abs(token), abs(quote)


def pool_swaps(launch: Launch, inputs: Inputs, swaps: list[evm.V4Swap], not_holders: frozenset[str],
               skipped: Counter) -> list[dict]:
    """The pool's swap rows: one V4 Swap of the pool id in a transaction after the migration, its holder the end
    party of the token's transfers there (see the module docstring); the rest withheld and counted."""
    by_tx: dict[str, list[evm.V4Swap]] = defaultdict(list)
    for swap in swaps:
        if swap.pool_id == launch.pool.pool_id:
            by_tx[swap.tx].append(swap)
    moves: dict[str, list[evm.Transfer]] = defaultdict(list)
    for moved in inputs.transfers:
        moves[moved.tx].append(moved)
    rows: list[dict] = []
    for tx, its in by_tx.items():
        reason, row = pool_row(launch, inputs, its, moves[tx], not_holders, skipped)
        if reason is not None:
            skipped[reason] += len(its)
        else:
            rows.append(row)
    return rows


def pool_row(launch: Launch, inputs: Inputs, its: list[evm.V4Swap], moves: list[evm.Transfer],
             not_holders: frozenset[str], skipped: Counter) -> tuple[str | None, dict | None]:
    """(None, the row) for one transaction's pool swaps, else (the reason they are withheld, None)."""
    if len(its) > 1:
        return "pool_multi_swap", None
    swap = its[0]
    if evm.place(swap) <= evm.place(launch.migration):
        return "pool_event_no_venue", None
    trade = pool_trade(swap, launch)
    if trade is None:
        return "pool_swap_not_a_trade", None
    buy, tokens, quote = trade
    holder = end_party(moves, buy, not_holders)
    if holder is None:
        return "pool_holder_ambiguous", None
    if swap.block not in inputs.times:
        return "no_block_time", None
    if holder[1] != tokens:
        skipped["pool_holder_net_differs"] += 1
    return None, swap_row(launch, swap, inputs.times[swap.block], holder[0], buy, tokens, quote, launch.pool.pool_id)


def negative_balances(transfers: list[evm.Transfer]) -> int:
    """Transfers, in place order, after which their source's balance is below 0 in base units (TKH-04)."""
    balance: Counter = Counter()
    count = 0
    for moved in transfers:
        if moved.dst is not None:
            balance[moved.dst] += moved.raw
        if moved.src is not None:
            balance[moved.src] -= moved.raw
            count += balance[moved.src] < 0
    return count


def find_launch(token: str, inputs: Inputs, skipped: Counter) -> Launch:
    """The launch's create, its first migration and its pool; ValueError with no create or no time for its block."""
    create = next((e for e in inputs.events if isinstance(e, Create) and e.token == token), None)
    if create is None:
        raise ValueError(f"no launchpad create of {token} among the receipts")
    if create.block not in inputs.times:
        raise ValueError(f"no time for the create's block {create.block}")
    created = inputs.times[create.block]
    moves = [e for e in inputs.events if isinstance(e, Migration) and e.token_id == create.token_id]
    skipped["second_migration"] += max(len(moves) - 1, 0)
    migration = moves[0] if moves else None
    pool = find_pool(inputs.logs.get(migration.tx, []), token) if migration else None
    migrated = inputs.times.get(migration.block) if migration else None
    reason = None if migration is None else "migration_without_pool" if pool is None \
        else "no_block_time" if migrated is None else "migration_not_after_create" if migrated <= created else None
    if reason is not None:
        skipped[reason] += 1
        pool = None
    return Launch(token, create, created, migration, pool, migrated)


def frames(launch: Launch, contracts: frozenset[str]) -> tuple[list[dict], list[dict], list[dict]]:
    """The launch's launches, venues and labels rows (the launchpad and PoolManager `pool`; the reserve, the
    PositionManager, Permit2 and `contracts` `contract`)."""
    venues = [{"chain": CHAIN, "launch_id": launch.token, "venue_id": f"{LAUNCHPAD}:{launch.create.token_id}",
               "kind": "curve", "order": 0, "start": launch.created, "quote_asset": QUOTE_ASSET}]
    if launch.pool is not None:
        venues.append({"chain": CHAIN, "launch_id": launch.token, "venue_id": launch.pool.pool_id, "kind": "pool",
                       "order": 1, "start": launch.migrated, "quote_asset": QUOTE_ASSET})
    classes = {**{a: "contract" for a in contracts}, **LABELS}
    labels = [{"chain": CHAIN, "address": a, "class": c} for a, c in sorted(classes.items())]
    return [{"chain": CHAIN, "launch_id": launch.token, "created": launch.created}], venues, labels


def extract_launch(token: str, receipts: list[dict], rows: list[dict], pool_logs: list[dict] = (),
                   times: dict[int, int] | None = None, contracts: frozenset[str] = frozenset()) -> Extract:
    """The frames' rows of one launch (see the module docstring); ValueError with no create among the receipts."""
    token, skipped = token.lower(), Counter()
    inputs = read_inputs(token, receipts, rows, times or {}, skipped)
    launch = find_launch(token, inputs, skipped)
    swaps = curve_swaps(launch, inputs, skipped)
    skipped["supply_chain_break"] += supply_breaks(
        [e for e in inputs.events if isinstance(e, Trade) and e.token_id == launch.create.token_id])
    if launch.pool is not None:
        decoded = [evm.decode_v4(evm.rpc_log(row)) for row in pool_logs]
        swaps += pool_swaps(launch, inputs, [d for d in decoded if isinstance(d, evm.V4Swap)],
                            frozenset(LABELS) | contracts, skipped)
        liquidity = [d for d in decoded if isinstance(d, evm.V4Liquidity)]
        skipped.update({f"liquidity_{k}" if k != "fee_collection" else k: n for k, n in
                        evm.liquidity_counts(liquidity, launch.pool.pool_id, evm.place(launch.migration)).items()})
    skipped["negative_balance"] += negative_balances(inputs.transfers)
    transfers = [{"chain": CHAIN, "launch_id": token, "time": t.time, "height": t.block, "index": t.index,
                  "from_id": t.src, "to_id": t.dst, "amount": t.raw / UNIT} for t in inputs.transfers]
    launches, venues, labels = frames(launch, contracts)
    swaps.sort(key=lambda r: (r["height"], r["index"]))
    return Extract(launches, venues, swaps, transfers, labels, {k: n for k, n in skipped.items() if n})
