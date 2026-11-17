"""R-059's third amendment, offline: a token Ghost names takes the named caps (count 400, fetch 20,000, 25,000 live
requests a host a day) through `scripts/frontend_named.py`; every other token keeps the page's. The fake chain of
`test_frontlive` (made-up addresses, no chain data)."""
import json
from pathlib import Path

import pytest
from avax_fake import Clock
from test_avax_census import serve
from test_chain_arena import TOKEN, migrated
from test_frontlive import Meta, many_buys, wired

from scripts import frontend_named
from scripts.checks import frontlive


def test_the_named_caps_are_the_rulings_and_the_others_are_read_when_called(monkeypatch: pytest.MonkeyPatch) -> None:
    assert frontlive.caps(named=True) == frontlive.Caps(400, 20_000, 25_000)
    assert frontlive.caps() == frontlive.Caps(60, 2_000, 10_000)
    monkeypatch.setattr(frontlive, "COUNT_CAP", 7)
    assert frontlive.caps().count == 7 and frontlive.caps(named=True).count == 400


def test_a_count_too_large_for_the_page_is_whole_under_a_named_cap(tmp_path: Path,
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    def counting(folder: Path) -> tuple:
        chain = serve(migrated())
        chain.page = 1  # a page a row: six pages
        return (*wired(chain, folder), folder / "live")
    client, blocks, guard, live = counting(tmp_path / "a")
    needed = frontlive.count(client, blocks, guard, live, TOKEN)["spent"]
    monkeypatch.setattr(frontlive, "COUNT_CAP", needed - 1)
    client, blocks, guard, live = counting(tmp_path / "b")
    with pytest.raises(frontlive.LiveError, match=f"too large to count: over {needed - 1} requests"):
        frontlive.count(client, blocks, guard, live, TOKEN)
    client, blocks, guard, live = counting(tmp_path / "c")
    with pytest.raises(frontlive.LiveError, match=f"too large to count: over {needed - 2} requests"):
        frontlive.count(client, blocks, guard, live, TOKEN, frontlive.Caps(needed - 2, 2_000, 10_000))
    client, blocks, guard, live = counting(tmp_path / "d")
    counted = frontlive.count(client, blocks, guard, live, TOKEN, frontlive.Caps(needed, 20_000, 10_000))
    assert counted["spent"] == needed and counted["cap"] == 20_000 and not counted["over"]


def test_a_named_fetch_takes_its_own_fetch_cap_and_says_so_in_the_ledger(tmp_path: Path,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    client, blocks, guard = wired(serve(many_buys()), tmp_path)
    counted = frontlive.count(client, blocks, guard, tmp_path / "live", TOKEN)
    monkeypatch.setattr(frontlive, "FETCH_CAP", counted["spent"] + 4)  # the page's cap would cut it
    named = frontlive.Caps(60, counted["requests"], 10_000)
    found = frontlive.fetch(client, blocks, guard, tmp_path / "live", TOKEN, lambda: 0, limits=named)
    assert (found["truncated"], found["transactions"], found["of"]) == (False, 11, 11)
    line = json.loads((tmp_path / "live/ledger.jsonl").read_text())
    assert line["named"] is True and line["caps"] == list(named) and line["truncated"] is False


def test_the_command_counts_then_fetches_and_resumes_slowly(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    clock = Clock()
    data = tmp_path / "data"
    transport = Meta(serve(migrated()), {TOKEN: "0xc1"})
    base = ["--token", TOKEN, "--data", str(data), "--locks", str(tmp_path / "locks")]
    assert frontend_named.main(base, transport, clock, clock.sleep) == 0
    counted = json.loads(capsys.readouterr().out)
    assert counted["cap"] == 20_000 and counted["transactions"] == 4 and not counted["cached"]
    slept = len(clock.sleeps)
    assert frontend_named.main([*base, "--fetch", "--slow"], transport, clock, clock.sleep) == 0
    found = json.loads(capsys.readouterr().out)
    assert found["named"] == {"named": True, "caps": [400, 20_000, 25_000]} and not found["truncated"]
    assert clock.sleeps[slept:].count(1.0) >= counted["requests"] - counted["spent"]  # a second before each request
    assert (data / "live/avalanche" / TOKEN / frontlive.RECORD).is_file()


def test_the_command_refuses_a_data_folder_in_the_repository_and_a_bad_token(tmp_path: Path) -> None:
    clock = Clock()
    root = Path(frontend_named.ROOT)
    assert frontend_named.main(["--token", TOKEN, "--data", str(root / "x")], Meta(serve(migrated()), {}),
                               clock, clock.sleep) == 2
    assert frontend_named.main(["--token", "LAMBO", "--data", str(tmp_path), "--locks", str(tmp_path / "l")],
                               Meta(serve(migrated()), {}), clock, clock.sleep) == 2
