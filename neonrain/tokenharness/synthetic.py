"""The synthetic token market (docs/TOKENHARNESS.md, TKH-24, TKH-25): a TokenMarket from a config and a seed, and the
truth no real market tells. One `numpy.random.default_rng(seed)` draws everything in a fixed order (TKH-24). Curves
migrate to pools at a reserve threshold; participants' buying stops at an exponential top; two-sided noise trades all
life; actors exit at a sell point, a breakpoint or their patience. Block times go through `running_time` (TKH-02)."""
import math
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
import polars as pl

from neonrain.tokenharness.market import (LABELS, LAUNCHES, QUOTE_USD, SWAPS, TRANSFERS, VENUES, TokenMarket,
                                          running_time)

DAY = 86_400
GOLDENS_SEED = 9_006  # the seed TKH-27's mirror comparison runs on, and TKH-28's goldens (9.7) will
BASE_HEIGHT = 1_000_000  # a chain's first block height
EXCHANGES = ("exchange-1", "exchange-2")
BURN = "burn"
Traits = tuple[float, float, float]  # sell point, breakpoint, patience


class Chain(NamedTuple):
    """One chain shape (R-042): its block time, its quote asset and how often a block's raw time is wrong."""
    name: str
    block: float  # seconds between blocks
    quote_asset: str
    missing: float  # share of blocks with no raw time
    backward: float  # share of blocks a second earlier than their predecessor


FAST = Chain("fast", 0.4, "fastq", 1 / 500, 1 / 1000)
SLOW = Chain("slow", 12.0, "slowq", 0.0, 0.0)


# Decision: TKH-25 (the generator's constants; the structure and the planted truths are the document's)
@dataclass(frozen=True)
class TokenMarketConfig:
    """Every constant of the synthetic token market. Amounts of quote are in quote units (about 150 USD each)."""
    launches: int = 40
    actors: int = 120  # with 15 to 29 participants a launch, each actor trades 6 to 9 launches on average
    start: int = 1_767_225_600  # 2026-01-01T00:00:00Z
    span: int = 60 * DAY  # launches are created at uniform times in [start, start + span)
    age: int = 7 * DAY  # A: each launch is observed to created + A (R-045)
    chains: tuple[Chain, ...] = (FAST, SLOW)
    usd: tuple[float, float] = (150.0, 0.0005)  # a quote asset's first USD price; its log step's sd, every 60 s
    virtual: tuple[float, float] = (1.073e9, 30.0)  # the curve's virtual token and quote reserves (pump.fun's)
    supply: float = 1e9  # minted to the curve's account at creation
    migrate_at: float = 35.0  # the curve's real quote reserve that moves the launch to its pool (×4.7 its price)
    pi_stable: float = 0.5  # the share of actors whose sell point, breakpoint and patience hold across launches
    sell: tuple[float, float] = (math.log(0.6), 0.6)  # a sell point is 1 + exp(N(μ, σ)): median 1.6
    breakpoint: tuple[float, float] = (0.3, 0.8)  # a breakpoint is uniform in [low, high)
    patience: tuple[float, float] = (43_200.0, 1.0)  # time a position is held at most: log-normal, median H/2, σ
    max_addresses: int = 3  # an actor holds 1 to max_addresses addresses
    participants: tuple[int, int] = (15, 30)  # actors trading one launch: uniform in [low, high)
    snipes: int = 3  # buys in a launch's first seconds
    buy: tuple[float, float, float, float] = (150.0, 0.3, 0.8, 20.0)  # mean gap; quote exp(N(μ, σ)), at most cap
    noise: tuple[float, float, float] = (1200.0, math.log(0.05), 0.8)  # two-sided, all life: gap; quote exp(N(μ, σ))
    top_mean: float = 4 * 3600.0  # the top hazard: participants' buying stops after an exponential time, this mean
    dev: tuple[float, float, float] = (5.0, 900.0, 0.1)  # deployer: its buy; mean gap of its sells; share of each
    dead: float = 0.25  # the share of dead launches
    rugged: float = 0.25  # the share of rugged launches
    end_mean: float = 12 * 3600.0  # a dead or rugged launch ends this long after its top, on average
    dust: tuple[float, float, float] = (7200.0, 0.05, 3.0)  # mean gap; quote (7.5 USD); price over spot
    deposit: float = 0.03  # chance a buyer sends half its tokens to an exchange
    burn: float = 0.01  # chance a buyer sends a tenth of its tokens to the burn address


class Truth(NamedTuple):
    """What the synthetic market planted (TKH-25)."""
    addresses: dict[str, tuple[str, ...]]  # actor → its addresses
    stable: frozenset[str]  # the actors whose sell point, breakpoint and patience hold across launches
    sell_point: dict[tuple[str, str], float]  # (actor, launch key) → its exit multiple above 1
    breakpoint: dict[tuple[str, str], float]  # (actor, launch key) → its exit multiple below 1
    patience: dict[tuple[str, str], float]  # (actor, launch key) → the seconds it holds a position at most
    top_time: dict[str, int]  # launch key → the second participants' buying stopped
    corrected: dict[str, int]  # chain → the count of blocks running_time gave another time (TKH-02)


class Actor(NamedTuple):
    """An actor's addresses, whether it is stable, and its own traits."""
    name: str
    addresses: tuple[str, ...]
    stable: bool
    traits: Traits


Event = tuple[float, str | None, str | None, str | None, float, float, str | None]  # see Run.events
Chosen = tuple[Actor, Traits]  # an actor trading a launch, with its traits there


class Position(NamedTuple):
    """An actor's open position in one launch."""
    address: str
    tokens: float
    cost: float  # the buy's execution price, quote a token
    traits: Traits
    opened: float


def traits(rng: np.random.Generator, config: TokenMarketConfig) -> Traits:
    """A sell point (log-normal above 1), a breakpoint (below 1) and a patience (log-normal seconds)."""
    sell = 1.0 + float(np.exp(rng.normal(*config.sell)))
    low = float(rng.uniform(*config.breakpoint))
    return sell, low, float(np.exp(rng.normal(math.log(config.patience[0]), config.patience[1])))


def actors(rng: np.random.Generator, config: TokenMarketConfig) -> list[Actor]:
    """The actors, each over 1 to max_addresses addresses, a share π_stable of them stable."""
    found = []
    for n in range(config.actors):
        count, stable = int(rng.integers(1, config.max_addresses + 1)), bool(rng.random() < config.pi_stable)
        found.append(Actor(f"actor{n:03d}", tuple(f"a{n:03d}x{k}" for k in range(count)), stable, traits(rng, config)))
    return found


class Run:
    """One launch being traded: its chain and fate, reserves, venue, holders' balances, actors' positions, events."""

    def __init__(self, launch_id: str, created: float, config: TokenMarketConfig, chain: Chain, fate: str) -> None:
        self.launch_id, self.created, self.config, self.chain, self.fate = launch_id, created, config, chain, fate
        self.x, self.y = config.virtual  # reserves, tokens and quote
        self.account, self.venue = f"{launch_id}-curve", f"{launch_id}-curve"
        self.migrated: int | None = None  # the migration's place in `events`
        self.end: float | None = None  # a dead or rugged launch's end
        self.balances: dict[str, float] = {}
        self.positions: dict[str, Position] = {}
        self.events: list[Event] = []  # (tau, side or None for a transfer, source, target, tokens, quote, venue_id)
        self.move(created, None, self.account, config.supply)

    def record(self, tau: float, event: tuple) -> float:
        """Append an event at tau or just after the last one, so a launch's events stay in order; its tau."""
        tau = max(tau, self.events[-1][0] + 0.05) if self.events else tau
        self.events.append((tau, *event))
        return tau

    def move(self, tau: float, source: str | None, target: str | None, amount: float) -> float:
        """A transfer of `amount` tokens (a mint when source is None)."""
        if source is not None:
            self.balances[source] -= amount
        if target is not None:
            self.balances[target] = self.balances.get(target, 0.0) + amount
        return self.record(tau, (None, source, target, amount, 0.0, None))

    def buy(self, tau: float, address: str, quote: float) -> float:
        """A buy of `quote` on the active venue; the tokens it gets."""
        tokens = self.x - self.x * self.y / (self.y + quote)
        self.x, self.y = self.x - tokens, self.y + quote
        self.swap(tau, address, "buy", tokens, quote)
        if self.migrated is None and self.y - self.config.virtual[1] >= self.config.migrate_at:
            self.migrate(tau + 1.0)
        return tokens

    def sell(self, tau: float, address: str, tokens: float) -> None:
        """A sell of `tokens` on the active venue."""
        quote = self.y - self.x * self.y / (self.x + tokens)
        self.x, self.y = self.x + tokens, self.y - quote
        self.swap(tau, address, "sell", tokens, quote)

    def swap(self, tau: float, address: str, side: str, tokens: float, quote: float) -> None:
        """Record a swap, its tokens moving between the holder and the venue's account."""
        source, target = (self.account, address) if side == "buy" else (address, self.account)
        self.balances[source] -= tokens
        self.balances[target] = self.balances.get(target, 0.0) + tokens
        self.record(tau, (side, source, target, tokens, quote, self.venue))

    def migrate(self, tau: float) -> None:
        """Move the curve's tokens to the pool, its reserves those tokens at the curve's spot price (TKH-25)."""
        pool = f"{self.launch_id}-pool"
        tokens = self.balances[self.account]
        self.migrated = len(self.events)
        self.move(tau, self.account, pool, tokens)
        self.x, self.y = tokens, tokens * self.y / self.x
        self.account, self.venue = pool, pool

    def dust(self, tau: float) -> None:
        """A dust print by the noise address (no dust balance): a buy under q_min above the spot, moving no reserve."""
        _, quote, multiple = self.config.dust
        self.swap(tau, f"{self.launch_id}-noise", "buy", quote / (multiple * self.y / self.x), quote)


def triggered(run: Run) -> str | None:
    """The first actor (by name) whose position's price over cost reached its sell point or its breakpoint."""
    for name in sorted(run.positions):
        position = run.positions[name]
        multiple = run.y / run.x / position.cost  # the spot price over cost
        if multiple >= position.traits[0] or multiple <= position.traits[1]:
            return name
    return None


def exits(run: Run, tau: float) -> None:
    """Every triggered actor sells its whole position, a fifth of a second apart, until none is triggered."""
    step = 0
    while (name := triggered(run)) is not None:
        step += 1
        position = run.positions.pop(name)
        run.sell(tau + 0.2 * step, position.address, position.tokens)


def due(run: Run) -> tuple[float, str]:
    """The earliest time a position's patience runs out, and its actor; (inf, "") when none is open."""
    return min(((p.opened + p.traits[2], name) for name, p in run.positions.items()), default=(math.inf, ""))


def enter(run: Run, rng: np.random.Generator, tau: float, chosen: Chosen) -> None:
    """An actor buys with one of its addresses; it may then send part of its tokens to an exchange or burn them."""
    actor, own = chosen
    config = run.config
    address = actor.addresses[int(rng.integers(len(actor.addresses)))]
    quote = min(float(np.exp(rng.normal(config.buy[1], config.buy[2]))), config.buy[3])
    tokens = run.buy(tau, address, quote)
    cost = quote / tokens  # the execution price, which the actor's multiples are taken against
    draw = rng.random()
    if draw < config.deposit:
        run.move(tau + 0.1, address, EXCHANGES[int(rng.integers(len(EXCHANGES)))], tokens / 2)
        tokens /= 2
    elif draw < config.deposit + config.burn:
        run.move(tau + 0.1, address, BURN, tokens / 10)
        tokens -= tokens / 10
    run.positions[actor.name] = Position(address, tokens, cost, own, tau)


def participants(rng: np.random.Generator, config: TokenMarketConfig, everyone: list[Actor], key: str,
                 truth: Truth) -> list[Chosen]:
    """The actors trading one launch: a stable actor keeps its own traits, the others redraw theirs (the noise)."""
    picked = rng.choice(len(everyone), size=int(rng.integers(*config.participants)), replace=False)
    chosen = []
    for n in sorted(int(p) for p in picked):
        actor = everyone[n]
        own = actor.traits if actor.stable else traits(rng, config)
        truth.sell_point[(actor.name, key)], truth.breakpoint[(actor.name, key)], truth.patience[(actor.name, key)] = own
        chosen.append((actor, own))
    return chosen


def step(run: Run, rng: np.random.Generator, chosen: list[Chosen], kind: str, tau: float, chunk: float) -> None:
    """One arrival (a buy, a dust print, a noise trade, a patience run out, the deployer's sell); then its exits."""
    dev = f"{run.launch_id}-dev"
    if kind == "buy":
        waiting = [c for c in chosen if c[0].name not in run.positions]
        if waiting:
            enter(run, rng, tau, waiting[int(rng.integers(len(waiting)))])
    elif kind == "dust":
        run.dust(tau)
    elif kind == "noise":  # the two-sided flow: a buy, or a sell of the noise address's tokens, of a random size
        quote = float(np.exp(rng.normal(run.config.noise[1], run.config.noise[2])))
        held = run.balances.get(f"{run.launch_id}-noise", 0.0)
        if rng.random() < 0.5 or held <= 0:
            run.buy(tau, f"{run.launch_id}-noise", quote)
        else:
            run.sell(tau, f"{run.launch_id}-noise", min(held, quote * run.x / run.y))
    elif kind == "timeout":
        position = run.positions.pop(due(run)[1])
        run.sell(tau, position.address, position.tokens)
    else:
        held = run.balances[dev]
        run.sell(tau, dev, held if held < 1.5 * chunk else chunk)
    exits(run, tau)


def following(run: Run, rng: np.random.Generator, kind: str, tau: float, top: float) -> float:
    """The next arrival of a kind: buys stop at the top (the top hazard); the deployer stops when it is out."""
    config = run.config
    gap = {"buy": config.buy[0], "dust": config.dust[0], "dev": config.dev[1], "noise": config.noise[0]}[kind]
    after = tau + float(rng.exponential(gap))
    if kind == "buy" and after >= top or kind == "dev" and run.balances[f"{run.launch_id}-dev"] <= 0:
        return math.inf
    return after


def simulate(run: Run, rng: np.random.Generator, chosen: list[Chosen]) -> float:
    """Trade one launch to its end or to just before its observation ends; its top. Sets a dead or rugged end."""
    config, fate = run.config, run.fate
    top = run.created + float(rng.exponential(config.top_mean))
    limit = run.created + config.age - 600
    end = limit if fate == "alive" else min(top + float(rng.exponential(config.end_mean)), limit)
    run.buy(run.created + 0.05, f"{run.launch_id}-dev", config.dev[0])
    for n in range(config.snipes):
        step(run, rng, chosen, "buy", run.created + 0.3 * (n + 1), 0.0)
    chunk = config.dev[2] * run.balances[f"{run.launch_id}-dev"]
    clocks = {kind: run.created + float(rng.exponential(gap)) for kind, gap in
              (("buy", config.buy[0]), ("dust", config.dust[0]), ("noise", config.noise[0]))}
    clocks["buy"], clocks["dev"] = clocks["buy"] if clocks["buy"] < top else math.inf, top + config.dev[1]
    while True:
        clocks["timeout"] = due(run)[0]
        kind = min(clocks, key=clocks.__getitem__)
        if clocks[kind] >= end:
            break
        step(run, rng, chosen, kind, clocks[kind], chunk)
        if kind != "timeout":
            clocks[kind] = following(run, rng, kind, clocks[kind], top)
    if fate == "rugged":  # the pool emptied: its tokens to the deployer, nothing left to sell into
        end = run.move(end, run.account, f"{run.launch_id}-dev", run.balances[run.account])
    run.end = None if fate == "alive" else max(end, run.events[-1][0])
    return top


def plan(rng: np.random.Generator, config: TokenMarketConfig, everyone: list[Actor], n: int, truth: Truth) -> Run:
    """Launch n: its chain, creation time, fate (alive, dead or rugged), participants and trading."""
    chain = config.chains[int(rng.integers(len(config.chains)))]
    created = config.start + float(rng.uniform(0, config.span))
    draw = rng.random()
    fate = "dead" if draw < config.dead else "rugged" if draw < config.dead + config.rugged else "alive"
    key = f"{chain.name}:T{n:03d}"
    run = Run(f"T{n:03d}", created, config, chain, fate)
    truth.top_time[key] = int(simulate(run, rng, participants(rng, config, everyone, key, truth)))
    return run


def block_time(chain: Chain, origin: int, height: int) -> int:
    """A block's true raw time: its start, floored to the second."""
    return math.floor(origin + (height - BASE_HEIGHT) * chain.block)


# Decision: TKH-02 (the synthetic chains' raw times go through running_time; its count is in the truth)
def stamped(chain: Chain, taus: list[float], rng: np.random.Generator, origin: int) -> tuple[list[tuple], int]:
    """(time, height, index) of events at ascending taus, odd blocks' predecessors listed too; running_time's count."""
    heights = [BASE_HEIGHT + int((tau - origin) // chain.block) for tau in taus]
    blocks = sorted(set(heights))
    draws = rng.random(len(blocks))
    raw: dict[int, int | None] = {}
    for n, height in enumerate(blocks):
        normal = block_time(chain, origin, height)
        raw[height] = normal
        if n and draws[n] < chain.missing:
            raw[height] = None
        elif n and draws[n] < chain.missing + chain.backward:
            raw[height] = block_time(chain, origin, height - 1) - 1
        if raw[height] != normal:
            raw.setdefault(height - 1, block_time(chain, origin, height - 1))
    ordered = sorted(raw)
    times, count = running_time(ordered, [raw[h] for h in ordered])
    time_of = dict(zip(ordered, times))
    places, index = [], 0
    for n, height in enumerate(heights):
        index = index + 1 if n and heights[n - 1] == height else 0
        places.append((time_of[height], height, index))
    return places, count


def placed(runs: list[Run], rng: np.random.Generator, config: TokenMarketConfig, truth: Truth) -> list[list[tuple]]:
    """Every launch's events' (time, height, index), chain by chain in tau order; each chain's count in the truth."""
    places: list[list[tuple]] = [[()] * len(run.events) for run in runs]
    for chain in config.chains:
        order = sorted((e[0], n, k) for n, run in enumerate(runs) if run.chain == chain for k, e in enumerate(run.events))
        found, truth.corrected[chain.name] = stamped(chain, [o[0] for o in order], rng, config.start - 3600)
        for (_, n, k), place in zip(order, found):
            places[n][k] = place
    return places


def launch_rows(run: Run, places: list[tuple], out: dict[str, list]) -> None:
    """One launch's rows of launches, venues, swaps, transfers and labels (TKH-03), appended to `out`."""
    chain, quote_asset, name = run.chain.name, run.chain.quote_asset, run.launch_id
    created, last = places[0][0], places[-1][0]
    end = None if run.end is None else last if run.fate == "rugged" else max(math.ceil(run.end), last)
    out["launches"].append((chain, name, created, end, run.fate, created + run.config.age))
    out["venues"].append((chain, name, f"{name}-curve", "curve", 0, created, quote_asset))
    if run.migrated is not None:
        out["venues"].append((chain, name, f"{name}-pool", "pool", 1, places[run.migrated][0], quote_asset))
    for (_, side, source, target, tokens, quote, venue), (time, height, index) in zip(run.events, places):
        out["transfers"].append((chain, name, time, height, index, source, target, tokens))
        if side is not None:  # the holder's side: a buy's tokens reach it, a sell's leave it
            out["swaps"].append((chain, name, time, height, index, target if side == "buy" else source, side,
                                 tokens, quote, venue))
    out["labels"] += [(chain, f"{name}-curve", "pool"), (chain, f"{name}-pool", "pool")]


def quote_rows(rng: np.random.Generator, config: TokenMarketConfig, until: int) -> list[tuple]:
    """Each chain's quote asset in USD: a seeded geometric random walk, one row every 60 s up to `until`."""
    times = range(config.start - 3600, until + 1, 60)
    rows = []
    for chain in config.chains:
        steps = rng.normal(0.0, config.usd[1], len(times))
        steps[0] = 0.0
        rows += [(chain.quote_asset, t, float(u)) for t, u in zip(times, config.usd[0] * np.exp(np.cumsum(steps)))]
    return rows


# Decision: TKH-24 (one generator from the seed, drawn in a fixed order: a seed gives byte-identical frames)
def build(config: TokenMarketConfig, seed: int) -> tuple[TokenMarket, Truth]:
    """The synthetic TokenMarket of a config and a seed, and its truth (TKH-25)."""
    rng = np.random.default_rng(seed)
    everyone = actors(rng, config)
    truth = Truth({a.name: a.addresses for a in everyone}, frozenset(a.name for a in everyone if a.stable),
                  {}, {}, {}, {}, {})
    runs = [plan(rng, config, everyone, n, truth) for n in range(config.launches)]
    out: dict[str, list] = {name: [] for name in ("launches", "venues", "swaps", "transfers", "labels")}
    for run, places in zip(runs, placed(runs, rng, config, truth)):
        launch_rows(run, places, out)
    for chain in config.chains:
        out["labels"] += [(chain.name, a, "exchange") for a in EXCHANGES] + [(chain.name, BURN, "burn")]
    until = max(row[5] for row in out["launches"])
    schemas = {"launches": LAUNCHES, "venues": VENUES, "swaps": SWAPS, "transfers": TRANSFERS, "labels": LABELS}
    frames = [pl.DataFrame(out[name], schema=schema, orient="row") for name, schema in schemas.items()]
    quotes = pl.DataFrame(quote_rows(rng, config, until), schema=QUOTE_USD, orient="row")
    return TokenMarket(*frames, quotes, until), truth
