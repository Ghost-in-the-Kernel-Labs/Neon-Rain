"""(5)(v)'s Avalanche path (R-058 (3), its third amendment): `avaxt08.assemble` and `scripts/t08.py real --chain
avalanche`, on a census batch, a histories folder, a series and labels made by hand (made-up addresses; never a real
row). One launch L; W1 buys first, then W2. W1's history holds three marked mints of other tokens (three past
positions under every reading); W2's one marked mint and two unmarked ones (one past position in the lower reading,
three in the middle and upper), and a transfer of L from W1 at W1's buy's census key; a labelled address
holds an entry with no rows."""
import hashlib
import json
from pathlib import Path

import polars as pl
import pytest
from test_avaxt08 import store, wallet_rows
from test_chain_arena_history import ROUTER, ZERO, leg, row
from test_t08_real import cli
from tkh_frames import frame, move, swap

from scripts.checks import avaxt08, labelpass, launchfetch, t08_real

C = 1_700_000_000
L = "0x" + "1" * 40
W1, W2 = "0x" + "a1" * 20, "0x" + "a2" * 20
T1, T2, T3 = ("0x" + c * 40 for c in "def")
UNTIL = C + launchfetch.AGE - 1


def census(folder: Path) -> Path:
    """One batch (`batch_0`) and its index: L on its curve, W1's buy at C + 100 and W2's at C + 200, each with its
    mint at its key."""
    venue = f"0xpad:{L}"
    plain = {"launches": [("avalanche", L, C, UNTIL)],
             "venues": [("avalanche", L, venue, "curve", 0, C, "AVAX")],
             "swaps": [swap(C + 100, 2, W1, "buy", 100.0, 30.0, venue, L, "avalanche"),
                       swap(C + 200, 3, W2, "buy", 50.0, 15.0, venue, L, "avalanche")],
             "transfers": [move(C + 100, 2, None, W1, 100.0, L, "avalanche"),
                           move(C + 200, 3, None, W2, 50.0, L, "avalanche")],
             "labels": [("avalanche", "0xpad", "pool")], "creates": [("avalanche", L, "0xcreator", C, 0)]}
    where = folder / "batch_0"
    frames = {name: frame(plain[name], launchfetch.SCHEMAS[name]) for name in launchfetch.SCHEMAS}
    launchfetch.write_window(where, launchfetch.Window(frames, {"launches_found": 1}))
    lines = [f"0\t{n}\t{hashlib.sha256((where / n).read_bytes()).hexdigest()}" for n in launchfetch.FILES]
    (folder / "index.tsv").write_text("".join(line + "\n" for line in lines))
    return folder / "index.tsv"


def entry(who: str, first: int, rows: list[dict]) -> dict:
    return {"wallet": who, "launch_id": L, "first_buy_time": first, "height": first, "index": 2,
            "holder_sampled": False, "history_from": C - 10_000, "capped": False, "rows": rows}


def histories(folder: Path) -> Path:
    def mint(who: str, token: str, n: int, to: str = "0x8315f1eb449dd4b779495c3a0b05e5d194446c6e") -> dict:
        return row([leg(ZERO, who, 1, token=token)], to=to, block=C - 1_000 + n, second=C - 1_000 + n)
    one = entry(W1, C + 100, [mint(W1, T1, 1), mint(W1, T2, 2), mint(W1, T3, 3)])
    handed = row([leg(W1, W2, 2, token=L)], to=ROUTER, block=C + 100, second=C + 100)  # at W1's buy's census key
    two = entry(W2, C + 200, [mint(W2, T1, 4), mint(W2, T2, 5, ROUTER), mint(W2, T3, 6, ROUTER), handed])
    pad = entry("0xpad", C + 300, [])  # a labelled address: left out of the entries, counted
    return store(folder, [[one], [two, pad]], wallet_rows([one, two, pad]))


def paths(tmp_path: Path, series_to: int = UNTIL + 1_000, labels: bool = True) -> dict:
    index = census(tmp_path / "census")
    quote = tmp_path / "quote.parquet"
    frame([("AVAX", t, 20.0) for t in range(C - 3_600, series_to + 1, 3_600)],
          {"quote_asset": pl.String, "time": pl.Int64, "usd": pl.Float64}).write_parquet(quote)
    labelled = tmp_path / "launches_labelled.parquet"
    if labels:
        frames, _ = labelpass.read_batches(tmp_path / "census", index)
        frames.launches.with_columns(end=pl.lit(None, pl.Int64), end_kind=pl.lit("alive"),
                                     price_state=pl.lit("ok")).write_parquet(labelled)
    return {"census": tmp_path / "census", "census_index": index, "histories": histories(tmp_path / "h"),
            "quote_path": quote, "labels_path": labelled}


def test_the_lower_reading_scores_w1_only_and_the_middle_both(tmp_path: Path) -> None:
    given = paths(tmp_path)
    lower = avaxt08.assemble(**given)
    assert (lower["chain"], lower["reading"], lower["rule"], lower["batches"], lower["all_launches"]) == (
        "avalanche", "lower", "all", 1, 1)
    assert lower["refused"] == [] and lower["left_out"] == lower["market_left_out"] == {
        "launch_not_in_market": 0, "labelled_address": 1}
    assert lower["market"]["uncapped"] == {"entries": 2, "scored": 1, "launches": 1, "wallets": 1, "median_past": 3.0}
    assert lower["before_labels"] == lower["market"]
    assert lower["decoded"] == {"buy": 4, "census_match:transfer": 1, "entries": 3, "rows": 7, "trade_buy": 4,
                                "transfer": 1, "unmarked_mint": 2}
    assert lower["contract_swaps"] == lower["market_contract_swaps"] == {"swaps": 0, "of": 2, "share": 0.0,
                                                                          "latest_age": None}
    middle = avaxt08.assemble(**given, reading="middle")
    assert middle["reading"] == "middle" and middle["market"]["uncapped"]["scored"] == 2


def test_without_labels_or_a_whole_series_it_counts_before_the_labels_and_refuses(tmp_path: Path) -> None:
    given = paths(tmp_path, series_to=C + 3_600, labels=False)
    report = avaxt08.assemble(**given)
    assert report["refused"] == [t08_real.NO_LABELS, f"the AVAX/USD series spans {C - 3_600} to {C + 3_600}, the "
                                 f"universe's launches {C} to {UNTIL}: the series is not complete (R-052 (B) 11)"]
    assert "market" not in report and report["before_labels"]["uncapped"]["scored"] == 1
    given["quote_path"].unlink()
    assert "series spans empty" in avaxt08.assemble(**given)["refused"][1]


def test_a_census_file_off_its_hash_is_refused(tmp_path: Path) -> None:
    given = paths(tmp_path)
    (tmp_path / "census" / "batch_0" / "counts.json").write_text(json.dumps({"launches_found": 2}))
    with pytest.raises(launchfetch.FetchError, match="batch_0/counts.json"):
        avaxt08.assemble(**given)


def args_of(given: dict, more: tuple[str, ...] = ()) -> list[str]:
    return ["real", "--chain", "avalanche", "--census", str(given["census"]), "--census-index",
            str(given["census_index"]), "--histories", str(given["histories"]), "--quote", str(given["quote_path"]),
            "--labels", str(given["labels_path"]), *more]


def test_the_command_prints_the_counts_and_never_runs(tmp_path: Path, capsys: pytest.CaptureFixture,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    module, given = cli(), paths(tmp_path)
    monkeypatch.setattr(t08_real, "run_once", lambda *a, **k: pytest.fail("T-08 ran"))
    assert module.main(args_of(given, ("--reading", "middle"))) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["reading"] == "middle" and out["market"]["uncapped"]["scored"] == 2
    assert module.main(args_of(given)) == 0 and json.loads(capsys.readouterr().out)["reading"] == "lower"
    assert module.main(args_of(given, ("--run", "--trials", str(tmp_path / "t.tsv")))) == 2
    assert capsys.readouterr().err == ("refused: no T-08 trial on Avalanche before T-08's Solana line (R-051, R-056; "
                                       "R-058 (5))\n")


def test_the_command_refuses_without_the_census_and_on_a_refused_assembly(tmp_path: Path,
                                                                         capsys: pytest.CaptureFixture) -> None:
    module, given = cli(), paths(tmp_path, labels=False)
    bare = ["real", "--chain", "avalanche", "--histories", str(tmp_path), "--quote", str(tmp_path / "q")]
    for extra in ([], ["--census", str(tmp_path)], ["--census-index", str(tmp_path)]):
        assert module.main([*bare, *extra]) == 2
        assert capsys.readouterr().err == "refused: Avalanche's real assembly needs --census and --census-index\n"
    assert module.main(args_of(given)) == 1
    assert json.loads(capsys.readouterr().out)["refused"] == [t08_real.NO_LABELS]
    (tmp_path / "h" / "wallets.parquet").write_bytes(b"x")
    assert module.main(args_of(given)) == 1
    err = capsys.readouterr().err
    assert err.startswith("refused: ") and "wallets.parquet is missing or does not match its hash" in err


@pytest.mark.parametrize("error", [labelpass.CatchError({"0xq": 1}), launchfetch.FetchError("caught")])
def test_a_caught_mint_or_a_fetch_error_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture,
                                                   monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    module = cli()

    def raises(census: Path, census_index: Path, histories: Path, quote: Path, labels: Path, reading: str) -> dict:
        raise error
    monkeypatch.setattr(avaxt08, "assemble", raises)
    assert module.main(args_of(paths(tmp_path))) == 1
    assert capsys.readouterr().err == f"refused: {error}\n"


def test_solanas_path_needs_its_windows(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert cli().main(["real", "--histories", str(tmp_path), "--quote", str(tmp_path / "q")]) == 2
    assert capsys.readouterr().err == "refused: Solana's real assembly needs --windows\n"
