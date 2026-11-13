"""Reading one Helius `jsonParsed` transaction row: addresses, instructions, logs, token accounts, the token events of
one mint, and the trade events of pump and PumpSwap in the log lines (TODO 10.2). What the rows become is
`neonrain.chain.pump`'s. Pure: no clock, no network.

Token events of a mint (`token_ops`): the parsed `transfer`, `transferChecked`, `mintTo(Checked)` and
`burn(Checked)` instructions, top-level and inner, in execution order. A token account is resolved to its owner by the
transaction's pre/post token balances, else by an `initializeAccount*` or ATA `create` in it. A mint has no source, a
burn no destination. A zero amount, a move inside one owner (no balance changes) and an account that cannot be placed
are counted by reason and left out."""
import base64
import hashlib
import struct
from collections import Counter
from typing import NamedTuple

TRADE_EVENT = bytes.fromhex("bddb7fd34ee661ee")
BUY_EVENT = hashlib.sha256(b"event:BuyEvent").digest()[:8]
SELL_EVENT = hashlib.sha256(b"event:SellEvent").digest()[:8]
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
TOKEN_SHAPES = {"transfer": "move", "transferChecked": "move", "mintTo": "mint", "mintToChecked": "mint",
                "burn": "burn", "burnChecked": "burn"}
INITIALISED = ("initializeAccount", "initializeAccount2", "initializeAccount3")


class Op(NamedTuple):
    """One token event of the launch's mint in a transaction: its place among all the transaction's instructions (top
    level and inner, in execution order, so two mints' events in one transaction never share it), the owners, the
    amounts."""
    pos: int
    from_owner: str | None
    to_owner: str | None
    raw: int
    amount: float


class Event(NamedTuple):
    """A venue's own trade event from a `Program data:` line, raw integer amounts. `reserve` is the curve's real SOL
    reserves after the trade, or the pool's WSOL reserves before it; `key` the mint (curve) or the pool's address."""
    venue: str
    buy: bool
    tokens: int
    quote: int
    reserve: int
    key: str


def b58decode(text: str) -> bytes:
    """Base58 to bytes (instruction data); ValueError on a character outside the alphabet."""
    number = 0
    for char in text:
        number = number * 58 + B58.index(char)
    body = number.to_bytes((number.bit_length() + 7) // 8, "big")
    return b"\x00" * (len(text) - len(text.lstrip("1"))) + body


def b58encode(data: bytes) -> str:
    """Bytes to base58 (an account address from an event)."""
    number = int.from_bytes(data, "big")
    out = ""
    while number:
        number, rest = divmod(number, 58)
        out = B58[rest] + out
    return "1" * (len(data) - len(data.lstrip(b"\x00"))) + out


def account_keys(row: dict) -> list[str]:
    """The transaction's account addresses, loaded ones included, in message order."""
    return [k["pubkey"] if isinstance(k, dict) else k for k in row["transaction"]["message"]["accountKeys"]]


def instructions(row: dict) -> list[dict]:
    """Every instruction in execution order: each top-level one, then the inner ones it made."""
    inner = {g["index"]: g["instructions"] for g in (row["meta"].get("innerInstructions") or [])}
    out: list[dict] = []
    for i, ins in enumerate(row["transaction"]["message"]["instructions"]):
        out.append(ins)
        out += inner.get(i, [])
    return out


def logs(row: dict) -> list[str]:
    """The transaction's log lines."""
    return row["meta"].get("logMessages") or []


class Accounts:
    """Token accounts of one transaction: owner, mint and the raw balance before and after."""

    def __init__(self, row: dict) -> None:
        keys = account_keys(row)
        self.owner: dict[str, str] = {}
        self.mint: dict[str, str] = {}
        self.decimals: dict[str, int] = {}
        self.pre: dict[str, int] = {}
        self.post: dict[str, int] = {}
        for name, into in (("preTokenBalances", self.pre), ("postTokenBalances", self.post)):
            for b in row["meta"].get(name) or []:
                address = keys[b["accountIndex"]]
                self.owner.setdefault(address, b["owner"])
                self.mint.setdefault(address, b["mint"])
                self.decimals.setdefault(b["mint"], b["uiTokenAmount"]["decimals"])
                into[address] = int(b["uiTokenAmount"]["amount"])
        for ins in instructions(row):
            parsed = ins.get("parsed")
            info = parsed.get("info", {}) if isinstance(parsed, dict) else {}
            kind = parsed.get("type") if isinstance(parsed, dict) else None
            if ins.get("program") == "spl-token" and kind in INITIALISED:
                self.learn(info.get("account"), info.get("mint"), info.get("owner"))
            elif ins.get("program") == "spl-associated-token-account" and kind in ("create", "createIdempotent"):
                self.learn(info.get("account"), info.get("mint"), info.get("wallet"))

    def learn(self, account: str | None, mint: str | None, owner: str | None) -> None:
        """Remember what an initialisation says about an account, behind what the balances said."""
        if account and mint and owner:
            self.owner.setdefault(account, owner)
            self.mint.setdefault(account, mint)

    def delta(self, owner: str, mint: str) -> tuple[int, int]:
        """The raw balance before and the change, summed over the owner's accounts of the mint."""
        accounts = {a for a, o in self.owner.items() if o == owner and self.mint.get(a) == mint}
        before = sum(self.pre.get(a, 0) for a in accounts)
        return before, sum(self.post.get(a, 0) for a in accounts) - before


def parse_token(ins: dict, acc: Accounts, mint: str) -> tuple | str | None:
    """None for an instruction that is not a token event of `mint`; a reason (str) when it is one that cannot be
    placed; else (from owner, to owner, raw amount, decimals)."""
    parsed = ins.get("parsed")
    if ins.get("program") != "spl-token" or not isinstance(parsed, dict):
        return None
    info = parsed.get("info", {})
    shape = TOKEN_SHAPES.get(parsed.get("type"))
    if shape is None:
        return None
    src = info.get("source") if shape == "move" else info.get("account") if shape == "burn" else None
    dst = info.get("destination") if shape == "move" else info.get("account") if shape == "mint" else None
    found = info.get("mint") or acc.mint.get(src) or acc.mint.get(dst)
    if found is None:
        return "unresolved_token_account"
    if found != mint:
        return None
    ends = (acc.owner.get(src) if src else None, acc.owner.get(dst) if dst else None)
    if (src and ends[0] is None) or (dst and ends[1] is None):
        return "unresolved_token_account"
    amount = info["tokenAmount"] if "tokenAmount" in info else {"amount": info["amount"], "decimals": acc.decimals.get(mint)}
    if amount["decimals"] is None:
        return "no_decimals"
    return ends[0], ends[1], int(amount["amount"]), amount["decimals"]


def token_ops(row: dict, mint: str, skipped: Counter) -> list[Op]:
    """The mint's token events in execution order, owners resolved; what cannot be placed is counted in `skipped`
    (once per reason): unresolved_token_account, no_decimals, zero_amount, self_transfer, owner_change."""
    acc = Accounts(row)
    ops: list[Op] = []
    reasons: set[str] = set()
    for place, ins in enumerate(instructions(row)):
        parsed = ins.get("parsed")
        info = parsed.get("info", {}) if isinstance(parsed, dict) else {}
        if isinstance(parsed, dict) and parsed.get("type") == "setAuthority" \
                and info.get("authorityType") == "accountOwner" and acc.mint.get(info.get("account")) == mint:
            reasons.add("owner_change")
        got = parse_token(ins, acc, mint)
        if isinstance(got, str):
            reasons.add(got)
        elif got is not None:
            source, target, raw, decimals = got
            if raw == 0:
                reasons.add("zero_amount")
            elif source is not None and source == target:
                reasons.add("self_transfer")
            else:
                ops.append(Op(place, source, target, raw, raw / 10 ** decimals))
    skipped.update(reasons)
    return ops


def decode_events(row: dict, skipped: Counter) -> list[Event]:
    """The trade events of pump (TradeEvent) and PumpSwap (BuyEvent, SellEvent) in the log lines, in order; any
    other line is passed over, a short one counted `bad_event`."""
    out: list[Event] = []
    for line in logs(row):
        if not line.startswith("Program data: "):
            continue
        try:
            raw = base64.b64decode(line[14:])
        except ValueError:
            continue
        if raw[:8] == TRADE_EVENT and len(raw) >= 129:
            sol, tokens, is_buy = struct.unpack_from("<QQB", raw, 40)
            out.append(Event("curve", bool(is_buy), tokens, sol, struct.unpack_from("<Q", raw, 113)[0],
                             b58encode(raw[8:40])))
        elif raw[:8] in (BUY_EVENT, SELL_EVENT) and len(raw) >= 8 + 14 * 8 + 32:
            numbers = struct.unpack_from("<14Q", raw, 8)
            out.append(Event("pool", raw[:8] == BUY_EVENT, numbers[1], numbers[12], numbers[6],
                             b58encode(raw[120:152])))
        elif raw[:8] in (TRADE_EVENT, BUY_EVENT, SELL_EVENT):
            skipped["bad_event"] += 1
    return out
