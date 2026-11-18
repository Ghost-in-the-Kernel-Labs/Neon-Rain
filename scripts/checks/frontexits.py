"""The past exits of a launch's holders (R-059's sixth amendment): what the holders at the chosen moment did before on
other tokens of the launchpad `0x8315f1eb…`, read from this launch's history entry of each known-basis holder (the
rows before that wallet's first buy here), Avalanche only. History, not a forecast: a description that enters no
threshold, no design of T-08, T-07 or the level traits, and no document but the journal's coverage counts (6). Nothing
on T-08's, T-07's or the harness's import path imports this module (`test/test_frontexits.py`).

Reading a history line (`entry_legs`). A stored row is the Data API's transaction (`scripts/checks/avaxhistory.py`);
each leg of the wallet is grouped as `neonrain/chain/arena_history.py` groups it (`marks`, `leg_kind`: a marked mint a
curve `buy`, a marked burn a curve `sell`), and its AVAX side is read from the transaction, in wei, fees included:
  * a buy: the transaction's value when the wallet sent it to the launchpad, plus the internal transactions from the
    wallet to the launchpad, less the refund (the internal transaction from the launchpad to the wallet); in a create
    transaction (methods `CREATE_METHODS`) the creation fee (`arena.CREATION_FEE`, 0.25 AVAX, never the curve's) is
    taken out;
  * a sell: the internal transaction from the launchpad to the wallet.
  Only a row with one curve leg of the wallet is priced (a buy and a sell in one transaction cannot be told apart); a
  reverted internal transaction is none. Other legs are unpriced: `pool_in`/`pool_out` (the PoolManager),
  `router_in`/`router_out` (a transfer, the wallet's only token leg, in a transaction it sent whose AVAX went the
  other way), `transfer_in`/`transfer_out`, `unmarked_mint`/`unmarked_burn`. The fee ratio is never used to make an
  amount (R-058's second amendment, 2): `census_check` uses it only to test these amounts against the census swaps.

A position is one wallet's legs on one other token of the launchpad, up to the moment (`positions`). It is closed when
it has a priced buy, no unpriced inflow (an unpriced buy included), and priced sells of `CLOSE` to 100% of the tokens
bought (`OVER` allows float error). Its multiple is the wallet's own AVAX received over its own AVAX paid for the
tokens it sold (paid in proportion, sold over bought), so a buy and a sell at an unmoved price read `ROUND_TRIP`, the
fees alone; such a closed exit is a round trip, counted apart and kept in the medians. Every other position is counted
by how it stands (`STATUS`), never read. Holders with no history, or no closed exit, are counted, never filled in.

The answer (`panel`) is read from the prebuilt index (`<data>/avax/exits/`, `scripts/exits_index.py`) only, never
from the raw histories: no index, "no exit index on disk"; a live launch, "no histories for this launch's holders",
and the index is not read. It holds counts and the holders' distribution only: no wallet, no row with a multiple, no
supply split by a multiple, nothing on the price axis (5). Pure but for reading the index: no clock, no network."""
from __future__ import annotations

import json
from pathlib import Path

import polars as pl

from neonrain.actors import costbasis
from neonrain.chain import arena_history, evm
from neonrain.chain.arena import CREATION_FEE, LAUNCHPAD
from scripts.checks import frontcolumn

FOLDER = "avax/exits"  # under the data folder
LEGS, ENTRIES, INDEX = "legs.parquet", "entries.parquet", "index.json"
CREATE_METHODS = ("0x30f51a46", "0xa9b3f3e5")  # the launchpad's create methods (arena.py, NR-F-19)
WEI = 10 ** 18
CLOSE = 0.9  # closed: priced sells of 90% to 100% of the tokens bought
OVER = 1 + 1e-9  # 100%, with float error
ROUND_TRIP = 79 / 81  # a buy and a sell at an unmoved price: the fees alone
ROUND_TRIP_TOLERANCE = 1e-3
FLOOR = 20  # holders with a closed exit before a distribution is shown
QUANTILES = (0.1, 0.25, 0.5, 0.75, 0.9)
ROW_CAP = 200  # a history's rows (avaxhistory.CAP)
CENSUS_BUY, CENSUS_SELL, CENSUS_TOLERANCE = 80 / 81, 80 / 79, 1e-9  # census_check only: never an amount
INFLOW = ("transfer_in", "pool_in", "router_in", "unmarked_mint")
STATUS = ("closed", "unpriced_entry", "no_buy", "pool", "router", "transfer", "oversold", "open")
LEG_SCHEMA = {"wallet": pl.String, "entry": pl.String, "token": pl.String, "time": pl.Int64, "height": pl.Int64,
              "index": pl.Int64, "kind": pl.String, "token_amount": pl.Float64, "avax": pl.Float64}
ENTRY_SCHEMA = {"wallet": pl.String, "entry": pl.String, "first_buy_time": pl.Int64, "history_from": pl.Int64,
                "capped": pl.Boolean, "rows": pl.Int64}
TITLE = "Past exits of these holders on other launches: history, not a forecast"
NOTE = ("What the holders at the chosen moment did before on other tokens of the launchpad 0x8315f1eb…, read from "
        "their own histories: history, not a forecast. It describes past trades and predicts nothing; it is not "
        "drawn on this launch's price, cost or supply.")
NO_INDEX = "no exit index on disk"
LIVE = "no histories for this launch's holders"
AVALANCHE_ONLY = "Avalanche only: no past exits are read from Solana's histories (R-047)"
TOO_FEW = "too few holders for a distribution"
STATED = (
    "Fees are included, so a round trip (a buy and a sell at an unmoved price) reads 0.975.",
    "Only closed exits on the curve are read; exits in the pool, through a router or by a transfer, and positions "
    "still open, are counted and not read, so the picture leans to quick exits near 1.",
    "A history ends at the wallet's first buy here: nothing after it is read.",
    "The holders are the window's holders at the chosen moment, not today's.",
)


def flows(row: dict, wallet: str) -> tuple[int, int, int, int]:
    """The wallet's AVAX in one transaction, in wei: (the value it sent to the launchpad, the internal transactions
    from it to the launchpad, those from the launchpad to it, all it received less all it sent)."""
    native = row["nativeTransaction"]
    moves = [(i["from"]["address"].lower(), i["to"]["address"].lower(), int(i["value"]))
             for i in row.get("internalTransactions", []) if not i.get("isReverted")]
    sent = int(native["value"]) if native["from"]["address"].lower() == wallet else 0
    to_curve = sent if native["to"]["address"].lower() == LAUNCHPAD else 0
    paid = sum(v for src, dst, v in moves if src == wallet and dst == LAUNCHPAD)
    refund = sum(v for src, dst, v in moves if src == LAUNCHPAD and dst == wallet)
    net = sum(v for _, dst, v in moves if dst == wallet) - sum(v for src, _, v in moves if src == wallet) - sent
    return to_curve, paid, refund, net


def direction(kind: str, inward: bool) -> str:
    """A left-out group with its direction: a transfer or a PoolManager leg in or out."""
    if kind == "transfer":
        return "transfer_in" if inward else "transfer_out"
    if kind == "pool_manager_leg":
        return "pool_in" if inward else "pool_out"
    return kind


def wallet_legs(row: dict, wallet: str, seen: set[tuple[str, int, int]]) -> list[dict]:
    """The wallet's non-zero legs in one successful row, each with its group (`direction`); a place already read in
    the entry is not read again (the Data API repeats a leg)."""
    native = row["nativeTransaction"]
    mint, burn = arena_history.marks(row, wallet)
    height, time = int(native["blockNumber"]), int(native["blockTimestamp"])
    found = []
    for leg in row.get("erc20Transfers", []):
        key = (leg["erc20Token"]["address"].lower(), height, int(leg["logIndex"]))
        src, dst, raw = evm.party(leg["from"]["address"]), evm.party(leg["to"]["address"]), int(leg["value"])
        kind = arena_history.leg_kind(src, dst, wallet, mint, burn)
        if key in seen or kind == "foreign_leg" or raw == 0:
            seen.add(key)
            continue
        seen.add(key)
        found.append({"token": key[0], "time": time, "height": height, "index": key[2],
                      "kind": direction(kind, dst == wallet),
                      "token_amount": raw / 10 ** int(leg["erc20Token"]["decimals"]), "avax": None})
    return found


def priced(legs: list[dict], row: dict, wallet: str) -> list[dict]:
    """The row's legs with the AVAX side read (the module docstring): a lone curve buy or sell priced, a lone
    transfer in a transaction the wallet sent with its AVAX the other way a router leg."""
    to_curve, paid, refund, net = flows(row, wallet)
    curve = [leg["kind"] for leg in legs if leg["kind"] in ("buy", "sell")]
    sender = row["nativeTransaction"]["from"]["address"].lower() == wallet
    fee = CREATION_FEE if row["nativeTransaction"].get("method", {}).get("methodHash") in CREATE_METHODS else 0
    for leg in legs:
        if curve == ["buy"] and leg["kind"] == "buy" and to_curve + paid > 0 and to_curve + paid - refund - fee > 0:
            leg["avax"] = (to_curve + paid - refund - fee) / WEI
        elif curve == ["sell"] and leg["kind"] == "sell" and refund > 0:
            leg["avax"] = refund / WEI
        elif sender and len(legs) == 1 and leg["kind"] == "transfer_in" and net < 0:
            leg["kind"] = "router_in"
        elif sender and len(legs) == 1 and leg["kind"] == "transfer_out" and net > 0:
            leg["kind"] = "router_out"
    return legs


def entry_legs(item: dict) -> tuple[dict, list[dict]]:
    """One history line: (its entry's row of ENTRY_SCHEMA, the wallet's legs of LEG_SCHEMA in the rows' order); a
    failed transaction is none."""
    wallet, entry = item["wallet"].lower(), item["launch_id"].lower()
    seen: set[tuple[str, int, int]] = set()
    found: list[dict] = []
    for row in item["rows"]:
        if row["nativeTransaction"]["txStatus"] == "1":
            found += priced(wallet_legs(row, wallet, seen), row, wallet)
    head = {"wallet": wallet, "entry": entry, "first_buy_time": int(item["first_buy_time"]),
            "history_from": int(item["history_from"]), "capped": bool(item["capped"]), "rows": len(item["rows"])}
    return head, [{"wallet": wallet, "entry": entry, **leg} for leg in found]


def census_check(legs: pl.DataFrame, swaps: pl.DataFrame) -> dict:
    """The priced curve legs that are census swaps (the same token, height and index), each counted once a wallet,
    and how many match: the same side and holder, and the census's quote within CENSUS_TOLERANCE of the leg's AVAX
    with the fee taken out (a buy's paid x 80/81, a sell's received x 80/79). A test of the reading, never an amount."""
    curve = legs.filter(pl.col("kind").is_in(["buy", "sell"]) & pl.col("avax").is_not_null()).unique(
        ["wallet", "token", "height", "index"])
    census = swaps.select(pl.col("launch_id").alias("token"), "height", "index", "side", "holder_id", "quote_amount")
    both = curve.join(census, on=["token", "height", "index"], how="inner")
    made = pl.when(pl.col("kind") == "buy").then(pl.col("avax") * CENSUS_BUY).otherwise(pl.col("avax") * CENSUS_SELL)
    ok = ((pl.col("side") == pl.col("kind")) & (pl.col("holder_id") == pl.col("wallet"))
          & ((made - pl.col("quote_amount")).abs() <= CENSUS_TOLERANCE * pl.col("quote_amount")))
    found = both.with_columns(ok.alias("ok"))
    return {"overlap": found.height, "matching": int(found["ok"].sum()),
            "buys": found.filter(pl.col("kind") == "buy").height, "sells": found.filter(pl.col("kind") == "sell").height}


def status() -> pl.Expr:
    """A position's standing, the first of STATUS that holds."""
    bought, sold = pl.col("bought"), pl.col("sold")
    return (pl.when((bought > 0) & (pl.col("inflow") == 0) & (sold >= CLOSE * bought) & (sold <= OVER * bought))
            .then(pl.lit("closed")).when(pl.col("inflow") > 0).then(pl.lit("unpriced_entry"))
            .when(bought == 0).then(pl.lit("no_buy")).when(pl.col("pool_out") > 0).then(pl.lit("pool"))
            .when(pl.col("router_out") > 0).then(pl.lit("router")).when(pl.col("transfer_out") > 0)
            .then(pl.lit("transfer")).when(sold > OVER * bought).then(pl.lit("oversold")).otherwise(pl.lit("open")))


def kinds(names: list[str]) -> pl.Expr:
    """The count of a position's legs of these kinds."""
    return pl.col("kind").is_in(names).sum()


def positions(legs: pl.DataFrame) -> pl.DataFrame:
    """Per (wallet, token): the priced buys and sells (tokens and AVAX), the unpriced legs, the standing (`status`),
    the multiple of a closed one and whether it is a round trip."""
    buy = (pl.col("kind") == "buy") & pl.col("avax").is_not_null()
    sell = (pl.col("kind") == "sell") & pl.col("avax").is_not_null()
    inflow = pl.col("kind").is_in(INFLOW) | ((pl.col("kind") == "buy") & pl.col("avax").is_null())
    found = legs.group_by("wallet", "token").agg(
        pl.col("token_amount").filter(buy).sum().alias("bought"), pl.col("avax").filter(buy).sum().alias("paid"),
        pl.col("token_amount").filter(sell).sum().alias("sold"), pl.col("avax").filter(sell).sum().alias("received"),
        inflow.sum().alias("inflow"), kinds(["pool_out"]).alias("pool_out"), kinds(["router_out"]).alias("router_out"),
        (kinds(["transfer_out", "unmarked_burn"]) + ((pl.col("kind") == "sell") & pl.col("avax").is_null()).sum())
        .alias("transfer_out"))
    multiple = (pl.col("received") * pl.col("bought")) / (pl.col("paid") * pl.col("sold"))
    found = found.with_columns(status().alias("status"))
    closed = pl.col("status") == "closed"
    return found.with_columns(pl.when(closed).then(multiple).alias("multiple")).with_columns(
        (closed & ((pl.col("multiple") - ROUND_TRIP).abs() < ROUND_TRIP_TOLERANCE)).alias("round_trip"))


def quantiles(values: list[float]) -> dict[str, float]:
    """The QUANTILES of the values (polars' nearest rank), named q10 to q90."""
    series = pl.Series(values, dtype=pl.Float64)
    return {f"q{round(q * 100)}": float(series.quantile(q, "nearest")) for q in QUANTILES}


def read_index(data: Path, launch_id: str, wallets: list[str], t: int) -> tuple[dict, pl.DataFrame,
                                                                                    pl.DataFrame] | None:
    """(the index's record, the holders' entries of this launch, their legs on other tokens up to second t), read
    from the index only; None when any of its three files is missing."""
    folder = data / FOLDER
    if not all((folder / name).is_file() for name in (INDEX, LEGS, ENTRIES)):
        return None
    mine = (pl.col("entry") == launch_id.lower()) & pl.col("wallet").is_in(wallets)
    entries = pl.scan_parquet(folder / ENTRIES).filter(mine).collect()
    legs = pl.scan_parquet(folder / LEGS).filter(
        mine & (pl.col("token") != launch_id.lower()) & (pl.col("time") <= t)).collect()
    return json.loads((folder / INDEX).read_text(encoding="utf-8")), entries, legs


def blank(why: str | None) -> dict:
    """The answer's fixed part; `empty` says why nothing is shown."""
    return {"title": TITLE, "note": NOTE, "empty": why, "stated": list(STATED), "floor": FLOOR, "too_few": TOO_FEW}


def holders_part(known: pl.DataFrame, entries: pl.DataFrame, per: pl.DataFrame) -> dict:
    """The holders' counts and the coverage: with a closed exit, with a history and none, with no history."""
    supply = float(known["known_qty"].sum())
    with_exit = set(per["wallet"].to_list())
    history = set(entries.filter(pl.col("rows") > 0)["wallet"].to_list())
    covered = float(known.filter(pl.col("wallet").is_in(list(with_exit)))["known_qty"].sum())
    return {"holders": known.height, "with_exit": len(with_exit), "no_exit": len(history - with_exit),
            "no_history": known.height - len(history | with_exit), "coverage": covered / supply if supply > 0 else None,
            "entries": entries.height, "capped": int(entries["capped"].sum()), "row_cap": ROW_CAP}


def exits_part(found: pl.DataFrame, per: pl.DataFrame) -> dict:
    """The exits: counts by standing, the round trips, the largest holder's share of the closed exits, and, at FLOOR
    holders or more, the quantiles of each holder's median multiple and of its exits."""
    counts = dict(found.group_by("status").len().iter_rows())
    total = per["exits"].sum() if per.height else 0
    enough = per.height >= FLOOR
    return {"positions": {name: int(counts.get(name, 0)) for name in STATUS}, "exits": int(total),
            "round_trips": int(found["round_trip"].sum()),
            "largest_share": float(per["exits"].max()) / total if total else None, "enough": enough,
            "medians": quantiles(per["median"].to_list()) if enough else None,
            "exits_per_holder": quantiles(per["exits"].cast(pl.Float64).to_list()) if enough else None}


def summary(known: pl.DataFrame, entries: pl.DataFrame, legs: pl.DataFrame, record: dict) -> dict:
    """The panel from the holders (wallet, known_qty), their entries and their legs."""
    found = positions(legs) if legs.height else positions(pl.DataFrame(schema=LEG_SCHEMA))
    per = found.filter(pl.col("status") == "closed").group_by("wallet").agg(
        pl.len().alias("exits"), pl.col("multiple").median().alias("median"))
    return {**blank(None), **holders_part(known, entries, per), **exits_part(found, per),
            "built_from": record.get("histories")}


def panel(data: Path, network: str, launch_id: str, live: bool, held: pl.DataFrame, points: list[list[float]],
          end: int) -> dict:
    """The past exits of the known-basis holders at the last priced trade at or before `end` (the profit column's
    moment, `frontcolumn.moment`), from the index; `empty` says why there is none."""
    if network != "avalanche":
        return blank(AVALANCHE_ONLY)
    if live:
        return blank(LIVE)
    found = frontcolumn.moment(points, end)
    if found is None:
        return blank("no priced trade up to the end")
    state = costbasis.position_at(held, found[0])
    known = state.filter(pl.col("avg_cost").is_not_null() & (pl.col("known_qty") > 0)).select(
        pl.col("holder_id").alias("wallet"), "known_qty")
    read = read_index(data, launch_id, known["wallet"].to_list(), found[0])
    if read is None:
        return blank(NO_INDEX)
    return {**summary(known, read[1], read[2], read[0]), "moment": found[0]}
