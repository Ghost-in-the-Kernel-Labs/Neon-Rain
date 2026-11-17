"""The front end's live fetch on Solana (R-059 as amended 2026-11-17, slice (iii)): one pump.fun launch that is not on
disk, read through Solana's public RPC (R-050's public route: no key, no Helius) and written as `launchfetch` writes a
launch, into the viewing cache `<data>/live/solana/<mint>/` that no index, labelling pass, trial or probe reads. Built
and tested offline; the server sends it no request unless `scripts/frontend.py --live-solana` (off by default), which
the coordinator turns on only once SOL/USD is whole and `scripts/frontend_check.py` has found this route's swaps
identical to the universe's on one launch on disk.

  1. The count (`count`): the mint's signatures (`getSignaturesForAddress`, PAGE a page, newest first, `finalized`)
     paged back to the first; then the oldest successful one read (`getTransaction`), which must hold pump.fun's
     create of this mint (`pump.find_create`), else NO_DECODER. The create can only be checked once the oldest
     signature is known, so the pages come first; pages and the create's read are at most COUNT_CAP requests, else
     TOO_LARGE_TO_COUNT. The create's transaction carries the name (`frontnames.pump_entry`): kept as NAME in the
     launch's folder at no request, unless the names table or that folder has it. The estimate is the requests spent
     plus one `getTransaction` per other successful signature timed in [created, created + AGE) (a younger launch:
     up to LAG seconds before the count's clock). The plan is kept under `work/`, so the fetch reads no page again.
  2. The fetch (`fetch`): at most FETCH_CAP requests in all; over that refused with the count, or with `prefix` the
     oldest transactions that fit (a transaction is one request: always whole), marked truncated, `observed_until`
     the last trade read. Each transaction is appended to `work/transactions.jsonl` as read, so a stopped fetch
     resumes. A row is `getTransaction`'s result (`jsonParsed`, `maxSupportedTransactionVersion` 1, J-137) with its
     signature's `transactionIndex`, the shape of Helius's `getTransactionsForAddress` rows that `pump` reads. The
     frames are `launchfetch`'s (`pump.LaunchStream` fed in place order, `pump.merge`, `launchfetch.frame`, the
     `creates` row), written with counts.json and RECORD (last), and a line in `<live>/ledger.jsonl`.
The lock, the live day's cap per host (`live_solana`), the 413 and 429 stops and the checkpoint are `frontlive`'s;
every request passes R-056's `Limiter` class in LOCKS (at most 2 a second) and `frontlive.Guard`. The transport,
clock and sleep are arguments (MOD-05), so the tests run offline."""
import json
import re
from collections.abc import Callable
from pathlib import Path

import polars as pl

from neonrain.chain import pump
from scripts.checks import avaxclient, frontlive, frontnames, launchfetch, quoteusd

NETWORK = pump.CHAIN
HOST = "solana"  # the client's host key: the shared limiter of LOCKS and the live day's `live_solana`
LOCKS = Path("/home/user/nr-data/sol")  # R-059's amendment: Solana's live requests through the Limiter class here
ROUTE = "Solana public RPC (R-050's public route)"
PAGE = quoteusd.PAGE  # getSignaturesForAddress's largest page
AGE = launchfetch.AGE
LAG = 60  # seconds before the count's clock a younger launch is read to: `finalized` lags the chain's tip
NO_DECODER = "not a launch of pump.fun: no decoder"
MINT = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
OPTIONS = {"encoding": "jsonParsed", "maxSupportedTransactionVersion": quoteusd.MAX_VERSION,
           "commitment": "finalized"}


def mint_of(token: str) -> str:
    """The token as a base58 address, else LiveError."""
    found = token.strip()
    if not MINT.match(found):
        raise frontlive.LiveError(f"{found[:60]!r} is not a Solana address (32 to 44 base58 characters)")
    return found


def make_client(transport: avaxclient.Transport, locks: Path, live: Path, clock: Callable[[], float],
                sleep: Callable[[float], None]) -> tuple[avaxclient.Client, frontlive.Guard]:
    """A client whose every request passes the Limiter of `locks`, the live day's cap under `live` and the guard."""
    shared = {HOST: avaxclient.Limiter(locks, "rpc", clock, sleep)}
    return frontlive.make_client(transport, shared, live, clock, sleep)


def call(client: avaxclient.Client, method: str, params: list) -> object:
    """One JSON-RPC call to the public RPC: its result; FetchError for an error or a null result."""
    reply = client.send(HOST, "POST", quoteusd.PUBLIC_URL, quoteusd.rpc_body(method, params))
    try:
        return quoteusd.result_of(reply)
    except quoteusd.QuoteError as error:
        raise avaxclient.FetchError(f"{method} {str(params)[:120]}: {error}") from error


def signatures(client: avaxclient.Client, mint: str, pages: int) -> list[dict]:
    """Every signature of the mint, oldest first, at most `pages` pages, else TOO_LARGE_TO_COUNT."""
    found: list[dict] = []
    for _ in range(max(pages, 0)):
        options = {"limit": PAGE, "commitment": "finalized", **({"before": found[-1]["signature"]} if found else {})}
        page = call(client, "getSignaturesForAddress", [mint, options])
        if not page:
            return found[::-1]
        found += page
    raise frontlive.LiveError(frontlive.TOO_LARGE_TO_COUNT)


def transaction(client: avaxclient.Client, signature: dict) -> dict:
    """A signature's transaction as a Helius row: `getTransaction`'s result with the signature's transactionIndex."""
    found = call(client, "getTransaction", [signature["signature"], OPTIONS])
    if not isinstance(found, dict):
        raise avaxclient.FetchError(f"getTransaction {signature['signature']}: not a transaction")
    index = signature.get("transactionIndex")
    return {**found, **({"transactionIndex": index} if index is not None else {})}


def find_create(client: avaxclient.Client, mint: str, every: list[dict]) -> tuple[dict, dict]:
    """(the create, its row): the oldest successful signature's transaction, holding pump.fun's create of the mint."""
    first = next((s for s in every if s.get("err") is None), None)
    if first is None:
        raise frontlive.LiveError(NO_DECODER)
    row = transaction(client, first)
    made = pump.find_create(row)
    if made is None or made.mint != mint or row.get("blockTime") is None:
        raise frontlive.LiveError(NO_DECODER)
    creator = row["transaction"]["message"]["accountKeys"][0]
    create = {"mint": mint, "signature": first["signature"], "time": int(row["blockTime"]),
              "info": {"chain": NETWORK, "launch_id": mint,
                       "creator": creator["pubkey"] if isinstance(creator, dict) else creator,
                       "height": int(row["slot"]), "transaction_index": row.get("transactionIndex")}}
    return create, row


def record_name(live: Path, row: dict) -> None:
    """The create's names as NAME in the launch's folder (no request: the create's row is read already), unless the
    names table (read only) or that folder has the mint's name."""
    found = frontnames.pump_entry(row)
    path = live / NETWORK / found["address"] / frontlive.NAME
    named = any(line.get("address") == found["address"]
                for line in frontnames.read_table(frontnames.table(live.parent, NETWORK)))
    if not path.is_file() and not named:
        frontlive.write_json(path, found)


def span(created: int, now: float) -> dict:
    """The second rows must be before and observed_until: A = 7 days, or LAG seconds before the count's clock."""
    horizon = int(now) - LAG
    if created + AGE - 1 <= horizon:
        return {"before": created + AGE, "observed_until": created + AGE - 1}
    return {"before": horizon + 1, "observed_until": horizon}


def plan_launch(client: avaxclient.Client, guard: frontlive.Guard, live: Path, mint: str,
                clock: Callable[[], float]) -> dict:
    """The count's reads, kept under the launch's `work` (the plan, the create's row); the plan returned."""
    work = live / NETWORK / mint / "work"
    every = signatures(client, mint, frontlive.COUNT_CAP - 1 - guard.sent)  # one left for the create's read
    create, row = find_create(client, mint, every)
    record_name(live, row)
    plan = {"create": create, **span(create["time"], clock())}
    plan["others"] = [{"signature": s["signature"], "transactionIndex": s.get("transactionIndex")} for s in every
                      if s.get("err") is None and s["signature"] != create["signature"]
                      and create["time"] <= (s.get("blockTime") or -1) < plan["before"]]
    plan["spent"] = guard.sent
    work.mkdir(parents=True, exist_ok=True)
    (work / "transactions.jsonl").write_text(json.dumps(row) + "\n")  # the create's row, the checkpoint's first
    frontlive.write_json(work / "plan.json", plan)  # last: a plan on disk means the count is whole
    return plan


def estimate(plan: dict) -> int:
    """The live fetch's requests in all: spent so far and a transaction per other signature."""
    return plan["spent"] + len(plan["others"])


def fitting(plan: dict) -> int:
    """How many other transactions, oldest first, fit in FETCH_CAP."""
    return max(min(len(plan["others"]), frontlive.FETCH_CAP - plan["spent"]), 0)


def summary(plan: dict) -> dict:
    """What the page shows after a count."""
    total = estimate(plan)
    left = max(total - plan["spent"], 0)
    return {"network": NETWORK, "launch": plan["create"]["mint"], "requests": total, "spent": plan["spent"],
            "minutes": round(left / avaxclient.PER_SECOND / 60, 1), "cap": frontlive.FETCH_CAP,
            "over": total > frontlive.FETCH_CAP, "transactions": len(plan["others"]) + 1,
            "prefix_transactions": fitting(plan) + 1, "observed_until": plan["observed_until"]}


def count(client: avaxclient.Client, guard: frontlive.Guard, live: Path, token: str,
          clock: Callable[[], float]) -> dict:
    """The count of a launch not yet fetched (a kept plan answers with no request); `cached` when it is whole."""
    mint = mint_of(token)
    folder = live / NETWORK / mint
    with frontlive.one_at_a_time(live):
        if (folder / frontlive.RECORD).is_file():
            return {"cached": True, **json.loads((folder / frontlive.RECORD).read_text())}
        plan = frontlive.read_plan(folder / "work") or plan_launch(client, guard, live, mint, clock)
        return {"cached": False, **summary(plan)}


def gather(client: avaxclient.Client, work: Path, wanted: list[dict], tick: Callable[[int, int], None]) -> list[dict]:
    """Every wanted signature's row, from the checkpoint or read and appended to it, in the plan's order."""
    path = work / "transactions.jsonl"
    avaxclient.repair_tail(path)
    with path.open() as handle:
        have = {r["transaction"]["signatures"][0]: r for r in map(json.loads, handle) if r}
    with path.open("a") as handle:
        for done, signature in enumerate(wanted, 1):
            if signature["signature"] not in have:
                have[signature["signature"]] = transaction(client, signature)
                handle.write(json.dumps(have[signature["signature"]]) + "\n")
                handle.flush()
            tick(done, len(wanted))
    return [have[s["signature"]] for s in wanted]


def window_of(rows: list[dict], create: dict, observed: int, requests: int) -> tuple[launchfetch.Window, str | None]:
    """The launch's frames as `launchfetch.fetch_window` builds them, and the reason it is left out whole (or None)."""
    stream = pump.LaunchStream()
    stream.feed(sorted(rows, key=lambda r: (r["slot"], r.get("transactionIndex") or 0)))
    extract = stream.result()
    reason = launchfetch.left_out_reason(extract)
    kept = [] if reason else [extract]
    if kept:
        extract.launches[0]["observed_until"] = observed
    merged = pump.merge(kept)
    frames = {name: launchfetch.frame(name, [create["info"]] * len(kept) if name == "creates"
                                      else getattr(merged, name)) for name in launchfetch.SCHEMAS}
    counts = {"launches_found": 1, "launches_kept": len(kept), "left_out": {reason: 1} if reason else {},
              "skipped": dict(sorted(extract.skipped.items())), "requests": requests, "transactions": len(rows)}
    return launchfetch.Window(frames, counts), reason


def finish(folder: Path, live: Path, rows: list[dict], plan: dict, facts: dict) -> dict:
    """The frames, counts.json and RECORD (last) into `folder`, a line in the ledger; RECORD's content returned."""
    create = plan["create"]
    window, reason = window_of(rows, create, facts["observed_until"], facts["requests"])
    swaps = window.frames["swaps"]
    if facts["truncated"]:
        observed = int(swaps["time"].max()) if swaps.height else create["time"]
        launches = window.frames["launches"].with_columns(pl.lit(observed, pl.Int64).alias("observed_until"))
        window = launchfetch.Window({**window.frames, "launches": launches}, window.counts)
        facts = {**facts, "observed_until": observed}
    line = {"time": facts["fetched_at"], "network": NETWORK, "launch": create["mint"],
            "requests": facts["requests"], "truncated": facts["truncated"]}
    with (live / frontlive.LEDGER).open("a") as handle:
        handle.write(json.dumps(line) + "\n")
    if reason is not None:
        raise frontlive.LiveError(f"the extract left the launch out: {reason}")
    launchfetch.write_window(folder, window)
    found = {**facts, "network": NETWORK, "launch": create["mint"], "route": ROUTE}
    frontlive.write_json(folder / frontlive.RECORD, found)
    return found


def fetch(client: avaxclient.Client, guard: frontlive.Guard, live: Path, token: str, clock: Callable[[], float],
          prefix: bool = False, progress: Callable[[dict], None] = lambda _: None) -> dict:
    """The live fetch (the module docstring's step 2); RECORD's content. LiveError when refused, FetchError (Stopped,
    DailyCap) when stopped with the checkpoint kept."""
    mint = mint_of(token)
    folder = live / NETWORK / mint
    with frontlive.one_at_a_time(live):
        if (folder / frontlive.RECORD).is_file():
            return json.loads((folder / frontlive.RECORD).read_text())
        plan = frontlive.read_plan(folder / "work") or plan_launch(client, guard, live, mint, clock)
        total = estimate(plan)
        if total > frontlive.FETCH_CAP and not prefix:
            raise frontlive.LiveError(f"{total} requests, over the {frontlive.FETCH_CAP} a live fetch may spend: "
                                      f"refused (the first part only is a second, explicit choice)")
        kept = plan["others"][:fitting(plan)] if total > frontlive.FETCH_CAP else plan["others"]
        mark = guard.sent
        create = {"signature": plan["create"]["signature"]}
        try:
            rows = gather(client, folder / "work", [create, *kept], lambda done, of: progress(
                {"step": "transactions", "done": done, "of": of, "requests": plan["spent"] + guard.sent - mark}))
        finally:
            plan["spent"] += guard.sent - mark
            frontlive.write_json(folder / "work/plan.json", plan)
        facts = {"fetched_at": int(clock()), "requests": plan["spent"], "truncated": len(kept) < len(plan["others"]),
                 "observed_until": plan["observed_until"], "transactions": len(kept) + 1,
                 "of": len(plan["others"]) + 1}
        return finish(folder, live, rows, plan, facts)
