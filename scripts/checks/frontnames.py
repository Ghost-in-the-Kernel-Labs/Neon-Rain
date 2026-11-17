"""The front end's names (R-059 as amended, (5); slice (iv)): a token's name and symbol decoded from its create's call
data, kept in a viewing table outside the repository, `<data>/names/<network>.jsonl`, and looked up by the page.

A name is untrusted chain text: it is decoded, never interpreted, kept as JSON and shown by the page as text only
(`textContent`); it is not unique and never the identity: a lookup returns every address whose name or symbol equals
the text asked (case ignored), and the page offers them for a choice.

The decoders, pure:
  * Avalanche (`avalanche_entry`): the launchpad's two create methods (`arena.py`'s `0x30f51a46` and `0xa9b3f3e5`,
    whose strings it leaves unread) both hold six static words first (curve parameters and an address, not read),
    then the name's and the symbol's ABI offsets as head words 6 and 7 (each to a length and its bytes); word 8 and,
    for `0xa9b3f3e5`, word 9 (its tuple's offset) are not read; bytes past the strings are ignored. Read from two
    creates, one of each method (J-143), then held by the census's names. The transaction
    (`eth_getTransactionByHash`) must call the launchpad itself, else its input is another contract's: no name.
  * Solana (`pump_entry`): pump.fun's create instruction (`pump.find_create`'s), its data an Anchor discriminator of
    `create` or `create_v2` and then Borsh strings, name and symbol first (a u32 length, little-endian, and the bytes).
A string that is not UTF-8, longer than MAX_BYTES, or outside the data is no name; the entry says why.

The table: one JSON line per create read, `{address, tx, name, symbol}` or with `why` and no name; written by
appending (a cut last line repaired first), so a fetch resumes at the creates not yet in it. Only `scripts/names.py`
writes it, for launches of the census or the universe; a live launch keeps its name in its own live folder
(`frontlive.NAME`; R-059's amendment on a live launch's name), and the lookup reads the table first, then those. This module and the front
end's two others are the only ones naming the names folder (`test_frontnames`)."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from pathlib import Path

from neonrain.chain import arena, pump
from neonrain.chain.tx import b58decode, instructions
from scripts.checks import avaxclient

FOLDER = "names"  # under the data folder; read and written by the front end only
SELECTORS = ("0x30f51a46", "0xa9b3f3e5")  # the launchpad's create methods (NR-F-19)
NAME_WORD, SYMBOL_WORD = 6, 7  # the head words holding the two strings' offsets, in both methods
PUMP_CREATES = tuple(hashlib.sha256(f"global:{name}".encode()).digest()[:8] for name in ("create", "create_v2"))
MAX_BYTES = 256  # a longer string is no name (pump.fun's are at most 32)
SHOWN = 50  # a lookup's addresses at most


class NoName(ValueError):
    """Call data that holds no readable name; the message says why."""


def table(data: Path, network: str) -> Path:
    """The names table of a network under the data folder."""
    return data / FOLDER / f"{network}.jsonl"


def text(raw: bytes) -> str:
    """A chain string as text, else NoName."""
    if len(raw) > MAX_BYTES:
        raise NoName(f"a string of {len(raw)} bytes, over {MAX_BYTES}")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise NoName("a string that is not UTF-8") from error


def abi_string(args: bytes, word: int) -> str:
    """The ABI string whose offset is head word `word` of `args`."""
    offset = int.from_bytes(args[32 * word:32 * word + 32], "big")
    if len(args) < 32 * word + 32 or offset % 32 or offset + 32 > len(args):
        raise NoName(f"head word {word} is not a string's offset")
    size = int.from_bytes(args[offset:offset + 32], "big")
    if offset + 32 + size > len(args):
        raise NoName(f"string {word} runs past the call data")
    return text(args[offset + 32:offset + 32 + size])


def avalanche_names(tx: dict) -> tuple[str, str]:
    """(name, symbol) of a launchpad create transaction (`eth_getTransactionByHash`'s result), else NoName."""
    if str(tx.get("to") or "").lower() != arena.LAUNCHPAD:
        raise NoName("the transaction does not call the launchpad itself")
    data = str(tx.get("input") or "").lower()
    if data[:10] not in SELECTORS:
        raise NoName(f"method {data[:10]!r} is not a create")
    try:
        args = bytes.fromhex(data[10:])
    except ValueError as error:
        raise NoName("call data that is not hex") from error
    return abi_string(args, NAME_WORD), abi_string(args, SYMBOL_WORD)


def entry(address: str, tx: str, read: Callable[[], tuple[str, str]]) -> dict:
    """A table line: the names `read` gives, or no name and why."""
    try:
        name, symbol = read()
    except NoName as error:
        return {"address": address, "tx": tx, "name": None, "symbol": None, "why": str(error)}
    return {"address": address, "tx": tx, "name": name, "symbol": symbol}


def avalanche_entry(token: str, tx_hash: str, tx: dict | None) -> dict:
    """The table line of an Avalanche create: its token, transaction and names (or why none)."""
    def read() -> tuple[str, str]:
        if not tx:
            raise NoName("no such transaction")
        return avalanche_names(tx)
    return entry(token.lower(), tx_hash.lower(), read)


def borsh_strings(data: bytes, count: int) -> list[str]:
    """The first `count` Borsh strings of `data`."""
    found, at = [], 0
    for _ in range(count):
        if at + 4 > len(data):
            raise NoName("the instruction data ends before its strings")
        size = int.from_bytes(data[at:at + 4], "little")
        if at + 4 + size > len(data):
            raise NoName("a string runs past the instruction data")
        found.append(text(data[at + 4:at + 4 + size]))
        at += 4 + size
    return found


def pump_entry(row: dict) -> dict | None:
    """The table line of a pump.fun create transaction (a `getTransaction` row, jsonParsed), None when it is no create."""
    create = pump.find_create(row)
    if create is None:
        return None
    signature = row["transaction"]["signatures"][0]
    ins = next(i for i in instructions(row) if i.get("programId") == pump.PUMP
               and (i.get("accounts") or [None])[0] == create.mint)

    def read() -> tuple[str, str]:
        try:
            data = b58decode(ins.get("data") or "")
        except ValueError as error:
            raise NoName("instruction data that is not base58") from error
        if data[:8] not in PUMP_CREATES:
            raise NoName("the instruction is not pump.fun's create")
        name, symbol = borsh_strings(data[8:], 2)
        return name, symbol
    return entry(create.mint, signature, read)


def read_table(path: Path) -> Iterator[dict]:
    """The table's lines, a cut last line skipped; none when there is no table."""
    if not path.is_file():
        return
    with path.open() as handle:
        for line in handle:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def append(path: Path, lines: list[dict]) -> None:
    """Lines added to the table (a cut last line repaired first)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    avaxclient.repair_tail(path)
    with path.open("a") as handle:
        for line in lines:
            handle.write(json.dumps(line, ensure_ascii=False) + "\n")
            handle.flush()


def lookup(data: Path, network: str, asked: str, live: list[dict] = ()) -> dict:
    """The addresses whose name or symbol is `asked`, or the address itself (case ignored), at most SHOWN, by
    address: `{matches: [{address, name, symbol, live}], more}`. The names table is read first, then `live` (the live
    folders' names, `frontlive.live_names`), which never replaces a table line and is marked `live`. A name is never
    the identity: every match is offered."""
    wanted = asked.strip().casefold()
    found: dict[str, dict] = {}
    lines = [*read_table(table(data, network)), *live] if wanted else []
    for line in lines:
        names = [str(line.get(k) or "").casefold() for k in ("name", "symbol")]
        if line.get("name") is not None and line["address"] not in found and \
                wanted in (*names, str(line.get("address")).casefold()):
            found[line["address"]] = {**{k: line[k] for k in ("address", "name", "symbol")},
                                      "live": line.get("live") is True}
    rows = [found[a] for a in sorted(found)]
    return {"matches": rows[:SHOWN], "more": max(len(rows) - SHOWN, 0)}


def census_creates(census: Path) -> list[dict]:
    """The Avalanche census's creates in its order (`creates.jsonl`), each with its token from `launches.jsonl`
    (None when the census has no launch of it)."""
    tokens = {}
    with (census / "launches.jsonl").open() as handle:
        for line in handle:
            try:
                launch = json.loads(line)
            except ValueError:
                continue
            tokens[launch["tx"].lower()] = launch["token"].lower()
    with (census / "creates.jsonl").open() as handle:
        creates = [json.loads(line)["tx"].lower() for line in handle if line.strip()]
    return [{"tx": tx, "token": tokens.get(tx)} for tx in creates]


def to_read(creates: list[dict], path: Path) -> list[dict]:
    """The creates with a token whose transaction the table does not hold yet: one request each."""
    done = {line.get("tx") for line in read_table(path)}
    return [c for c in creates if c["token"] and c["tx"] not in done]


def fetch_avalanche(client: avaxclient.Client, creates: list[dict], path: Path,
                    progress: Callable[[int, int], None] = lambda done, of: None) -> dict:
    """Each create not yet in the table read (one `eth_getTransactionByHash`) and its line appended as read;
    the counts of this run and of the table."""
    wanted = to_read(creates, path)
    for done, create in enumerate(wanted, 1):
        found = client.rpc("eth_getTransactionByHash", [create["tx"]])
        append(path, [avalanche_entry(create["token"], create["tx"], found if isinstance(found, dict) else None)])
        progress(done, len(wanted))
    every = {line["tx"]: line for line in read_table(path)}
    why: dict[str, int] = {}
    for line in every.values():
        if line.get("name") is None:
            why[line.get("why", "")] = why.get(line.get("why", ""), 0) + 1
    return {"creates": len(creates), "no_token": sum(not c["token"] for c in creates), "read_now": len(wanted),
            "in_table": len(every), "named": len(every) - sum(why.values()), "unnamed": why}
