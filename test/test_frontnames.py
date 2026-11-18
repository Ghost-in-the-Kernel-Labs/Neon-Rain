"""R-059's names (slice (iv)), offline (`scripts/checks/frontnames.py`, `scripts/names.py`): hand-built call data and
instructions (made-up addresses and names, no chain data), the table, the lookup, and the Avalanche census's fetch
over a fake transport."""
import hashlib
import json
import re
from pathlib import Path

import pytest
from avax_fake import Clock

from neonrain.chain import arena, pump
from neonrain.chain.tx import b58encode
from scripts import names as cli
from scripts.checks import avaxclient, frontnames

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "0x" + "11" * 20
OTHER = "0x" + "22" * 20
MINT = "Mint1111111111111111111111111111111111111111"


def abi(selector: str, strings: list[bytes], extra_words: int = 0) -> str:
    """Call data as the launchpad's creates lay it out: the selector, six static words, a head word per string (its
    offset), word 8 and `extra_words` more, then each string, then bytes past the strings (ignored)."""
    head = 32 * (6 + len(strings) + 1 + extra_words)
    words, tail = [(901).to_bytes(32, "big")] * 6, b""
    for raw in strings:
        words.append((head + len(tail)).to_bytes(32, "big"))
        padded = raw + b"\x00" * (-len(raw) % 32)
        tail += len(raw).to_bytes(32, "big") + padded
    words += [(7).to_bytes(32, "big")] * (1 + extra_words)
    return selector + (b"".join(words) + tail + b"trailing-id").hex()


def create_tx(data: str, to: str = arena.LAUNCHPAD) -> dict:
    return {"hash": "0xc1", "to": to, "input": data}


@pytest.mark.parametrize("selector, extra", [("0x30f51a46", 0), ("0xa9b3f3e5", 1)])
def test_both_avalanche_create_methods_give_their_two_strings(selector: str, extra: int) -> None:
    tx = create_tx(abi(selector, ["Rain Coin ☔".encode(), b"RAIN"], extra))
    assert frontnames.avalanche_entry(TOKEN.upper().replace("0X", "0x"), "0xC1", tx) == {
        "address": TOKEN, "tx": "0xc1", "name": "Rain Coin ☔", "symbol": "RAIN"}


def test_markup_in_a_name_is_kept_as_text_never_read() -> None:
    hostile = b"<img src=x onerror=alert(1)>"
    tx = create_tx(abi("0x30f51a46", [hostile, b"</script>"]))
    found = frontnames.avalanche_entry(TOKEN, "0xc1", tx)
    assert (found["name"], found["symbol"]) == (hostile.decode(), "</script>")


@pytest.mark.parametrize("tx, why", [
    (None, "no such transaction"),
    (create_tx(abi("0x30f51a46", [b"A", b"B"]), to=OTHER), "does not call the launchpad"),
    (create_tx(abi("0x12345678", [b"A", b"B"])), "is not a create"),
    (create_tx("0x30f51a46zz"), "not hex"),
    (create_tx(abi("0x30f51a46", [b"A", b"B"])[:10 + 64 * 10]), "runs past the call data"),
    (create_tx("0x30f51a46" + (5).to_bytes(32, "big").hex() * 8), "not a string's offset"),
    (create_tx("0x30f51a46" + (5).to_bytes(32, "big").hex() * 6), "not a string's offset"),
    (create_tx(abi("0x30f51a46", [b"\xff\xfe", b"B"])), "not UTF-8"),
    (create_tx(abi("0x30f51a46", [b"x" * 257, b"B"])), "over 256"),
])
def test_avalanche_call_data_without_a_readable_name_says_why(tx: dict | None, why: str) -> None:
    found = frontnames.avalanche_entry(TOKEN, "0xc1", tx)
    assert found["name"] is None and found["symbol"] is None and why in found["why"]


def borsh(strings: list[bytes]) -> bytes:
    return b"".join(len(s).to_bytes(4, "little") + s for s in strings)


def pump_row(data: bytes, logs: tuple = ("Program log: Instruction: Create",)) -> dict:
    """A jsonParsed transaction holding one pump.fun create instruction with `data`."""
    ins = {"programId": pump.PUMP, "accounts": [MINT, pump.MINT_AUTHORITY, "Curve111"], "data": b58encode(data)}
    return {"transaction": {"signatures": ["Sig1"], "message": {"instructions": [{"programId": "Other"}, ins]}},
            "meta": {"logMessages": list(logs), "innerInstructions": []}}


@pytest.mark.parametrize("method", ["create", "create_v2"])
def test_a_pump_create_gives_its_name_and_symbol(method: str) -> None:
    head = hashlib.sha256(f"global:{method}".encode()).digest()[:8]
    row = pump_row(head + borsh([b"Neon Dog", b"NDOG", b"https://example.invalid/x.json"]) + b"\x01" * 32)
    assert frontnames.pump_entry(row) == {"address": MINT, "tx": "Sig1", "name": "Neon Dog", "symbol": "NDOG"}


def test_a_pump_row_that_is_no_create_or_unreadable_says_so() -> None:
    head = hashlib.sha256(b"global:create").digest()[:8]
    assert frontnames.pump_entry(pump_row(head + borsh([b"A", b"B"]), logs=("Program log: other",))) is None
    assert "not pump.fun's create" in frontnames.pump_entry(pump_row(b"\x00" * 8 + borsh([b"A", b"B"])))["why"]
    assert "ends before" in frontnames.pump_entry(pump_row(head + borsh([b"A"])))["why"]
    assert "runs past" in frontnames.pump_entry(pump_row(head + b"\xff\x00\x00\x00ab"))["why"]


def write_table(data: Path, lines: list[dict]) -> None:
    frontnames.append(frontnames.table(data, "avalanche"), lines)


def test_a_lookup_ignores_case_and_offers_every_address(tmp_path: Path) -> None:
    write_table(tmp_path, [{"address": TOKEN, "tx": "0xc1", "name": "Rain", "symbol": "RAIN"},
                           {"address": OTHER, "tx": "0xc2", "name": "rain", "symbol": "WET"},
                           {"address": "0x" + "33" * 20, "tx": "0xc3", "name": None, "symbol": None, "why": "x"}])
    found = frontnames.lookup(tmp_path, "avalanche", "  RaIn ")
    assert found == {"matches": [{"address": TOKEN, "name": "Rain", "symbol": "RAIN", "live": False},
                                 {"address": OTHER, "name": "rain", "symbol": "WET", "live": False}], "more": 0}
    assert [m["address"] for m in frontnames.lookup(tmp_path, "avalanche", "wet")["matches"]] == [OTHER]
    assert frontnames.lookup(tmp_path, "avalanche", TOKEN.upper()[2:])["matches"] == []  # whole text only
    assert frontnames.lookup(tmp_path, "avalanche", "0x" + "33" * 20)["matches"] == []  # no name, not offered
    assert frontnames.lookup(tmp_path, "avalanche", "")["matches"] == []
    assert frontnames.lookup(tmp_path, "solana", "rain") == {"matches": [], "more": 0}  # no table


def test_the_table_is_read_first_and_live_names_are_marked(tmp_path: Path) -> None:
    write_table(tmp_path, [{"address": TOKEN, "tx": "0xc1", "name": "Rain", "symbol": "RAIN"}])
    live = [{"address": TOKEN, "tx": "0xc1", "name": "Rain", "symbol": "LIVE", "live": True},
            {"address": OTHER, "tx": "0xc2", "name": "RAIN", "symbol": "R2", "live": True}]
    assert frontnames.lookup(tmp_path, "avalanche", "rain", live)["matches"] == [
        {"address": TOKEN, "name": "Rain", "symbol": "RAIN", "live": False},  # the table's line, not the live one
        {"address": OTHER, "name": "RAIN", "symbol": "R2", "live": True}]


def test_a_lookup_shows_at_most_its_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_table(tmp_path, [{"address": f"0x{k:040x}", "tx": f"0x{k}", "name": "Same", "symbol": "S"}
                           for k in range(5)])
    monkeypatch.setattr(frontnames, "SHOWN", 3)
    assert frontnames.lookup(tmp_path, "avalanche", "same")["more"] == 2


def census(data: Path, launches: dict[str, str | None]) -> list[dict]:
    """A census folder of creates (tx -> token; None: no launch line) and its creates as read back."""
    folder = data / "avax/census"
    folder.mkdir(parents=True)
    (folder / "creates.jsonl").write_text("".join(json.dumps({"tx": tx, "block": 1}) + "\n" for tx in launches))
    (folder / "launches.jsonl").write_text("".join(json.dumps({"tx": tx, "token": token, "receipts": []}) + "\n"
                                                   for tx, token in launches.items() if token))
    return frontnames.census_creates(folder)


class Node:
    """A fake RPC answering eth_getTransactionByHash from `txs`, counting what it serves."""

    def __init__(self, txs: dict[str, dict]) -> None:
        self.txs, self.served, self.fail = txs, [], set()

    def __call__(self, method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
        call = json.loads(body)
        assert url == avaxclient.RPC and call["method"] == "eth_getTransactionByHash"
        self.served.append(call["params"][0])
        if call["params"][0] in self.fail:
            self.fail.discard(call["params"][0])
            return 413, b"too large"
        return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": self.txs.get(call["params"][0])}).encode()


def client_of(node: Node, folder: Path) -> avaxclient.Client:
    clock = Clock()
    return avaxclient.Client(node, {"rpc": avaxclient.Limiter(folder, "rpc", clock, clock.sleep)}, clock.sleep)


def test_the_census_names_are_read_once_and_a_rerun_resumes(tmp_path: Path) -> None:
    creates = census(tmp_path, {"0xa1": TOKEN, "0xa2": OTHER, "0xa3": None, "0xa4": "0x" + "44" * 20})
    node = Node({"0xa1": create_tx(abi("0x30f51a46", [b"One", b"ONE"])),
                 "0xa2": create_tx(abi("0xa9b3f3e5", [b"Two", b"TWO"], 1)),
                 "0xa4": create_tx(abi("0x30f51a46", [b"Four", b"FOUR"]), to=OTHER)})
    path = frontnames.table(tmp_path, "avalanche")
    node.fail.add("0xa2")
    with pytest.raises(avaxclient.FetchError, match="413"):
        frontnames.fetch_avalanche(client_of(node, tmp_path / "locks"), creates, path)
    assert [line["tx"] for line in frontnames.read_table(path)] == ["0xa1"]
    counts = frontnames.fetch_avalanche(client_of(node, tmp_path / "locks"), creates, path)
    assert node.served == ["0xa1", "0xa2", "0xa2", "0xa4"]  # 0xa3 has no launch: no request; 0xa1 not again
    assert counts == {"creates": 4, "no_token": 1, "read_now": 2, "in_table": 3, "named": 2,
                      "unnamed": {"the transaction does not call the launchpad itself": 1}}
    assert frontnames.lookup(tmp_path, "avalanche", "two")["matches"][0]["address"] == OTHER


def test_the_cli_counts_first_and_refuses_over_its_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                      capsys: pytest.CaptureFixture) -> None:
    census(tmp_path, {"0xa1": TOKEN, "0xa2": OTHER})
    assert cli.main(["avalanche", "--data", str(tmp_path), "--count"]) == 0
    assert json.loads(capsys.readouterr().out) == {"creates": 2, "requests": 2, "cap": cli.CAP}
    monkeypatch.setattr(cli, "CAP", 1)
    assert cli.main(["avalanche", "--data", str(tmp_path)]) == 2
    assert not frontnames.table(tmp_path, "avalanche").exists()
    assert cli.main(["avalanche", "--data", str(ROOT / "data")]) == 2  # inside the repository


def test_only_the_front_end_names_the_names_folder() -> None:
    names = re.compile(r"""nr-data/names|/\s*["']names["']|["']names/|FOLDER\s*=\s*["']names["']""")
    allowed = {"scripts/checks/frontnames.py", "scripts/checks/frontend.py", "scripts/frontend.py"}
    found = {str(p.relative_to(ROOT)) for folder in ("scripts", "neonrain") for p in (ROOT / folder).rglob("*.py")
             if names.search(p.read_text())}
    assert found <= allowed and "scripts/checks/frontnames.py" in found
    assert frontnames.FOLDER == "names"


def test_the_server_answers_a_name_with_its_addresses(tmp_path: Path) -> None:
    from scripts import frontend as server

    write_table(tmp_path, [{"address": TOKEN, "tx": "0xc1", "name": "Rain", "symbol": "RAIN"}])
    status, body = server.answer(tmp_path, "/api/names", {"network": ["avalanche"], "name": ["rain"]})
    assert status == 200 and body["matches"] == [{"address": TOKEN, "name": "Rain", "symbol": "RAIN", "live": False}]
    assert server.answer(tmp_path, "/api/names", {"network": ["solana"], "name": ["rain"]},
                         solana=True)[1]["matches"] == []
    assert server.answer(tmp_path, "/api/names", {"network": ["ethereum"], "name": ["rain"]})[0] == 404
