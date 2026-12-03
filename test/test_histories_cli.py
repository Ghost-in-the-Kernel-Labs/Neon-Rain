"""The holders' histories' command line (scripts/chain/histories.py): its rate and route options reach the client
(J-168)."""
from pathlib import Path

import pytest

from scripts.chain import histories, quote_usd
from scripts.checks import historyfetch, quoteusd


def test_the_rate_option_reaches_the_client_and_defaults_to_the_old_rate(tmp_path: Path,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[float] = []
    monkeypatch.setattr(historyfetch, "run", lambda fetcher, *rest: seen.append(fetcher.client.per_second) or {})
    base = ["fetch", "--universe", str(tmp_path / "u"), "--windows", "holder", "--out", str(tmp_path / "o")]
    histories.main([*base, "--per-second", "2"])
    histories.main(base)
    assert seen == [2.0, quoteusd.MAX_PER_SECOND]


def test_the_route_option_picks_the_address_and_its_rate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, float]] = []
    monkeypatch.setattr(historyfetch, "run",
                        lambda fetcher, *rest: seen.append((fetcher.client.url, fetcher.client.per_second)) or {})
    base = ["fetch", "--universe", str(tmp_path / "u"), "--windows", "holder", "--out", str(tmp_path / "o")]
    histories.main([*base, "--route", "alchemy"])
    histories.main([*base, "--route", "alchemy", "--per-second", "5"])
    histories.main([*base, "--route", "helius"])
    assert seen == [(quote_usd.ALCHEMY_URL, quote_usd.ALCHEMY_PER_SECOND), (quote_usd.ALCHEMY_URL, 5.0),
                    (quoteusd.URL, quoteusd.MAX_PER_SECOND)]
