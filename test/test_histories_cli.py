"""The holders' histories' command line (scripts/chain/histories.py): its rate option reaches the client (J-168)."""
from pathlib import Path

import pytest

from scripts.chain import histories
from scripts.checks import historyfetch, quoteusd


def test_the_rate_option_reaches_the_client_and_defaults_to_the_old_rate(tmp_path: Path,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[float] = []
    monkeypatch.setattr(historyfetch, "run", lambda fetcher, *rest: seen.append(fetcher.client.per_second) or {})
    base = ["fetch", "--universe", str(tmp_path / "u"), "--windows", "holder", "--out", str(tmp_path / "o")]
    histories.main([*base, "--per-second", "2"])
    histories.main(base)
    assert seen == [2.0, quoteusd.MAX_PER_SECOND]
