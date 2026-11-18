"""A young live launch fetched again (R-059's fifth amendment (2)): a live Avalanche launch whose RECORD ends before its
create + 7 days is read again, to the head or to the window's last block, whichever is earlier; a record that already
reaches it is refused, WHOLE.

  1. The count (`count`), at most the count's cap (60): the span again (`frontlive.span`), the token's Data API
     transfers from LAG blocks before the old plan's last block (the Data API may index the newest blocks late; a
     row read twice is kept once) to the new last block, the transactions again (`frontlive.transactions`). The
     receipts kept in `work/receipts.jsonl` cost nothing: the estimate is the requests spent counting, a receipt per
     transaction not kept, and a migrated launch's pool reads (made again at the new last block). Kept as
     `work/refresh.json` (the plan) beside `work/refresh_rows.json`. One refresh of a launch a MINUTE: its count
     writes `work/refresh_at.json`; a second count inside the minute answers the kept plan with no request, else is
     refused. The fetch that follows it on a press is the same refresh.
  2. The fetch (`fetch`): at most the fetch's cap (2,000) new requests, the count's included; over it refused, or
     with `prefix` the oldest transactions that fit (a kept receipt costs nothing), marked truncated, as slice
     (iii). Each receipt read is appended to the checkpoint, so a stopped refresh resumes and the old record stays
     whole: nothing in the launch's folder changes until the new frames are written whole under `work/next/`; then
     the kept plan and rows, each frame moved into place, RECORD last, and a ledger line (kind `refresh`, the
     requests, the blocks from and to).
One count or fetch at a time (`frontlive.one_at_a_time`); every request through `frontlive.make_client`'s client (R-056's
limiter, the live day's cap, the stop at a 413 or 429s). The clock is an argument (MOD-05)."""
import json
import math
from collections.abc import Callable
from pathlib import Path

from scripts.checks import avaxcensus, avaxclient, frontlive, launchfetch

WHOLE = "whole: nothing new in the window"
NOT_FETCHED = "not fetched live yet: count and fetch it first"
COUNT_FIRST = "count the refresh first"
MINUTE = 60
LAG = 600  # blocks read again before the old last block (about ten minutes)
PLAN = "refresh.json"
ROWS = "refresh_rows.json"
STAMP = "refresh_at.json"
STAGE = "next"


def read_json(path: Path) -> object | None:
    return json.loads(path.read_text()) if path.is_file() else None


def record_and_plan(folder: Path) -> tuple[dict, dict]:
    """The launch's RECORD and its kept plan; LiveError when it was never fetched whole."""
    record, plan = read_json(folder / frontlive.RECORD), frontlive.read_plan(folder / "work")
    if not isinstance(record, dict) or plan is None:
        raise frontlive.LiveError(NOT_FETCHED)
    return record, plan


def whole(record: dict, plan: dict) -> bool:
    """Whether the record reaches create + 7 days (its last second is the window's)."""
    return record["observed_until"] >= plan["create"]["time"] + avaxcensus.AGE - 1


def kept(work: Path) -> set[str]:
    """The transactions whose receipts the checkpoint holds."""
    path = work / "receipts.jsonl"
    avaxclient.repair_tail(path)
    if not path.is_file():
        return set()
    with path.open() as handle:
        return {json.loads(line)["transactionHash"].lower() for line in handle if line.strip()}


def merged(old: list[dict], new: list[dict]) -> list[dict]:
    """The rows of both, a row read twice (txHash, logIndex) kept once, the old first."""
    out: dict[tuple[str, str], dict] = {}
    for row in old + new:
        out.setdefault((row["txHash"].lower(), str(row["logIndex"])), row)
    return list(out.values())


def cost(plan: dict, have: set[str]) -> int:
    """The refresh's requests in all: spent so far, a receipt per transaction not kept, the pool's reads."""
    return plan["spent"] + sum(tx not in have for tx in plan["others"]) + (
        frontlive.POOL_READS if plan["pool_at"] is not None else 0)


def fitting(plan: dict, have: set[str], cap: int) -> int:
    """How many transactions, oldest first, fit in `cap` (a kept receipt free; the pool's reads once its first is in)."""
    budget, used, fits = cap - plan["spent"], 0, 0
    for k, tx in enumerate(plan["others"]):
        step = (tx not in have) + (frontlive.POOL_READS if k == plan["pool_at"] else 0)
        if used + step > budget:
            break
        used, fits = used + step, k + 1
    return fits


def summary(plan: dict, have: set[str], limits: frontlive.Caps, kept_plan: bool = False) -> dict:
    """What the page shows after a refresh's count."""
    total = cost(plan, have)
    new = sum(tx not in have for tx in plan["others"])
    return {"network": frontlive.NETWORK, "launch": plan["create"]["token"], "refresh": True, "kept": kept_plan,
            "requests": total, "spent": plan["spent"], "new_transactions": new, "cap": limits.fetch,
            "minutes": round(max(total - plan["spent"], 0) / avaxclient.PER_SECOND / 60, 1),
            "over": total > limits.fetch, "transactions": len(plan["others"]) + 1,
            "prefix_transactions": fitting(plan, have, limits.fetch) + 1, "migrated": plan["pool_at"] is not None,
            "observed_until": plan["observed_until"], "from_block": plan["from_block"], "to_block": plan["last_block"]}


def count(client: avaxclient.Client, blocks: avaxclient.Blocks, guard: frontlive.Guard, live: Path, token: str,
          clock: Callable[[], float], limits: frontlive.Caps | None = None) -> dict:
    """The refresh's count (the module docstring's step 1)."""
    token, limits = frontlive.address(token), limits or frontlive.caps()
    folder = live / frontlive.NETWORK / token
    work = folder / "work"
    with frontlive.one_at_a_time(live):
        record, old = record_and_plan(folder)
        if whole(record, old):
            raise frontlive.LiveError(WHOLE)
        now, stamp = clock(), read_json(work / STAMP)
        if isinstance(stamp, dict) and now - stamp["at"] < MINUTE:
            plan = read_json(work / PLAN)
            if isinstance(plan, dict):
                return summary(plan, kept(work), limits, kept_plan=True)
            raise frontlive.LiveError(f"one refresh of a launch a minute: wait {math.ceil(stamp['at'] + MINUTE - now)} s")
        frontlive.write_json(work / STAMP, {"at": now})
        create, mark = old["create"], guard.sent
        plan = {"create": create, **frontlive.span(blocks, create["time"]),
                "from_block": int(record.get("last_block", old["last_block"])) + 1}
        rows = json.loads((work / "rows.json").read_text())
        if plan["last_block"] > old["last_block"]:
            start = max(create["block"], old["last_block"] - LAG)
            rows = merged(rows, frontlive.read_rows(client, token, start, plan, limits.count - (guard.sent - mark),
                                                    limits.count))
        plan["others"], plan["pool_at"] = frontlive.transactions(rows, create["tx"])
        plan["spent"] = guard.sent - mark
        frontlive.write_json(work / ROWS, rows)
        frontlive.write_json(work / PLAN, plan)  # last: a refresh plan on disk means its count is whole
        return summary(plan, kept(work), limits)


def replace(folder: Path, live: Path, record: dict, facts: dict, plan: dict, rows: list[dict]) -> dict:
    """The new frames whole under `work/next/`, then the kept plan and rows, each frame moved into place, RECORD
    last, the ledger's line; RECORD's content returned."""
    work = folder / "work"
    window, found = frontlive.built(record, facts)
    if window.counts["launches_kept"] != 1:
        raise frontlive.LiveError(f"the extract left the launch out: {window.counts['left_out']}")
    stage = work / STAGE
    launchfetch.write_window(stage, window)
    old = frontlive.read_plan(work) or {}
    frontlive.write_json(work / "rows.json", rows)
    frontlive.write_json(work / "plan.json", {k: v for k, v in plan.items() if k != "from_block"} | {
        "spent": old.get("spent", 0) + plan["spent"]})
    for path in sorted(stage.iterdir()):
        path.replace(folder / path.name)
    frontlive.write_json(folder / frontlive.RECORD, found)
    frontlive.append_ledger(live, {"time": facts["fetched_at"], "network": frontlive.NETWORK, "kind": "refresh",
                                   "launch": record["token"], "requests": plan["spent"],
                                   "from_block": plan["from_block"], "to_block": record["last_block"],
                                   "truncated": facts["truncated"]})
    for name in (PLAN, ROWS):
        (work / name).unlink()
    stage.rmdir()
    return found


def fetch(client: avaxclient.Client, guard: frontlive.Guard, live: Path, token: str, clock: Callable[[], float],
          prefix: bool = False, progress: Callable[[dict], None] = lambda _: None,
          limits: frontlive.Caps | None = None) -> dict:
    """The refresh's fetch (the module docstring's step 2); the new RECORD's content. LiveError when refused,
    FetchError (Stopped, DailyCap) when stopped with the checkpoint and the old record kept."""
    token, limits = frontlive.address(token), limits or frontlive.caps()
    folder = live / frontlive.NETWORK / token
    work = folder / "work"
    with frontlive.one_at_a_time(live):
        before, _ = record_and_plan(folder)
        plan = read_json(work / PLAN)
        if not isinstance(plan, dict):
            raise frontlive.LiveError(COUNT_FIRST)
        have = kept(work)
        total, cap = cost(plan, have), limits.fetch
        if total > cap and not prefix:
            raise frontlive.LiveError(f"{total} requests, over the {cap} a refresh may spend: refused (the first "
                                      f"part only is a second, explicit choice)")
        wanted = plan["others"][:fitting(plan, have, cap)] if total > cap else plan["others"]
        mark = guard.sent
        try:
            got = frontlive.gather(client, work, [plan["create"]["tx"], *wanted], lambda done, of: progress(
                {"step": "receipts", "done": done, "of": of, "requests": plan["spent"] + guard.sent - mark}))
            rows = json.loads((work / ROWS).read_text())
            record = frontlive.record_of(client, plan, wanted, got, rows)
        finally:
            plan["spent"] += guard.sent - mark
            frontlive.write_json(work / PLAN, plan)
        facts = {"fetched_at": int(clock()), "requests": before.get("requests", 0) + plan["spent"],
                 "truncated": len(wanted) < len(plan["others"]), "observed_until": plan["observed_until"],
                 "transactions": len(wanted) + 1, "of": len(plan["others"]) + 1,
                 "refreshes": before.get("refreshes", 0) + 1}
        return replace(folder, live, record, facts, plan, rows)
