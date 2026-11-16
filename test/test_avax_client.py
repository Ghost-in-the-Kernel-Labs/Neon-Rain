"""TODO 10.8 steps 4 to 6: R-056's limiter and the header search, offline (`scripts/checks/avaxclient.py`)."""
from pathlib import Path

import pytest
from avax_fake import Chain, Clock, client

from scripts.checks import avaxclient


def test_two_processes_sharing_the_lock_folder_go_at_two_a_second_together(tmp_path: Path) -> None:
    clock = Clock()
    one = avaxclient.Limiter(tmp_path, "rpc", clock, clock.sleep)
    two = avaxclient.Limiter(tmp_path, "rpc", clock, clock.sleep)
    for limiter in (one, two, one, two):
        limiter.acquire()
    assert clock.sleeps == [0.5, 0.5, 0.5]
    other = avaxclient.Limiter(tmp_path, "data", clock, clock.sleep)
    other.acquire()
    assert clock.sleeps == [0.5, 0.5, 0.5]  # another host has its own rate


def test_a_429_backs_off_doubling_from_one_second_to_sixty(tmp_path: Path) -> None:
    chain = Chain(lambda b: 1_000 + b, 10)
    chain.fail = [429] * 9
    waits: list[float] = []
    clock = Clock()
    made = client(chain, tmp_path, clock)
    made.sleep = waits.append
    assert made.rpc("eth_getBlockByNumber", ["latest", False])["number"] == hex(10)
    assert waits == [1, 2, 4, 8, 16, 32, 60, 60, 60]
    assert made.requests["rpc"] == 10 and made.statuses == {429: 9, 200: 1}


def test_a_request_failing_every_try_fails_for_good(tmp_path: Path) -> None:
    chain = Chain(lambda b: b, 10)
    chain.fail = [503] * avaxclient.MAX_TRIES
    made = client(chain, tmp_path)
    made.sleep = lambda s: None
    with pytest.raises(avaxclient.FetchError, match="503"):
        made.rpc("eth_getBlockByNumber", ["latest", False])


def test_past_fifteen_percent_of_a_thousand_429s_the_host_goes_one_a_second(tmp_path: Path) -> None:
    clock = Clock()
    limiter = avaxclient.Limiter(tmp_path, "rpc", clock, clock.sleep)
    for status in [429] * 150 + [200] * 850:
        limiter.report(status)
    assert not limiter.read()["slow"]
    limiter.report(429)  # the window slides: the oldest 429 leaves as this one enters
    assert limiter.read()["recent"].count("1") == 150 and not limiter.read()["slow"]
    for _ in range(151):
        limiter.report(429)
    assert limiter.read()["slow"]
    limiter.acquire()
    limiter.acquire()
    assert clock.sleeps[-1] == 1.0
    for _ in range(1000):
        limiter.report(200)
    assert limiter.read()["slow"]  # for the rest of the run


def test_the_data_api_stops_at_its_daily_cap_and_starts_again_the_next_day(tmp_path: Path) -> None:
    clock = Clock(86400 * 20_000 + 10)
    limiter = avaxclient.Limiter(tmp_path, "data", clock, clock.sleep, daily_cap=3)
    for _ in range(3):
        limiter.acquire()
    with pytest.raises(avaxclient.DailyCap):
        limiter.acquire()
    clock.now = 86400 * 20_001
    limiter.acquire()
    assert limiter.read()["count"] == 1


def test_the_first_block_at_a_second_is_found_where_blocks_share_seconds(tmp_path: Path) -> None:
    seconds = [1_000 + (b * 106) // 100 for b in range(500_000)]  # about 1.06 s a block: some seconds hold two
    chain = Chain(lambda b: seconds[b], len(seconds) - 1)
    blocks = avaxclient.Blocks(client(chain, tmp_path))
    for target in (1_000 + 12_345, 1_000 + 400_000, 1_000 + 400_001, 1_000 + 7):
        found = blocks.first_at(target)
        assert seconds[found] >= target and seconds[found - 1] < target
    asked = len(chain.served)
    assert blocks.first_at(1_000 + 400_001) == blocks.first_at(1_000 + 400_001)
    assert len(chain.served) == asked  # cached
    with pytest.raises(avaxclient.FetchError, match="head"):
        blocks.first_at(seconds[-1] + 1)


def test_a_part_line_left_by_a_stop_is_cut(tmp_path: Path) -> None:
    path = tmp_path / "x.jsonl"
    path.write_text('{"a": 1}\n{"b": ')
    assert avaxclient.repair_tail(path) == 6
    assert path.read_text() == '{"a": 1}\n'
    assert avaxclient.repair_tail(path) == 0 and avaxclient.repair_tail(tmp_path / "none") == 0
