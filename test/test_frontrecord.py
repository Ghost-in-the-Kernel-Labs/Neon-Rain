"""R-059's record at a moment (slice (v)), offline (`scripts/checks/frontrecord.py`): a hand-made record in a
temporary folder (made-up hashes and numbers), and the repository's own record, which has no token trial yet."""
import json
from datetime import datetime, timezone
from pathlib import Path

from neonrain.harness.trials import HEADER
from scripts import frontend as cli
from scripts.checks import frontrecord as r

ROOT = Path(__file__).resolve().parents[1]
T08, T07, DRAFT = "aaaaaaaaaaaaaaa1", "bbbbbbbbbbbbbbb2", "ccccccccccccccc3"
TOKEN = "Mint1111111111111111111111111111111111111111"


def at(day: str, hour: int = 12) -> int:
    """A Unix second on a UTC day."""
    return int(datetime.fromisoformat(f"{day}T{hour:02d}:00:00").replace(tzinfo=timezone.utc).timestamp())


def line(config: str, day: str, metric: str, mean: str, so_far: int = 0) -> str:
    return "\t".join([config, day, "86400", metric, mean, "folds: x; groups: y", str(so_far), "launches=232"])


def write_record(root: Path) -> None:
    """RESULTS with T-08 citing T08's hash and T-07 citing T07's; three token lines and a draft; an equity line."""
    (root / "docs").mkdir()
    (root / "harness/token_goldens").mkdir(parents=True)
    (root / r.RESULTS).write_text(f"# Results\n\n## Baselines\n\n`{DRAFT}` cited outside the token sections\n\n"
                                  f"## T-08: own history (written before the run)\n\nRun (b): `{T08}`.\n\n"
                                  f"## T-07: aggregates\n\nRun (b): `{T07}`.\n\n## The network (phase 4)\n")
    (root / r.TOKEN_TRIALS).write_text("\n".join([HEADER, line(T08, "2026-12-01", "LSS_holder_own", "0.031"),
                                                  line(T07, "2026-12-03", "BSS_top_agg", "-0.004"),
                                                  line(DRAFT, "2026-11-30", "LS_holder", "0.7"),
                                                  line(T08, "not-a-day", "LS_holder", "0.6")]) + "\n")
    (root / r.EQUITY_TRIALS).write_text("\n".join([HEADER, line("dddddddddddddddd", "2026-10-27", "IC", "0.01")]) + "\n")
    (root / r.GOLDENS).write_text(json.dumps({"config": {"data_manifest": {"synthetic": "seed-9006"}}}))


def test_the_token_has_no_measurement_and_the_page_is_told_why(tmp_path: Path) -> None:
    write_record(tmp_path)
    found = r.record(tmp_path, "solana", f" {TOKEN} ")
    assert found["token"] == TOKEN and found["token_measurements"] == []
    assert found["token_message"] == "no measurement on record for this token at this moment"
    assert "names no token" in found["why"]


def test_the_network_record_is_the_cited_token_lines_whole_by_the_moment(tmp_path: Path) -> None:
    write_record(tmp_path)
    every = r.record(tmp_path, "solana", TOKEN)
    assert [(m["section"], m["metric"], m["mean"]) for m in every["network_measurements"]] == [
        ("T-08", "LSS_holder_own", "0.031"), ("T-07", "BSS_top_agg", "-0.004"), ("T-08", "LS_holder", "0.6")]
    assert every["network_message"] is None and every["uncited_lines"] == 1 and every["equity_lines"] == 1
    assert [s["id"] for s in every["sections"]] == ["T-08", "T-07"] and every["sections"][0]["cited_hashes"] == 1
    assert every["goldens"].startswith("the token goldens are a synthetic market's (synthetic seed-9006)")
    on_the_day = r.record(tmp_path, "solana", TOKEN, at("2026-12-01", 23))  # written that day: not yet whole
    assert on_the_day["network_measurements"] == [] and on_the_day["lines_until"] == "2026-11-30"
    assert on_the_day["network_message"] == "no measurement on record for solana at this moment"
    next_day = r.record(tmp_path, "solana", TOKEN, at("2026-12-02", 0))
    assert [m["metric"] for m in next_day["network_measurements"]] == ["LSS_holder_own"]  # a bad date never is
    assert next_day["uncited_lines"] == 1  # the draft of 2026-11-30


def test_another_network_has_none_of_solanas_record(tmp_path: Path) -> None:
    write_record(tmp_path)
    found = r.record(tmp_path, "avalanche", "0x" + "11" * 20)
    assert found["network_measurements"] == [] and found["sections"] == []
    assert found["network_message"] == "no measurement on record for avalanche at this moment"


def test_an_empty_record_says_so(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / r.RESULTS).write_text("# Results\n")
    found = r.record(tmp_path, "solana", TOKEN, 0)
    assert found["absent"] is False and found["token_message"] == r.NO_MEASUREMENT
    assert found["network_measurements"] == [] and found["equity_lines"] == 0 and found["sections"] == []
    assert found["goldens"] == "no token goldens on record"


def test_without_the_record_it_is_not_in_this_package(tmp_path: Path) -> None:
    """The exported viewer carries no record: the page is told so, with no traceback, and no record key is made up."""
    assert not r.held(tmp_path)
    found = r.record(tmp_path, "avalanche", " 0x" + "11" * 20 + " ", 7)
    assert found == {"network": "avalanche", "token": "0x" + "11" * 20, "as_of": 7, "absent": True,
                     "message": r.NOT_HERE}
    status, body = cli.answer(tmp_path, "/api/record", {"network": ["avalanche"], "token": ["0x" + "11" * 20]})
    assert status == 200 and body["absent"] is False  # the repository's own record, as the server reads it
    for name in (r.RESULTS, r.TOKEN_TRIALS, r.EQUITY_TRIALS, r.GOLDENS):
        alone = tmp_path / name.replace("/", "_")
        (alone / name).parent.mkdir(parents=True)
        (alone / name).write_text("{}" if name == r.GOLDENS else "")
        assert r.held(alone), name
    page = cli.PAGE.read_text()
    assert "r.absent" in page and "r.message" in page


def test_the_repository_record_has_no_token_trial_yet() -> None:
    found = r.record(ROOT, "solana", TOKEN)
    assert not (ROOT / r.TOKEN_TRIALS).exists()  # trials_so_far 0: when this fails, the page has lines to show
    assert found["network_measurements"] == [] and found["uncited_lines"] == 0
    assert [s["id"] for s in found["sections"]] == ["T-08", "T-07"] and found["equity_lines"] > 0
    assert "synthetic" in found["goldens"]


def test_the_server_answers_the_record(tmp_path: Path) -> None:
    status, body = cli.answer(tmp_path, "/api/record", {"network": ["solana"], "token": [TOKEN], "as_of": ["5"]},
                              solana=True)
    assert status == 200 and body["token_message"] == r.NO_MEASUREMENT and body["as_of"] == 5
    assert cli.answer(tmp_path, "/api/record", {"network": ["ethereum"], "token": [TOKEN]})[0] == 404
    assert cli.answer(tmp_path, "/api/record", {"network": ["solana"], "token": [TOKEN], "as_of": ["x"]},
                      solana=True)[0] == 400
