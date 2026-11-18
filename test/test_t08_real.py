"""T-08's real-data assembler (scripts/checks/t08_real.py; TODO 10.4, R-045 (b), R-052 (B) 11 and (C) 2): the
entries of the holder windows, the history's stamp check, the refusals without the labels or a whole series, and the
CLI's refusal to run without `--run` and a trials path. Hand-built fixtures; no real data."""
import importlib.util
from pathlib import Path
from types import ModuleType

import polars as pl
import pytest

from neonrain.chain.windows import holder_sampled
from neonrain.harness.market import StampRefused
from neonrain.tokenharness.market import LABELS, QUOTE_USD, SWAPS, TRANSFERS, VENUES
from scripts.checks import historyfetch, labelpass, launchfetch, t08_real

ROOT = Path(__file__).resolve().parent.parent
SAMPLED = [a for a in (f"w{n}" for n in range(200)) if holder_sampled(a)][:3]
NOT_SAMPLED = next(a for a in (f"w{n}" for n in range(200)) if not holder_sampled(a))
CREATED, UNTIL = 1_000_000, 1_000_000 + 7 * 86_400


def swap(launch: str, who: str, time: int, height: int, index: int, side: str = "buy") -> tuple:
    return ("sol", launch, time, height, index, who, side, 100.0, 1.0, f"{launch}-curve")


def swaps() -> pl.DataFrame:
    rows = [swap("L1", SAMPLED[0], CREATED + 10, 50, 2000), swap("L1", SAMPLED[1], CREATED + 20, 60, 1000),
            swap("L1", SAMPLED[0], CREATED + 30, 70, 1000), swap("L2", SAMPLED[2], CREATED + 40, 80, 1000)]
    return pl.DataFrame(rows, schema=SWAPS, orient="row")


def wallet(day: int, who: str, launch: str, first: int, capped: bool = False) -> dict:
    return {"wallet": who, "launch_id": launch, "first_buy_time": first, "history_from": first - 1000,
            "capped": capped, "rows": 3, "day_index": day}


def wallets(rows: list[dict]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema={**historyfetch.WALLETS, "day_index": pl.Int64})


def test_entries_are_the_holder_windows_sampled_wallets_in_the_market() -> None:
    found, left = t08_real.entries(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10),
                                            wallet(4, SAMPLED[1], "L1", CREATED + 20, capped=True),
                                            wallet(8, SAMPLED[2], "L9", CREATED + 40)]), swaps())
    assert found.rows() == [("sol", "L1", SAMPLED[0], False, CREATED + 10 - 1000),
                            ("sol", "L1", SAMPLED[1], True, CREATED + 20 - 1000)]
    assert left == {"launch_not_in_market": 1, "labelled_address": 0}


def test_a_labelled_address_is_left_out_and_counted_never_refused() -> None:
    # R-057 (1): the `contract` (NR-F-20's "vault") is no wallet-entry; counted labelled_address
    found, left = t08_real.entries(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10),
                                            wallet(4, SAMPLED[1], "L1", CREATED + 20, capped=True)]), swaps(),
                                   labelled=frozenset({SAMPLED[1]}))
    assert found["holder_id"].to_list() == [SAMPLED[0]]
    assert left == {"launch_not_in_market": 0, "labelled_address": 1}


def test_the_contract_swaps_share_and_latest_age_are_reported() -> None:
    # R-057 (1) item 5: its swaps stay in swaps; their share and the latest age of one (time - created) are said
    marked = pl.DataFrame([("sol", SAMPLED[0], "contract"), ("sol", "L1-curve", "pool")], schema=LABELS, orient="row")
    assert t08_real.contract_swaps(swaps(), marked, frames().launches) == {
        "swaps": 2, "of": 4, "share": 0.5, "latest_age": 30}
    assert t08_real.contract_swaps(swaps(), pl.DataFrame(schema=LABELS), frames().launches) == {
        "swaps": 0, "of": 4, "share": 0.0, "latest_age": None}


def test_an_entry_outside_a_holder_window_or_the_subsample_or_misaligned_is_refused() -> None:
    with pytest.raises(ValueError, match="not a holder window"):
        t08_real.entries(wallets([wallet(183, SAMPLED[0], "L1", CREATED + 10)]), swaps())
    with pytest.raises(ValueError, match="subsample"):
        t08_real.entries(wallets([wallet(0, NOT_SAMPLED, "L1", CREATED + 10)]), swaps())
    with pytest.raises(ValueError, match="first buy"):
        t08_real.entries(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 30)]), swaps())


def trades(rows: list[tuple]) -> pl.DataFrame:
    keys = ["wallet", "entry_launch_id", "launch_id", "time", "height", "index", "side"]
    return pl.DataFrame([{**dict(zip(keys, r)), "token_amount": 5.0, "quote_amount": 0.1, "venue_kind": "curve"}
                         for r in rows], schema=historyfetch.TRADES)


def test_the_history_keeps_each_entrys_own_rows_from_history_from() -> None:
    entry, _ = t08_real.entries(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10)]), swaps())
    found = t08_real.history(trades([(SAMPLED[0], "L1", "X", CREATED + 9, 49, 0, "buy"),
                                     (SAMPLED[0], "L1", "X", CREATED - 1001, 1, 0, "buy"),
                                     (SAMPLED[0], "L5", "Y", CREATED + 5, 45, 0, "buy"),
                                     (SAMPLED[1], "L1", "Z", CREATED + 5, 45, 0, "buy")]), entry, swaps())
    assert found.columns == list(t08_real.HISTORY)
    assert found.rows() == [("sol", "L1", SAMPLED[0], "X", CREATED + 9, 49, 0, "buy", 5.0)]


@pytest.mark.parametrize("place", [(CREATED + 10, 50, 2000), (CREATED + 10, 50, 2001), (CREATED + 11, 40, 0)])
def test_a_history_row_not_strictly_before_the_first_buy_here_is_refused(place: tuple) -> None:
    entry, _ = t08_real.entries(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10)]), swaps())
    with pytest.raises(StampRefused, match="R-052 \\(C\\) 2"):
        t08_real.history(trades([(SAMPLED[0], "L1", "X", *place, "sell")]), entry, swaps())
    # the same second with an earlier key is strictly earlier (TKH-01)
    assert t08_real.history(trades([(SAMPLED[0], "L1", "X", CREATED + 10, 50, 1999, "buy")]), entry, swaps()).height == 1


def frames() -> labelpass.Frames:
    launches = pl.DataFrame([("sol", "L1", CREATED, UNTIL), ("sol", "L2", CREATED, UNTIL)],
                            schema=launchfetch.LAUNCH_SCHEMA, orient="row")
    venues = pl.DataFrame([("sol", ln, f"{ln}-curve", "curve", 0, CREATED, "SOL") for ln in ("L1", "L2")],
                          schema=VENUES, orient="row")
    # the mint first: without it the curve's balance is below −1e−9 × minted and TKH-04 refuses L1 (NR-F-22)
    moves = pl.DataFrame([("sol", "L1", CREATED, 1, 0, None, "curve", 1e9),
                          ("sol", "L1", CREATED + 10, 50, 2001, "curve", SAMPLED[0], 100.0)], schema=TRANSFERS,
                         orient="row")
    return labelpass.Frames(launches, venues, swaps(), moves, pl.DataFrame(schema=LABELS),
                            pl.DataFrame(schema=launchfetch.CREATES), {})


def labelled(states: tuple[str, str] = ("ok", "no_usd_price")) -> pl.DataFrame:
    return frames().launches.with_columns(end=pl.lit(None, pl.Int64), end_kind=pl.lit("alive"),
                                          price_state=pl.Series(states))


def quote(first: int = CREATED - 300, last: int = UNTIL) -> pl.DataFrame:
    return pl.DataFrame([("SOL", t, 150.0) for t in range(first, last + 1, 86_400)], schema=QUOTE_USD, orient="row")


def test_without_the_labels_the_market_is_refused() -> None:
    with pytest.raises(t08_real.NotReady, match="labelling pass"):
        t08_real.market(frames(), None, quote())


def test_a_series_that_does_not_cover_the_launches_is_refused() -> None:
    with pytest.raises(t08_real.NotReady, match="SOL/USD series"):
        t08_real.market(frames(), labelled(), quote(last=UNTIL - 86_400 * 3))
    assert t08_real.readiness(frames(), None, quote(last=CREATED)) == [
        t08_real.NO_LABELS, t08_real.short_series(frames().launches, quote(last=CREATED))]


def test_with_the_labels_the_market_holds_the_priced_launches_and_passes_tkh03() -> None:
    built = t08_real.market(frames(), labelled(), quote(last=UNTIL + 86_400))
    assert built.launches["launch_id"].to_list() == ["L1"]
    assert built.swaps["launch_id"].unique().to_list() == ["L1"]
    assert built.observed_until == UNTIL and built.quote_usd["time"].max() <= UNTIL


def test_the_summary_counts_scored_entries_by_stratum() -> None:
    entry, _ = t08_real.entries(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10)]), swaps())
    rows = [(SAMPLED[0], "L1", tok, CREATED + k, 40 + k, 0, side) for k, (tok, side) in
            enumerate([("A", "buy"), ("B", "buy"), ("C", "buy"), ("A", "sell")])]
    found = t08_real.summary(entry, t08_real.history(trades(rows), entry, swaps()), swaps())
    assert found["uncapped"] == {"entries": 1, "scored": 1, "launches": 1, "wallets": 1, "median_past": 3.0}
    assert found["capped"]["entries"] == 0 and found["capped"]["median_past"] is None


def cli() -> ModuleType:
    spec = importlib.util.spec_from_file_location("t08_cli", ROOT / "scripts" / "t08.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_real_command_never_runs_without_run_and_a_trials_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                                   capsys: pytest.CaptureFixture) -> None:
    module = cli()
    monkeypatch.setattr(t08_real, "assemble", lambda *a, **k: ({"counts": 1}, object()))
    monkeypatch.setattr(t08_real, "run_once", lambda *a, **k: pytest.fail("T-08 ran"))
    paths = ["--windows", str(tmp_path), "--histories", str(tmp_path), "--quote", str(tmp_path / "q")]
    assert module.main(["real", *paths]) == 0
    assert "not run" in capsys.readouterr().err
    assert module.main(["real", *paths, "--run"]) == 2
    assert module.main(["real", *paths, "--trials", str(tmp_path / "t.tsv")]) == 0


# A dry report's left_out after R-057's amendment of 2026-11-18: two launches left out, 3 + 4 entries in them
LEFT = {"launch_not_in_market": 0, "labelled_address": 0, "incomplete_transfers": ["La", "Lb"],
        "incomplete_transfers_entries": {"uncapped": 3, "capped": 4, "launches": 2}}
FIVE = ("universe_index", "histories_index", "quote_usd", "launches_labelled", "address_labels")


def test_the_manifest_keys_under_run_are_exactly_five() -> None:
    # R-057 (4): exactly these five; a missing or an extra key is named
    assert t08_real.MANIFEST_KEYS == FIVE
    assert t08_real.manifest_problems(list(FIVE)) == []
    assert t08_real.manifest_problems(list(FIVE[1:])) == ["missing manifest key universe_index"]
    assert t08_real.manifest_problems([*FIVE, "extra"]) == ["extra manifest key extra"]
    assert t08_real.manifest_problems([*FIVE, "quote_usd"]) == ["manifest key quote_usd given twice"]


def test_address_labels_is_the_sorted_lines_hash() -> None:
    import hashlib
    rows = [("sol", "b", "pool"), ("sol", "a", "contract")]
    one = pl.DataFrame(rows, schema=LABELS, orient="row")
    assert t08_real.labels_hash(one) == hashlib.sha256(b"sol,a,contract\nsol,b,pool\n").hexdigest()
    assert t08_real.labels_hash(one.reverse()) == t08_real.labels_hash(one)


def index_of(folder: Path, days: list[int], files: tuple[str, ...]) -> Path:
    lines = [f"{d}\t{n}\t{t08_real.sha256(launchfetch.window_folder(folder, d) / n)}" for d in days for n in files]
    path = folder / "index.tsv"
    path.write_text("\n".join(lines) + "\n")
    return path


def test_window_files_are_checked_against_their_index_and_refused_on_a_mismatch(tmp_path: Path) -> None:
    # R-057 (4): every window file read is checked against its index's hash before the run
    plain = {name: getattr(frames(), name) for name in launchfetch.SCHEMAS}
    for day in (0, 1):
        launchfetch.write_window(launchfetch.window_folder(tmp_path, day), launchfetch.Window(plain, {"n": day}))
    index = index_of(tmp_path, [0, 1], launchfetch.FILES)
    t08_real.verify(tmp_path, index, launchfetch.FILES)
    (launchfetch.window_folder(tmp_path, 1) / "swaps.parquet").write_bytes(b"changed")
    with pytest.raises(t08_real.NotReady, match="day_001/swaps.parquet.*index"):
        t08_real.verify(tmp_path, index, launchfetch.FILES)
    index_of(tmp_path, [0], launchfetch.FILES)
    with pytest.raises(t08_real.NotReady, match="day_001/launches.parquet.*no row"):
        t08_real.verify(tmp_path, index, launchfetch.FILES)


def test_the_real_inputs_carry_the_address_labels_hash_and_the_run_refuses_another_manifest(tmp_path: Path) -> None:
    held = t08_real.Histories(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10)]), trades([]))
    got = t08_real.real_inputs(frames(), held, labelled(), quote(last=UNTIL + 86_400), {"quote_usd": "q"})
    assert got.manifest == {"quote_usd": "q", "address_labels": t08_real.labels_hash(got.market.labels)}
    with pytest.raises(ValueError, match="missing manifest key universe_index"):
        t08_real.run_once(got, tmp_path / "t.tsv", __import__("datetime").date(2026, 11, 16), LEFT)


def test_run_exits_2_on_a_missing_or_extra_manifest_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    module = cli()
    ran = []
    monkeypatch.setattr(t08_real, "assemble", lambda *a, **k: ({"counts": 1, "left_out": LEFT}, object()))
    monkeypatch.setattr(t08_real, "run_once", lambda *a, **k: ran.append(a[3]) or 0)
    for name in ("u", "h", "q", "l", "x"):
        (tmp_path / name).write_text(name)
    paths = ["--windows", str(tmp_path), "--histories", str(tmp_path), "--quote", str(tmp_path / "q"),
             "--run", "--trials", str(tmp_path / "t.tsv")]
    whole = [*paths, "--universe-index", str(tmp_path / "u"), "--histories-index", str(tmp_path / "h"),
             "--labels", str(tmp_path / "l")]
    assert module.main(["real", *paths]) == 2
    assert module.main(["real", *whole, "--manifest", f"extra={tmp_path / 'x'}"]) == 2
    assert module.main(["real", *whole, "--manifest", f"address_labels={tmp_path / 'x'}"]) == 2
    assert ran == []
    assert module.main(["real", *whole]) == 0 and ran == [LEFT]  # the dry report's left_out reaches the run


def test_the_real_run_takes_the_token_harness_defaults_as_r057_3_names_them() -> None:
    # R-057 (3): the literal values of the real run's settings, cited at REAL_SPANS and named in Precision 11
    from neonrain.tokenharness import scoring, split
    from neonrain.tokenharness import targets as tg
    c = tg.TargetConfig()
    assert (c.H, c.epsilon, c.w, c.M, c.q_min, c.grid_early, c.grid_step, c.m_h, c.delta) == (
        86_400, 0.05, 0.01, 100.0, 20.0, (60, 300, 900, 1_800), 3_600, 1e-5, 0.01)
    assert t08_real.REAL_SPANS == {"design": 2_592_000, "min_train": 2_592_000, "step": 1_209_600}  # no embargo: E = H
    assert (split.GROUPS, scoring.MIN_LAUNCHES, split.LOOKBACK) == (5, 10, 15_811_200)
    source = (ROOT / "scripts" / "checks" / "t08_real.py").read_text()
    assert "# Decision: R-057 (3)" in source.split("REAL_SPANS = ")[0].splitlines()[-1]
    precision = (ROOT / "docs" / "TOKENHARNESS.md").read_text().split("\n11. **T-08's statistic")[1].split("\n12. ")[0]
    assert "**The real run's settings (R-057 (3)" in precision


# The sweep's edges (R-057 (5)): each test below holds one line of scripts/checks/t08_real.py at its boundary.
def test_every_wallet_left_out_is_counted_and_the_later_ones_are_still_read() -> None:
    rows = [wallet(0, SAMPLED[1], "L1", CREATED + 20), wallet(0, SAMPLED[2], "L9", 0),
            wallet(0, SAMPLED[1], "L2", CREATED + 40), wallet(0, SAMPLED[2], "L8", 0),
            wallet(0, SAMPLED[0], "L1", CREATED + 10)]
    found, left = t08_real.entries(wallets(rows), swaps(), frozenset({SAMPLED[1]}))
    assert left == {"launch_not_in_market": 2, "labelled_address": 2}
    assert found["holder_id"].to_list() == [SAMPLED[0]]


def test_five_entries_are_rows_not_columns() -> None:
    rows = [wallet(0, SAMPLED[0], "L1", CREATED + 10), wallet(0, SAMPLED[1], "L1", CREATED + 20),
            wallet(0, SAMPLED[2], "L2", CREATED + 40), wallet(0, SAMPLED[0], "L1", CREATED + 10),
            wallet(0, SAMPLED[1], "L1", CREATED + 20)]
    found, _ = t08_real.entries(wallets(rows), swaps())
    assert found.height == 5 == len(t08_real.ENTRY)
    assert found["holder_id"].to_list() == [SAMPLED[0], SAMPLED[1], SAMPLED[2], SAMPLED[0], SAMPLED[1]]


def test_with_no_swaps_the_contract_share_is_0() -> None:
    labels = pl.DataFrame([("sol", SAMPLED[0], "contract")], schema=LABELS, orient="row")
    assert t08_real.contract_swaps(swaps().clear(), labels, frames().launches) == {
        "swaps": 0, "of": 0, "share": 0.0, "latest_age": None}


def test_a_history_row_at_history_from_is_kept() -> None:
    entry, _ = t08_real.entries(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10)]), swaps())
    found = t08_real.history(trades([(SAMPLED[0], "L1", "X", CREATED - 990, 1, 0, "buy")]), entry, swaps())
    assert found["time"].to_list() == [CREATED - 990]  # history_from is the first buy's second minus 1000


def test_a_series_exactly_at_its_bounds_covers_the_launches() -> None:
    launches = frames().launches
    exact = pl.DataFrame([("SOL", CREATED, 150.0), ("SOL", UNTIL - labelpass.QUOTE_SLACK, 150.0)], schema=QUOTE_USD,
                         orient="row")
    assert t08_real.short_series(launches, exact) is None
    late = pl.DataFrame([("SOL", CREATED, 150.0), ("SOL", UNTIL - labelpass.QUOTE_SLACK - 1, 150.0)],
                        schema=QUOTE_USD, orient="row")
    assert t08_real.short_series(launches, late) == (
        f"the SOL/USD series spans {CREATED} to {UNTIL - labelpass.QUOTE_SLACK - 1}, the universe's launches "
        f"{CREATED} to {UNTIL}: the series is not complete (R-052 (B) 11)")
    assert t08_real.short_series(launches, pl.DataFrame(schema=QUOTE_USD)) == (
        f"the SOL/USD series spans empty, the universe's launches {CREATED} to {UNTIL}: the series is not complete "
        "(R-052 (B) 11)")


def test_the_market_refusal_names_every_reason() -> None:
    short = quote(last=CREATED)
    with pytest.raises(t08_real.NotReady) as refused:
        t08_real.market(frames(), None, short)
    assert str(refused.value) == f"T-08: {t08_real.NO_LABELS}; {t08_real.short_series(frames().launches, short)}"


def test_the_market_keeps_the_quote_row_at_observed_until() -> None:
    built = t08_real.market(frames(), labelled(), quote(first=UNTIL - 8 * 86_400, last=UNTIL + 86_400))
    assert built.quote_usd["time"].max() == UNTIL


def test_the_real_inputs_leave_a_labelled_wallet_out_and_carry_the_history() -> None:
    labels = pl.DataFrame([("sol", SAMPLED[1], "contract")], schema=LABELS, orient="row")
    held = t08_real.Histories(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10),
                                       wallet(0, SAMPLED[1], "L1", CREATED + 20)]),
                              trades([(SAMPLED[0], "L1", "X", CREATED + 9, 49, 0, "buy")]))
    got = t08_real.real_inputs(frames()._replace(labels=labels), held, labelled(), quote(last=UNTIL + 86_400), {})
    assert got.entries["holder_id"].to_list() == [SAMPLED[0]]
    assert got.history.rows() == [("sol", "L1", SAMPLED[0], "X", CREATED + 9, 49, 0, "buy", 5.0)]


def test_the_summary_counts_the_launches() -> None:
    entry, _ = t08_real.entries(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10),
                                         wallet(0, SAMPLED[2], "L2", CREATED + 40)]), swaps())
    found = t08_real.summary(entry, t08_real.history(trades([]), entry, swaps()), swaps())
    assert (found["launches"], found["entries"], found["history_rows"]) == (2, 2, 0)


def test_run_once_hands_the_run_its_settings_and_writes_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import datetime

    from neonrain.tokenharness import split
    from neonrain.tokenharness import targets as tg
    from scripts.checks import t08, t08_lines
    calls = []
    monkeypatch.setattr(t08, "run", lambda *a, **k: calls.append(("run", a, k)) or "grid")
    monkeypatch.setattr(t08_lines, "hashes", lambda *a, **k: calls.append(("hashes", a, k)) or ("ha", "hb"))
    monkeypatch.setattr(t08_lines, "write", lambda *a, **k: calls.append(("write", a, k)) or [7])
    manifest = {k: k for k in FIVE}
    inputs = t08.Inputs(None, None, None, manifest)  # type: ignore[arg-type]
    day = datetime.date(2026, 11, 16)
    assert t08_real.run_once(inputs, tmp_path / "t.tsv", day, LEFT) == [7]
    assert calls == [("run", (inputs, tg.TargetConfig(), t08_real.REAL_SPANS), {}),
                     ("hashes", (tg.TargetConfig(), t08_real.REAL_SPANS, split.GROUPS, t08.SHRINK, manifest), {}),
                     ("write", (tmp_path / "t.tsv", "grid"), {"day": day, "horizon": 86_400, "runs": ("ha", "hb"),
                                                             "extra": ("incomplete_transfers=2", "incomplete_entries=7")})]


def test_run_once_names_every_manifest_problem(tmp_path: Path) -> None:
    from scripts.checks import t08
    inputs = t08.Inputs(None, None, None, {"x": "1"})  # type: ignore[arg-type]
    with pytest.raises(ValueError) as refused:
        t08_real.run_once(inputs, tmp_path / "t.tsv", __import__("datetime").date(2026, 11, 16), LEFT)
    assert str(refused.value) == "T-08: " + "; ".join(t08_real.manifest_problems(["x"]))
    assert str(refused.value).count("; ") == 5


def test_the_markets_launches_are_sorted_whatever_the_labels_order() -> None:
    built = t08_real.market(frames(), labelled(("ok", "ok")).reverse(), quote(last=UNTIL + 86_400))
    assert built.launches["launch_id"].to_list() == ["L1", "L2"]


# Decision: J-125, the coordinator's ruling 1: one entry's rows at one place come out token, side, amount first
def test_the_history_orders_rows_at_one_place_whatever_their_order() -> None:
    entry, _ = t08_real.entries(wallets([wallet(0, SAMPLED[0], "L1", CREATED + 10)]), swaps())
    rows = [(SAMPLED[0], "L1", "X", CREATED + 9, 49, 0, "sell"), (SAMPLED[0], "L1", "X", CREATED + 9, 49, 0, "buy"),
            (SAMPLED[0], "L1", "W", CREATED + 9, 49, 0, "sell")]
    for order in (rows, rows[::-1]):
        found = t08_real.history(trades(order), entry, swaps())
        assert found.select("token", "side").rows() == [("W", "sell"), ("X", "buy"), ("X", "sell")]

