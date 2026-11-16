"""The V4 pool's swaps of one launch of Avalanche's launchpad (`neonrain.chain.arena`'s venue 1), offline: each
PoolManager Swap of the launch's pool id as a swaps row, its holder settled from the token's own transfers (R-056 3
and 4; NR-F-19). Pure: no clock, no network. It takes `arena`'s Launch and Inputs (imported for their types only), the
row maker and the hook's constants from the caller, so it imports nothing of `arena` at run time (no cycle).

A swap's amounts are the event's: the pool's side seen by the swapper (positive: what the swapper receives), so the
price is the pool's. The holder is the one address outside `not_holders` whose net token flow in the transaction has
the swap's sign (in on a buy, out on a sell), after the hook's cut is taken out: the pilot read the hook
(`0xe32a5d78…`, flags 13, 6, 2) cutting 0.45% of the swap's output currency (the token on a buy, WAVAX on a sell),
logged by the hook as `HOOK_CUT` (topics: the pool id, the swap's sender; words: the cut in currency0 and currency1)
after the Swap, then paid by the PoolManager to the launch's creator (0.20%), the protocol (0.25%, or 0.225% and
0.025% to a referrer) before the swapper's own take. So on a buy, the PoolManager's token transfers after the hook's
event, in log order, whose amounts add up to its cut are the cut's and not the holder's; when none add up to it the
swap is counted `pool_hook_cut_unmatched` and settled without them (most then withheld as ambiguous). Two swaps of the
pool in one transaction are withheld (`pool_multi_swap`; none in the pilot's 608). `pool_holder_net_differs` counts
kept swaps whose holder's net is not the event's tokens less the cut (a router's own fee taken in tokens, as read in
the pilot).
"""
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import TYPE_CHECKING

from neonrain.chain import evm

if TYPE_CHECKING:  # the types only: arena imports this module at run time
    from neonrain.chain.arena import Inputs, Launch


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


def pool_trade(swap: evm.V4Swap, launch: "Launch") -> tuple[bool, int, int] | None:
    """(buy, tokens, AVAX) of a V4 Swap of the launch's pool, from the swapper's side; None unless the two amounts
    move opposite ways."""
    token, quote = (swap.amount0, swap.amount1) if launch.pool.currency0 == launch.token else (swap.amount1, swap.amount0)
    if token == 0 or quote == 0 or (token > 0) == (quote > 0):
        return None
    return token > 0, abs(token), abs(quote)


def hook_cut(logs: list[evm.Log], swap: evm.V4Swap, hook: str, topic: str) -> tuple[evm.Log, int, int] | None:
    """The hook's first cut event of the swap's pool after the swap in its transaction: (the log, the cut in
    currency0, in currency1); None when there is none."""
    for log in logs:
        if log.address == hook and len(log.topics) == 3 and log.topics[0] == topic and len(log.words) == 2 \
                and log.topics[1] == swap.pool_id and evm.place(log) > evm.place(swap):
            return log, log.words[0], log.words[1]
    return None


def cut_moves(moves: list[evm.Transfer], after: tuple[int, int], cut: int,
              pool_manager: str) -> set[tuple[int, int]] | None:
    """The places of the PoolManager's token transfers after `after`, in log order, whose amounts add up to `cut`;
    None when they never do."""
    total, places = 0, set()
    for moved in sorted(moves, key=evm.place):
        if evm.place(moved) <= after or moved.src != pool_manager:
            continue
        total += moved.raw
        places.add(evm.place(moved))
        if total >= cut:
            return places if total == cut else None
    return None


def pool_swaps(launch: "Launch", inputs: "Inputs", swaps: list[evm.V4Swap], not_holders: frozenset[str], skipped: Counter,
               row: Callable, hook: tuple[str, str, str]) -> list[dict]:
    """The pool's swap rows: one V4 Swap of the pool id in a transaction after the migration, its holder the end
    party of the token's transfers there (see the module docstring); the rest withheld and counted. `hook` is (the
    hook's address, its cut topic, the PoolManager)."""
    by_tx: dict[str, list[evm.V4Swap]] = defaultdict(list)
    for swap in swaps:
        if swap.pool_id == launch.pool.pool_id:
            by_tx[swap.tx].append(swap)
    moves: dict[str, list[evm.Transfer]] = defaultdict(list)
    for moved in inputs.transfers:
        moves[moved.tx].append(moved)
    rows: list[dict] = []
    for tx, its in by_tx.items():
        reason, made = pool_row(launch, inputs, its, moves[tx], not_holders, skipped, row, hook)
        if reason is not None:
            skipped[reason] += len(its)
        else:
            rows.append(made)
    return rows


def pool_row(launch: "Launch", inputs: "Inputs", its: list[evm.V4Swap], moves: list[evm.Transfer], not_holders: frozenset[str],
             skipped: Counter, row: Callable, hook: tuple[str, str, str]) -> tuple[str | None, dict | None]:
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
    found = hook_cut(inputs.logs.get(swap.tx, []), swap, hook[0], hook[1])
    cut = 0
    if found is not None:
        cut = found[1] if launch.pool.currency0 == launch.token else found[2]
    if buy and cut:
        places = cut_moves(moves, evm.place(found[0]), cut, hook[2])
        if places is None:
            skipped["pool_hook_cut_unmatched"] += 1
            cut = 0
        else:
            moves = [m for m in moves if evm.place(m) not in places]
    holder = end_party(moves, buy, not_holders)
    if holder is None:
        return "pool_holder_ambiguous", None
    if swap.block not in inputs.times:
        return "no_block_time", None
    if holder[1] != (tokens - cut if buy else tokens):
        skipped["pool_holder_net_differs"] += 1
    return None, row(launch, swap, inputs.times[swap.block], holder[0], buy, tokens, quote, launch.pool.pool_id)
