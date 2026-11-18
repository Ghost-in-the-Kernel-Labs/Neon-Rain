"""The newest launches of the Arena launchpad (R-059's fifth amendment (1)): the page's list of live Avalanche launches
to pick from, read from the launchpad's own Data API transactions as the census reads its creates
(`avaxcensus.create_row`, the two create methods), newest first.

A listing is at most PER_LISTING requests, at most one a MINUTE, at most DAY listing requests a UTC day; its state (the
last listing's second, the day and its requests) is `<live>/.listing.json` under the lock `<live>/.listing.lock`. Every
request goes through R-056's shared limiter and the live day's (`frontlive.make_client`, the caller's `make`), and the
transport is `Capped` so a retried request cannot pass the listing's cap. Each listing is a line of the live ledger
(kind `listing`, requests). Each launch is its token's address, the create's transaction, block and second, its age,
and its name and symbol only where the listing's own rows carry them (a create's mint of the token, `erc20Transfers`):
untrusted chain text, kept as text, cut to NAME_MAX; else the name is read at the count, as before. A create whose
rows name no token (the real listing of 2026-11-18: none did) is counted by its create transaction instead: the count
reads its receipt first (`token_of_create`), one request inside the count's 60. A listed launch is not a launch on disk. Nothing here reads the wall clock: `clock` is an argument (MOD-05)."""
import json
import math
from collections.abc import Callable
from pathlib import Path

from neonrain.chain import arena, evm
from scripts.checks import avaxcensus, avaxclient, filelock, frontlive

LIMIT = 20  # launches a listing shows
PER_LISTING = 5  # requests a listing
MINUTE = 60  # seconds between two listings
DAY = 200  # listing requests a UTC day
NAME_MAX = 64
STATE = ".listing.json"
LOCK = ".listing.lock"
PATH = f"addresses/{arena.LAUNCHPAD}/transactions"
Make = Callable[[int], tuple[avaxclient.Client, frontlive.Guard]]
LiveError = frontlive.LiveError


class CapReached(avaxclient.FetchError):
    """The listing's requests reached its cap: the launches read so far are answered, marked partial."""


class Capped:
    """A transport that refuses past `cap` sends (a retry counts as a request)."""

    def __init__(self, transport: avaxclient.Transport, cap: int) -> None:
        self.transport, self.cap, self.sent = transport, cap, 0

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        if self.sent >= self.cap:
            raise CapReached(f"the listing's {self.cap} requests are spent")
        self.sent += 1
        return self.transport(method, url, headers, body)


def text(value: object) -> str | None:
    """Chain text as a short printable string, None when empty (shown as text only by the page)."""
    found = "".join(c for c in str(value or "") if c.isprintable()).strip()[:NAME_MAX]
    return found or None


def token_of(row: dict) -> tuple[str | None, str | None, str | None]:
    """(address, name, symbol) of the token a create row mints (else of the one token its legs move); (None, None,
    None) when its rows do not say: the page then counts the launch by its create (`token_of_create`)."""
    legs = row.get("erc20Transfers") or []
    every = {str(leg["erc20Token"]["address"]).lower(): leg["erc20Token"] for leg in legs}
    minted = {str(leg["erc20Token"]["address"]).lower(): leg["erc20Token"] for leg in legs
              if evm.party(str(leg["from"]["address"])) is None} or every
    if len(minted) != 1:
        return None, None, None
    address, token = next(iter(minted.items()))
    return address, text(token.get("name")), text(token.get("symbol"))


def create_tx(text: str) -> str:
    """A create transaction's hash as lowercase hex, else LiveError."""
    found = text.strip().lower()
    if not (2 < len(found) <= 66 and found.startswith("0x") and set(found[2:]) <= frontlive.HEX):
        raise LiveError(f"{text.strip()[:70]!r} is not a transaction hash")
    return found


def token_of_create(client: avaxclient.Client, tx: str) -> str:
    """The token the create `tx` made: its receipt's one Create of the launchpad (one request, the count's first),
    else LiveError (NO_DECODER). The count then checks it again from the token's side (`frontlive.find_create`)."""
    made = [e for e in map(arena.decode_launchpad, evm.receipt_logs(avaxcensus.receipt(client, create_tx(tx))))
            if isinstance(e, arena.Create)]
    if len(made) != 1:
        raise LiveError(frontlive.NO_DECODER)
    return made[0].token


def launches(rows: list[dict], now: float) -> list[dict]:
    """The successful creates among the rows, newest first, at most LIMIT, one per transaction."""
    found: dict[str, dict] = {}
    for row in rows:
        made = avaxcensus.create_row(row)
        if made is None or str((row.get("nativeTransaction") or {}).get("txStatus", "1")) != "1":
            continue
        address, name, symbol = token_of(row)
        found.setdefault(made["tx"], {"address": address, "tx": made["tx"], "block": made["block"],
                                      "created": made["time"], "age": max(int(now) - made["time"], 0),
                                      "name": name, "symbol": symbol})
    return sorted(found.values(), key=lambda r: (-r["block"], r["tx"]))[:LIMIT]


def read_state(live: Path) -> dict:
    path = live / STATE
    return json.loads(path.read_text()) if path.is_file() else {"at": None, "day": -1, "requests": 0}


def reserve(live: Path, now: float) -> int:
    """This listing's cap, its second written as the last listing's; LiveError within a MINUTE of the last or with
    the day's DAY requests spent."""
    live.mkdir(parents=True, exist_ok=True)
    with filelock.held(live / LOCK):
        state = read_state(live)
        day = int(now // 86400)
        if state["day"] != day:
            state = {"at": state["at"], "day": day, "requests": 0}
        if state["at"] is not None and now - state["at"] < MINUTE:
            raise LiveError(f"one listing a minute: wait {math.ceil(state['at'] + MINUTE - now)} s")
        if state["requests"] >= DAY:
            raise LiveError(f"{DAY} listing requests today, the cap: list again after 00:00 UTC")
        frontlive.write_json(live / STATE, {**state, "at": now})
        return min(PER_LISTING, DAY - state["requests"])


def spend(live: Path, now: float, requests: int) -> None:
    """The listing's requests added to its day's."""
    with filelock.held(live / LOCK):
        state = read_state(live)
        day = int(now // 86400)
        spent = state["requests"] if state["day"] == day else 0
        frontlive.write_json(live / STATE, {**state, "day": day, "requests": spent + requests})



def newest(make: Make, live: Path, clock: Callable[[], float]) -> dict:
    """The newest launches (at most LIMIT), the requests spent, whether the cap cut the listing short, and the
    listing requests left today. `make(cap)` gives a client whose transport refuses past `cap` sends."""
    now = clock()
    cap = reserve(live, now)
    client, guard = make(cap)
    rows: list[dict] = []
    partial = False
    try:
        for page in client.pages(PATH, {"sortOrder": "desc"}, limit=cap):
            rows += page
            if len(launches(rows, now)) >= LIMIT:
                break
    except CapReached:
        partial = True
    finally:
        spend(live, now, guard.sent)
        frontlive.append_ledger(live, {"time": int(now), "network": frontlive.NETWORK, "kind": "listing",
                                       "requests": guard.sent})
    left = DAY - read_state(live)["requests"]
    return {"launches": launches(rows, now), "requests": guard.sent, "partial": partial, "left_today": left,
            "at": int(now)}
