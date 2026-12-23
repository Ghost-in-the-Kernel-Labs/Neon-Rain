"""T-16's new windows, credit stop, assembly, one write and CLI (scripts/checks/t16_fetch.py, t16_real.py, R-067).
Hand-built fixtures; no real data, no network."""
import importlib.util
import json
from datetime import date
from pathlib import Path
from types import ModuleType

import polars as pl
import pytest

from neonrain.chain.windows import windows
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import TokenMarket
from scripts.checks import labelpass, launchfetch, quoteusd, t07_real, t08_real, t15, t15_real, t16, t16_fetch, t16_real
from test_t08_real import CREATED, ROOT
from test_t08_real_assembly import stored
from test_t15 import DAY, at, market, rows

__all__ = ["market"]  # the module's fixture
LIVE = {"L1": [100, 3_630, 4_000], "L2": [100, 3_629]}
NEW, HIGH = t16.METRICS


def test_the_windows_are_the_three_seeds_in_fetch_order() -> None:
    found = t16_fetch.table()
    assert found.height == 105 and found["day_index"].to_list() == list(range(105))
    for k in range(3):
        own = windows(f"neon-rain-T-16-{k + 1}", "2026-11-05", 35)
        assert found[35 * k:35 * k + 35].drop("day_index").equals(own.drop("day_index"))
    assert found["start"].min() >= t16.FIRST_NEW and found["end"].max() <= t16.FIRST_NEW + 35 * DAY
    ordered = found.sort("start")
    assert (ordered["start"][1:] >= ordered["end"][:-1]).all()  # no launch is in two windows


def test_a_page_costs_ten_credits_a_hundred_rounded_up() -> None:
    assert [t16_fetch.credits_of(n) for n in (0, 1, 100, 101, 250, 1000)] == [10, 10, 10, 20, 30, 100]


def capped(ledger: Path, sent: list) -> t16_fetch.Capped:
    reply = json.dumps({"result": {"data": [{}] * 100, "paginationToken": "next"}}).encode()
    client = quoteusd.Client(lambda *a: sent.append(a) or (200, reply), lambda: 0.0, lambda s: None)
    return t16_fetch.Capped(client, lambda s: None, ledger)


def test_the_fetch_stops_at_the_cap_across_processes(tmp_path: Path) -> None:
    ledger, sent = tmp_path / "credits.txt", []
    first = capped(ledger, sent)
    assert first.spent() == 0 and t16_fetch.CREDIT_CAP == 400_000
    assert first.page("a", 0, 1, None) == ([{}] * 100, "next") and first.spent() == 10
    ledger.write_text("399990\n")
    again = capped(ledger, sent)
    again.page("a", 0, 1, "next")
    assert again.spent() == 400_000 and len(sent) == 2 and b'"next"' in sent[1][3]
    with pytest.raises(launchfetch.FetchError, match=r"^stopped at 400000 Helius credits, the cap of 400000 \(R-067 "
                                                     r"\(5\)\): ask Ghost before going on$"):
        again.page("a", 0, 1, "next")
    assert len(sent) == 2 and again.spent() == 400_000


def test_a_page_is_asked_as_given_and_retried_with_the_sleep(tmp_path: Path) -> None:
    sent, slept, answers = [], [], [(500, b"no"), (200, b'{"result": {"data": [{}]}}')]
    client = quoteusd.Client(lambda *a: sent.append(json.loads(a[3])["params"]) or answers.pop(0), lambda: 0.0,
                             lambda s: None)
    fetcher = t16_fetch.Capped(client, slept.append, tmp_path / "credits.txt")
    assert fetcher.page("mint", 5, 9, None) == ([{}], None) and slept == [1.0] and fetcher.spent() == 10
    assert sent[1][0] == "mint" and sent[1][1]["filters"]["blockTime"] == {"gte": 5, "lt": 9}


def series(seconds: list[int], usd: float) -> pl.DataFrame:
    return pl.DataFrame({"quote_asset": ["SOL"] * len(seconds), "time": seconds, "usd": [usd] * len(seconds)})


def test_the_joined_series_keeps_the_old_rows_where_both_have_one() -> None:
    found = t16_real.joined(series([1, 2, 3], 1.0), series([2, 3, 4, 5], 2.0))
    assert list(zip(found["time"], found["usd"])) == [(1, 1.0), (2, 1.0), (3, 1.0), (4, 2.0), (5, 2.0)]


def test_prepare_labels_whole_windows_on_a_series_that_covers_them(tmp_path: Path,
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    folder, _, quote_path, _ = stored(tmp_path)
    out, late = tmp_path / "made" / "new", tmp_path / "late.parquet"
    whole = labelpass.read_quote(quote_path)
    whole.tail(1).with_columns(time=pl.col("time") + 1).write_parquet(late)
    with pytest.raises(t08_real.NotReady, match="^T-16: 1 of 105 windows are fetched$"):
        t16_real.prepare(folder, quote_path, late, out)
    monkeypatch.setattr(t16_fetch, "table", lambda: pl.DataFrame({"day_index": [0]}))
    found = t16_real.prepare(folder, quote_path, late, out)
    labelled = pl.read_parquet(out / "launches_labelled.parquet")
    want = labelpass.label(labelpass.read_windows(folder), t16_real.joined(whole, labelpass.read_quote(late)))
    assert labelled.equals(want.launches) and pl.read_parquet(out / "quote.parquet").height == whole.height + 1
    assert found == {"windows": 1, "launches": labelled.height, "priced": (labelled["price_state"] == "ok").sum()}
    assert t16_real.prepare(folder, quote_path, late, out) == found
    short = tmp_path / "short.parquet"
    whole.head(1).write_parquet(short)
    with pytest.raises(t08_real.NotReady, match="^T-16: the SOL/USD series spans"):
        t16_real.prepare(folder, short, short, tmp_path / "none")
    assert not (tmp_path / "none").exists()


def given(market: TokenMarket, cells: pl.DataFrame | None = None) -> t15_real.Base:
    cells = (at(LIVE) if cells is None else cells).with_columns(y_top=pl.lit(1), y_bot=pl.lit(0))
    return t15_real.Base(market, cells, t15.live_rows(cells, t15.activity(market, cells)), 19)


# L1 prints at 1, 2 and 3 SOL; a print after the cell must not lower its share of the high
def test_the_share_of_the_high_sees_only_prints_up_to_the_cell(market: TokenMarket) -> None:
    fall = market.swaps.with_columns(quote_amount=pl.when(pl.col("time") == CREATED + 4_000).then(50.0)
                                     .otherwise(pl.col("quote_amount")))
    found = t16_real.of_high(market._replace(swaps=fall), at({"L1": [30, 100, 4_000], "L2": [100]}))
    assert {(ln, t - CREATED): v for _, ln, t, v in found.iter_rows()} == {
        ("L1", 30): 1.0, ("L1", 100): 1.0, ("L1", 4_000): 0.25, ("L2", 100): 1.0}
    assert t16_real.of_high(market, at({"L1": [100]}))["launch_id"].to_list() == ["L1"]


def test_the_holder_inputs_join_the_live_rows(market: TokenMarket) -> None:
    found, held = t16_real.with_holders(given(market))
    assert held.equals(t15_real.inputs_of(market, at(LIVE)))
    assert found.select(held.columns).equals(held) and "y_turn_top" in found.columns


def test_an_old_or_misdated_launch_is_not_new() -> None:
    old = pl.DataFrame({"chain": ["sol"], "launch_id": ["A"], "created": [5]})
    edge = [t16.FIRST_NEW, t16.FIRST_NEW + 35 * DAY - 1]
    fine = pl.DataFrame({"chain": ["sol", "avax"], "launch_id": ["B", "A"], "created": edge})
    assert t16_real.seen(old, fine) == []
    assert t16_real.seen(old, fine.with_columns(chain=pl.lit("sol"))) == ["T-16: 1 launches are in the old sample"]
    out = fine.with_columns(created=pl.Series([edge[0] - 1, edge[1] + 1]))
    assert t16_real.seen(old, out) == ["T-16: 2 launches were created outside the new days"]


def test_the_counts_are_the_grids_with_no_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(t07_real.t07, "MIN_CELL_LAUNCHES", 2)
    monkeypatch.setattr(t16, "MIN_LAUNCHES", 6)
    made = pl.DataFrame({"chain": ["sol"] * 6, "launch_id": [f"L{i}" for i in range(6)],
                         "created": [t16.FIRST_NEW + w * t16.WEEK for w in (0, 0, 0, 0, 0, 1)]})
    cells = rows(12, 6, {"of_high": [0.8] * 5 + [0.79] * 7, "new_money": [None] * 2 + [1.0] * 10})
    keys = t16.split.launch_groups(made, 2)
    grid = [(w, keys[f"sol:L{i}"]) for i, w in enumerate((0, 0, 0, 0, 0, 1))]
    sizes = [grid.count(key) for key in set(grid)]
    found = t16_real.counts(cells, made, 2)
    assert found == {"live_cells": 12, "launches": 6, "grid_cells": len(sizes), "grid_cells_under_floor": sizes.count(1),
                     "nulls": {n: 2 if n == "new_money" else 0 for n in t15.INPUTS["holders"]}, "high_cells": 5,
                     "undecided_by_count": False}
    assert len(sizes) == 3 and 2 in sizes  # both groups in the first week, and a cell exactly at the floor
    monkeypatch.setattr(t16, "MIN_LAUNCHES", 7)
    assert t16_real.counts(cells, made, 2)["undecided_by_count"]


def test_the_dry_report_counts_and_refuses_with_no_rate(market: TokenMarket, monkeypatch: pytest.MonkeyPatch) -> None:
    new = given(market)
    old = new._replace(market=market._replace(launches=market.launches.with_columns(launch_id=pl.lit("X"))))
    monkeypatch.setattr(t16, "FIRST_NEW", CREATED - 10)
    monkeypatch.setattr(t16_real, "counts", lambda rows, launches: {"asked": (rows.height, launches.height)})
    report, found = t16_real.assemble(old, new)
    assert report == {"asked": (5, 2), "incomplete_transfers": 19, "refused": []}
    assert found is not None and found["of_high"].to_list() == [1.0] * 5
    monkeypatch.setattr(t15_real, "leaks", lambda market, held: ["a leak"])
    report, found = t16_real.assemble(new, new)
    assert found is None and report["refused"] == ["T-16: 2 launches are in the old sample", "a leak"]


def ran(s: float | None = 0.25) -> dict[str, t15.Run]:
    cells = {(w, g): t15.Cell(s, None if s is None else 0.5, 0.1, 0.2, 3, 0) for w in (0, 1) for g in (0, 1)}
    scored = rows(10, 4, {"y_turn_top": [0, 1, 0, 1] + [0] * 6})
    return {metric: t15.Run({metric: cells}, scored, 2, 2) for metric in t16.METRICS}


def test_the_lines_carry_precision_16s_note() -> None:
    first, second = t16_real.lines(ran(), 19)
    assert (first[0], first[1], second[0]) == (NEW, 0.25, HIGH) and first[2].groups.mean == 0.25
    assert first[3] == ("folds=2; live_cells=10; launches=4; positive_launches=2; largest_launch_share=0.3000; "
                        "skill_a=0.5000; null_holders=12; equal_labels=0; incomplete_transfers=19")
    metric, mean, spread, note = t16_real.lines(ran(None), 0)[0]
    assert (metric, mean, spread) == (NEW, None, None) and "skill_a=undefined; " in note
    assert note.endswith("incomplete_transfers=0; undefined: no (week, group) cell defined (Precision 16)")


def test_the_hash_holds_every_constant(monkeypatch: pytest.MonkeyPatch) -> None:
    assert t16_real.config_hash({"a": "1"}) != t16_real.config_hash({"a": "2"})
    asked: list = []
    monkeypatch.setattr(t16_real.trials, "config_hash", lambda **given: asked.append(given) or "h")
    assert t16_real.config_hash({"a": "1"}) == "h"
    assert asked == [{
        "inputs": t15.INPUTS["holders"], "model_name": "holders_frozen", "target": tg.TargetConfig()._asdict(),
        "split": {"groups": 5, "design": t16_real.split.DESIGN, "train_until": 1_793_836_800, "week": 604_800,
                  "seeds": [f"neon-rain-T-16-{k}" for k in (1, 2, 3)], "first_day": "2026-11-05", "days": 35},
        "data_manifest": {"a": "1"}, "hyperparameters": {
            "live": 3600, "lookback": 3600, "window": 3600, "penalty": 1.0, "iterations": 50, "tolerance": 1e-10,
            "quantiles": [0.2, 0.4, 0.6, 0.8], "age_quantiles": list(t16.AGE_QUANTILES), "min_edge_cells": 100,
            "min_cell_launches": 10, "high": 0.8, "target": "y_turn_top",
            "against": ["momentum", "prints", "volume", "since", "age"]}}]


FILES = {f"{side}_{key}": f"{side}{key}" for side in ("old", "new")
         for key in ("universe_index", "quote_usd", "launches_labelled")}


def test_the_manifest_names_both_samples_whole(market: TokenMarket) -> None:
    base = given(market)
    bare = base._replace(market=market._replace(labels=market.labels.clear()))
    found = t16_real.manifest_of(base, bare, FILES)
    assert found == {**FILES, "old_address_labels": t08_real.labels_hash(market.labels),
                     "new_address_labels": t08_real.labels_hash(market.labels.clear())}
    assert len(found) == 2 * len(t07_real.MANIFEST_KEYS)
    with pytest.raises(ValueError, match=r"^T-16: the manifest's keys differ from the rule's: \['new_quote_usd'\]$"):
        t16_real.manifest_of(base, bare, {k: v for k, v in FILES.items() if k != "new_quote_usd"})


def test_a_result_says_what_stands_beside_the_reading() -> None:
    found = t16_real.result(ran()[NEW], NEW)
    assert found["distrust_first"] and found["rate"] == 0.2 and found["largest_launch_share"] == 0.3
    assert found["group_means"] == {0: 0.25, 1: 0.25} and found["s"] == 0.25 and found["launches"] == 4
    assert (found["skill_a"], found["rel_a"], found["rel_b"]) == (0.5, 0.1, pytest.approx(0.2))
    assert not t16_real.result(ran(0.15)[NEW], NEW)["distrust_first"]
    none = t16_real.result(ran(None)[NEW], NEW)
    assert none["skill_a"] is None and not none["distrust_first"]


def test_the_run_freezes_on_the_old_sample_and_writes_two_lines(market: TokenMarket, tmp_path: Path,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    old, new, calls = given(market), given(market, at({"L1": [100]}))._replace(incomplete=7), []
    frozen = t16.Frozen(None, None, {}, 0.5, 123)  # type: ignore[arg-type]
    monkeypatch.setattr(t16, "freeze", lambda *a: calls.append(a) or frozen)
    monkeypatch.setattr(t16, "run", lambda *a: calls.append(a) or ran())
    path, scored = tmp_path / "t.tsv", rows(3, 1)
    with pytest.raises(ValueError, match="manifest"):
        t16_real.run_once(old, new, scored, {}, path, date(2026, 1, 1))
    assert calls == [] and not path.exists()
    found = t16_real.run_once(old, new, scored, FILES, path, date(2026, 1, 1))
    assert calls[0][0].equals(t16_real.with_holders(old)[0]) and calls[0][1:] == (CREATED, DAY)
    assert calls[1][0] is frozen and calls[1][1] is scored and calls[1][2] is new.market.launches and len(calls[1]) == 3
    assert (found["reading"], found["trained_on"], found["trials_so_far"]) == ("undecided", 123, [0, 0])
    assert found[NEW]["s"] == found[HIGH]["s"] == 0.25
    lines = [line.split("\t") for line in path.read_text().splitlines()]
    want = t16_real.config_hash(t16_real.manifest_of(old, new, FILES))
    assert [line[:5] for line in lines[1:]] == [[want, "2026-01-01", "86400", m, "0.25"] for m in (NEW, HIGH)]
    assert "incomplete_transfers=7" in path.read_text()
    confirmed = t15.Numbers(0.05, 0.01, 0.05, 5, 5, 5, 900, 200)
    monkeypatch.setattr(t16, "numbers", lambda one, metric: confirmed if metric == NEW else confirmed._replace(launches=1))
    assert t16_real.run_once(old, new, scored, FILES, tmp_path / "u.tsv", date(2026, 1, 1))["reading"] == "confirmed"


def cli() -> ModuleType:
    spec = importlib.util.spec_from_file_location("t16_cli", ROOT / "scripts" / "t16.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_command_runs_only_with_run_and_trials(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                   capsys: pytest.CaptureFixture) -> None:
    module, made = cli(), []
    monkeypatch.setattr(t15_real, "base", lambda *a: a)
    monkeypatch.setattr(t16_real, "assemble", lambda old, new: ({}, "rows"))
    monkeypatch.setattr(t16_real, "run_once", lambda *a: made.append(a) or {})
    data, paths = ["real"], {}
    for side in ("old", "new"):
        for name in ("windows", "index", "quote", "labels"):
            paths[side, name] = tmp_path / f"{side}-{name}"
            paths[side, name].write_text(f"{side}{name}")
            data += [f"--{side}-{name}", str(paths[side, name])]
    trials = ["--trials", str(tmp_path / "t"), "--day", "2026-01-01"]
    assert module.main(data) == 0 and module.main([*data, *trials]) == 0 and module.main([*data, "--run"]) == 2
    assert made == [] and "not run" in capsys.readouterr().err
    assert module.main([*data, "--run", *trials]) == 0
    bases = [tuple(paths[side, n] for n in ("windows", "quote", "labels", "index")) for side in ("old", "new")]
    hashes = {f"{side}_{key}": t08_real.sha256(paths[side, n]) for side in ("old", "new")
              for n, key in (("index", "universe_index"), ("quote", "quote_usd"), ("labels", "launches_labelled"))}
    assert made == [(*bases, "rows", hashes, tmp_path / "t", date(2026, 1, 1))]
    monkeypatch.setattr(t16_real, "assemble", lambda old, new: ({"refused": ["x"]}, None))
    assert module.main([*data, "--run", *trials]) == 1 and len(made) == 1


def test_the_fetch_command_stores_resumes_and_stops_at_the_cap(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                               capsys: pytest.CaptureFixture) -> None:
    module, asked = cli(), []
    monkeypatch.setattr(module.r2store, "account_id", lambda transport: "acct")
    monkeypatch.setattr(module.launchfetch, "run", lambda *a: asked.append(a) or [(0, "fetched")])
    out = tmp_path / "new"
    assert module.main(["fetch", "--out", str(ROOT / "data" / "x")]) == 2 and asked == []
    assert module.main(["fetch", "--out", str(out), "--limit", "2"]) == 0
    fetcher, table, spec, where, _, store, limit = asked[0]
    assert isinstance(fetcher, t16_fetch.Capped) and fetcher.ledger == out / "credits.txt"
    assert table.equals(t16_fetch.table()) and (spec, where, limit) == ("all", out, 2) and store[1] == "acct"
    assert json.loads(capsys.readouterr().out) == {"windows": 1, "credits": 0}

    monkeypatch.setattr(module.launchfetch, "run", lambda *a: capped(out / "credits.txt", []).page("a", 0, 1, None))
    (out / "credits.txt").write_text("400000\n")
    assert module.main(["fetch", "--out", str(out)]) == 1 and "stopped at 400000 Helius credits" in capsys.readouterr().err


def test_the_probe_and_prepare_commands_hand_on_what_they_are_given(
        market: TokenMarket, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, tmp_path: Path) -> None:
    module, base, asked = cli(), given(market), []
    monkeypatch.setattr(t15_real, "base", lambda *a: base)
    monkeypatch.setattr(module.t16_probe, "probe", lambda *a: asked.append(a) or [{"size": 1}])
    monkeypatch.setattr(t16_real, "prepare", lambda *a: asked.append(a) or {"windows": 105})
    data = [x for n in ("windows", "index", "quote", "labels") for x in (f"--old-{n}", n)]
    assert module.main(["probe", *data]) == 0 and json.loads(capsys.readouterr().out) == {"size": 1}
    assert asked[0][0] is base.rows and asked[0][1] is market.launches and asked[0][2:] == (DAY,)
    paths = [tmp_path / n for n in "wonx"]
    args = [x for flag, p in zip(("--windows", "--old-quote", "--new-quote", "--out"), paths) for x in (flag, str(p))]
    assert module.main(["prepare", *args]) == 0 and asked[1] == tuple(paths)
