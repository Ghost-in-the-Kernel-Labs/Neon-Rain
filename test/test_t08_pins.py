"""Fast pins of T-08's run path (R-057 (5), the coordinator's ruling 4 of J-125): `t08.run`, `t08_lines`, the
synthetic inputs and the probe's plumbing, on a small synthetic market (seed 0, an 8-day warm-up, two groups, a fold
step of 8 days, every other entry marked capped so both strata are scored), about 4 s. The slow test
(test/test_t08_synthetic.py) reads the numbers of the real setup; these pins only hold that the code computes what it
computed when they were taken (2026-11-16, after J-125's sort fix): a regression pin, not evidence. A pin that moves
is a change to the run's output and is explained in the commit that moves it."""
import hashlib
import math
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from neonrain.harness.market import StampRefused
from neonrain.harness.trials import TrialConflict, check_file
from neonrain.tokenharness import synthetic as sy
from neonrain.tokenharness import targets as tg
from scripts.checks import t08, t08_lines, t08_probe
from scripts.checks import t08_synthetic as ts

SPANS = {"design": 8 * sy.DAY, "min_train": 2 * sy.DAY, "step": 8 * sy.DAY}
GROUPS = 2
DAY = date(2026, 11, 16)
PINS = {"run": "cfd3ecb680d6ed57", "lines": "5bf930e510c40671", "file": "1ac9cb2c32c308de", "inputs": "b703ac770f6f695a",
        "numbers": "e23a7eebce4c2ea6"}
HASHES = ("5e417adbadeeefa8", "2d4360fb6b2866c5")


def canon(x: object) -> object:
    """A rendering that compares floats to 10 digits and orders every mapping."""
    if isinstance(x, float):
        return "nan" if math.isnan(x) else round(x, 10)
    if isinstance(x, pl.DataFrame):
        return (x.columns, [canon(r) for r in x.rows()])
    if isinstance(x, dict):
        return sorted((repr(k), canon(v)) for k, v in x.items())
    if isinstance(x, tuple) and hasattr(x, "_fields"):
        return (type(x).__name__, [canon(v) for v in x])
    if isinstance(x, (list, tuple)):
        return [canon(v) for v in x]
    return x


def digest(x: object) -> str:
    return hashlib.sha256(repr(canon(x)).encode()).hexdigest()[:16]


def small_inputs(seed: int = 0, pi: float = 0.5) -> t08.Inputs:
    inputs = ts.synthetic(seed, warmup_days=8, pi_stable=pi)
    entries = inputs.entries.sort("chain", "launch_id", "holder_id").with_row_index("n").with_columns(
        capped=pl.col("n") % 2 == 1).drop("n")
    return inputs._replace(entries=entries)


@pytest.fixture(scope="module")
def ran() -> tuple[t08.Inputs, t08.Run]:
    inputs = small_inputs()
    return inputs, t08.run(inputs, ts.SYNTHETIC_TARGET, SPANS, groups=GROUPS)


def test_the_run_is_as_pinned(ran: tuple[t08.Inputs, t08.Run]) -> None:
    _, found = ran
    assert found.folds == 2 and set(found.statistic) == {(f, g) for f in range(2) for g in range(GROUPS)}
    defined = {m: sum(v[m] is not None for v in found.statistic.values()) for m in (*t08.OWN_METRICS, t08.LSD)}
    assert all(n > 0 for n in defined.values()), defined  # both strata, the pooled one and LSD are scored
    assert digest(found) == PINS["run"]


def test_the_lines_and_the_written_file_are_as_pinned(ran: tuple[t08.Inputs, t08.Run], tmp_path: Path) -> None:
    inputs, found = ran
    assert digest(t08_lines.lines(found, ts.SYNTHETIC_TARGET.H)) == PINS["lines"]
    runs = t08_lines.hashes(ts.SYNTHETIC_TARGET, SPANS, GROUPS, t08.SHRINK, inputs.manifest)
    assert runs == HASHES
    path = tmp_path / "trials.tsv"
    counted = t08_lines.write(path, found, day=DAY, horizon=ts.SYNTHETIC_TARGET.H, runs=runs)
    text = path.read_text()
    check_file(text)
    assert hashlib.sha256(text.encode()).hexdigest()[:16] == PINS["file"]
    assert len(counted) == sum(1 for line in text.splitlines()[1:] if line.startswith(runs[1])) > 0
    before = path.read_bytes()
    moved = {cell: {**v, t08.LSD: None if v[t08.LSD] is None else v[t08.LSD] + 0.01} for cell, v in found.statistic.items()}
    with pytest.raises(TrialConflict, match="nothing was written"):
        t08_lines.write(path, found._replace(statistic=moved), day=DAY, horizon=ts.SYNTHETIC_TARGET.H, runs=runs)
    assert path.read_bytes() == before


def test_a_late_history_row_stops_the_run(ran: tuple[t08.Inputs, t08.Run]) -> None:
    inputs, _ = ran
    c, ln, h = inputs.entries.filter(pl.col("holder_id").is_in(inputs.history["holder_id"].implode())).row(0)[:3]
    first = t08.first_buys(inputs.market.swaps)[(c, ln, h)]
    late = pl.DataFrame([(c, ln, h, "ELSEWHERE", *first, "buy", 1.0)], schema=inputs.history.schema, orient="row")
    planted = inputs._replace(history=pl.concat([inputs.history, late]))
    with pytest.raises(StampRefused, match="R-052 \\(C\\) 2"):
        t08.coordinates(planted, tg.labels(planted.market, ts.SYNTHETIC_TARGET), ts.SYNTHETIC_TARGET.H)


def test_the_synthetic_inputs_are_as_pinned() -> None:
    inputs = ts.synthetic(0, warmup_days=8)
    assert inputs.manifest == {"synthetic": "seed=0; warmup_days=8; pi_stable=0.5"}
    assert digest((inputs.entries, inputs.history, inputs.market.launches.height, inputs.market.swaps.height,
                   ts.scored_past_median(inputs))) == PINS["inputs"]
    assert ts.market() == sy.TokenMarketConfig(launches=240, actors=160, span=48 * sy.DAY, age=2 * sy.DAY,
                                               participants=(8, 16), patience=(10_800.0, 1.0), pi_stable=0.5)


def test_a_seeds_numbers_are_as_pinned(ran: tuple[t08.Inputs, t08.Run]) -> None:
    assert digest(t08_probe.numbers(ran[1], GROUPS)) == PINS["numbers"]


def test_the_probe_runs_each_seed_in_both_arms_and_writes_its_rule(monkeypatch: pytest.MonkeyPatch,
                                                                    ran: tuple[t08.Inputs, t08.Run],
                                                                    tmp_path: Path) -> None:
    import json
    _, found = ran
    asked, written = [], []
    monkeypatch.setattr(t08_probe, "measured_all", lambda pairs, workers: asked.append((pairs, workers)) or
                        [(found, {"synthetic": f"seed={s}; pi={p}"}) for s, p in pairs])
    monkeypatch.setattr(t08_probe, "write_seed", lambda *a: written.append(a) or [1])
    one = t08_probe.Seed(0.05, 0.01, 0.05, 0.01, 0.05, 5, 8, 100)  # enough folds that the groups are compared
    groups = []
    monkeypatch.setattr(t08_probe, "numbers", lambda run, g: groups.append((run, g)) or one)
    result = t08_probe.probe(tmp_path / "t.tsv", tmp_path / "out.json", DAY, 3)
    pairs = [(s, p) for p in (0.5, 0.0) for s in range(3, 13)]
    assert asked == [(pairs, 3)]
    assert all(w[1] is found for w in written)
    assert [(w[0], w[2], w[3]) for w in written] == [(tmp_path / "t.tsv", {"synthetic": f"seed={s}; pi={p}"}, DAY)
                                                    for s, p in pairs]
    assert groups == [(found, 5)] * 20
    assert result == t08_probe.evaluate([one] * 10, [one] * 10, 5)
    saved = json.loads((tmp_path / "out.json").read_text())
    assert saved["arms"] == {"planted": 0.5, "absent": 0.0} and len(saved["seeds"]["planted"]) == 10
    assert saved["checks"] == result["checks"]
    assert (tmp_path / "out.json").read_text() == json.dumps({"seeds": list(range(3, 13)), "arms": t08_probe.ARMS,
                                                              **result}, indent=1) + "\n"


def test_measured_and_write_seed_hand_on_the_rehearsals_settings(monkeypatch: pytest.MonkeyPatch,
                                                                 tmp_path: Path) -> None:
    calls = []
    monkeypatch.setattr(ts, "synthetic", lambda seed, pi_stable: calls.append(("synthetic", seed, pi_stable)) or
                        t08.Inputs(None, None, None, {"m": "1"}))  # type: ignore[arg-type]
    monkeypatch.setattr(t08, "run", lambda *a, **k: calls.append(("run", a[1:], k)) or (a[0].manifest and "grid"))
    assert t08_probe.measured(4, 0.0) == ("grid", {"m": "1"})
    monkeypatch.setattr(t08_probe, "ProcessPoolExecutor", lambda *a, **k: pytest.fail("one worker needs no pool"))
    assert t08_probe.measured_all([(4, 0.0), (5, 0.5)], 1) == [("grid", {"m": "1"})] * 2
    assert calls[:2] == [("synthetic", 4, 0.0), ("run", (ts.SYNTHETIC_TARGET, ts.SYNTHETIC_SPANS), {})]
    assert [c[1:] for c in calls if c[0] == "synthetic"] == [(4, 0.0), (4, 0.0), (5, 0.5)]
    monkeypatch.setattr(t08_lines, "hashes", lambda *a: calls.append(("hashes", a)) or ("a", "b"))
    monkeypatch.setattr(t08_lines, "write", lambda *a, **k: calls.append(("write", a, k)) or [9])
    assert t08_probe.write_seed(tmp_path / "t.tsv", "grid", {"m": "1"}, DAY) == [9]  # type: ignore[arg-type]
    assert calls[-2:] == [("hashes", (ts.SYNTHETIC_TARGET, ts.SYNTHETIC_SPANS, 5, t08.SHRINK, {"m": "1"})),
                          ("write", (tmp_path / "t.tsv", "grid"), {"day": DAY, "horizon": ts.SYNTHETIC_TARGET.H,
                                                                    "runs": ("a", "b")})]


@pytest.fixture(scope="module")
def labelled(ran: tuple[t08.Inputs, t08.Run]) -> tg.Labels:
    return tg.labels(ran[0].market, ts.SYNTHETIC_TARGET)


def coordinates(inputs: t08.Inputs, labels: tg.Labels) -> pl.DataFrame:
    return t08.coordinates(inputs, labels, ts.SYNTHETIC_TARGET.H)[0]


@pytest.fixture(scope="module")
def every_row(ran: tuple[t08.Inputs, t08.Run], labelled: tg.Labels) -> pl.DataFrame:
    """The unpatched rows of the whole run, computed once: four tests read them before patching anything (J-140)."""
    return coordinates(ran[0], labelled)


def test_coordinates_skip_holders_who_are_no_entry(ran: tuple[t08.Inputs, t08.Run], labelled: tg.Labels,
                                                   every_row: pl.DataFrame) -> None:
    inputs, _ = ran
    half = inputs.entries.filter(pl.col("capped"))  # every other entry: the rest are holders, not sampled
    rows = coordinates(inputs._replace(entries=half), labelled)
    every = every_row
    kept = every.join(half.select("chain", "launch_id", "holder_id"), on=["chain", "launch_id", "holder_id"])
    assert 0 < rows.height < every.height and rows.equals(kept.select(rows.columns))


class Ledgers:
    """A stand-in for `Ledger`: counts the ledgers built and the names asked, and hands every holder `held`."""

    def __init__(self, balance: float | None, held: float) -> None:
        self.built, self.where, self.balance, self.held = 0, set(), balance, held

    def __call__(self, rows: object) -> "Ledgers":
        self.built += 1
        return self

    def at(self, t: int, labels: object, where: str) -> object:
        from types import SimpleNamespace
        self.where.add(where)
        balances = {} if self.balance is None else _Every(self.balance)
        return SimpleNamespace(balances=balances, held=self.held)


class _Every(dict):
    def __init__(self, value: float) -> None:
        super().__init__()
        self.value = value

    def get(self, key: object, default: object = None) -> object:
        return self.value


@pytest.mark.parametrize(("balance", "held", "share"), [(0.25, 0.5, 0.5), (None, 2.0, 0.0), (0.25, 0.0, 0.0)])
def test_the_position_share_reads_one_ledger_a_launch(monkeypatch: pytest.MonkeyPatch, ran: tuple[t08.Inputs, t08.Run],
                                                      labelled: tg.Labels, balance: float | None, held: float,
                                                      share: float) -> None:
    inputs, _ = ran
    fake = Ledgers(balance, held)
    monkeypatch.setattr(t08, "Ledger", fake)
    rows = coordinates(inputs, labelled)
    launches = rows.select("chain", "launch_id").unique()
    assert fake.built == launches.height  # rows come launch by launch: one ledger each
    assert fake.where == {f"{c}:{ln}" for c, ln in launches.iter_rows()}
    assert set(rows["share"].to_list()) == {share}


def test_without_a_usd_price_the_multiple_is_null(monkeypatch: pytest.MonkeyPatch, ran: tuple[t08.Inputs, t08.Run],
                                                  labelled: tg.Labels) -> None:
    from neonrain.tokenharness import price as px
    monkeypatch.setattr(px, "active_usd", lambda launch, series, t: None)
    rows = coordinates(ran[0], labelled)
    assert rows.height > 0 and rows["multiple"].null_count() == rows.height


def test_a_launch_ending_exactly_at_t_plus_h_ends_in_the_window(monkeypatch: pytest.MonkeyPatch,
                                                                 ran: tuple[t08.Inputs, t08.Run],
                                                                 labelled: tg.Labels, every_row: pl.DataFrame) -> None:
    from neonrain.tokenharness import price as px
    inputs = ran[0]
    rows = every_row
    c, ln, last = rows.group_by("chain", "launch_id").agg(pl.col("t").max()).sort("chain", "launch_id").row(0)
    real = px.launches
    monkeypatch.setattr(px, "launches", lambda market: [x._replace(end=last + ts.SYNTHETIC_TARGET.H)
                                                         if (x.chain, x.launch_id) == (c, ln) else x for x in real(market)])
    moved = coordinates(inputs, labelled).filter((pl.col("chain") == c) & (pl.col("launch_id") == ln))
    assert moved.filter(pl.col("t") == last)["ends_in_window"].to_list() != []
    assert moved.filter(pl.col("t") == last)["ends_in_window"].all()


def test_a_metric_no_row_reaches_keeps_the_rows_columns(monkeypatch: pytest.MonkeyPatch,
                                                         ran: tuple[t08.Inputs, t08.Run]) -> None:
    inputs, found = ran
    monkeypatch.setattr(t08, "statistic", lambda test, p, capped: (None, []))
    empty = t08.run(inputs, ts.SYNTHETIC_TARGET, SPANS, groups=GROUPS)
    assert all(frame.height == 0 and frame.schema == found.scored["LSS_holder_own"].schema
               for frame in empty.scored.values())


def undefined(found: t08.Run) -> t08.Run:
    """(a)'s BS_top_now and every statistic but the uncapped S undefined in every cell."""
    pooled = {cell: {**v, "BS_top_now": None} for cell, v in found.pooled.items()}
    stat = {cell: {**{m: None for m in v}, "LSS_holder_own": v["LSS_holder_own"]} for cell, v in found.statistic.items()}
    return found._replace(pooled=pooled, statistic=stat)


def test_an_undefined_metric_carries_its_reason_into_the_lines_and_the_file(ran: tuple[t08.Inputs, t08.Run],
                                                                           tmp_path: Path) -> None:
    inputs, found = ran
    built = t08_lines.lines(undefined(found), ts.SYNTHETIC_TARGET.H)
    assert built.reasons == {"BS_top_now": "no (fold, group) cell defined (TKH-21)"}
    own = {line[0]: line for line in built.own}
    note = t08_lines.own_note(found.scored["LSS_holder_own"], ts.SYNTHETIC_TARGET.H, found.folds)
    assert own[t08.LSD] == (t08.LSD, None, None, f"{note}; undefined: no (fold, group) cell defined (Precision 12)")
    capped = t08_lines.own_note(found.scored["LSS_holder_own_capped"], ts.SYNTHETIC_TARGET.H, found.folds)
    assert own["LSS_holder_own_capped"] == ("LSS_holder_own_capped", None, None,
                                            f"{capped}; undefined: no (fold, group) cell defined (Precision 11)")
    assert own["LSS_holder_own"][1] is not None
    runs = t08_lines.hashes(ts.SYNTHETIC_TARGET, SPANS, GROUPS, t08.SHRINK, inputs.manifest)
    path = tmp_path / "t.tsv"
    t08_lines.write(path, undefined(found), day=DAY, horizon=ts.SYNTHETIC_TARGET.H, runs=runs)
    pooled = [line for line in path.read_text().splitlines() if line.startswith(runs[0]) and "\tBS_top_now\t" in line]
    assert len(pooled) == 1 and "no (fold, group) cell defined (TKH-21)" in pooled[0]
    before = path.read_bytes()
    moved = {cell: {**v, "BSS_top_now": 0.5} for cell, v in undefined(found).pooled.items()}
    with pytest.raises(TrialConflict, match="nothing was written"):
        t08_lines.write(path, undefined(found)._replace(pooled=moved), day=DAY, horizon=ts.SYNTHETIC_TARGET.H, runs=runs)
    assert path.read_bytes() == before


def test_a_seed_with_nothing_defined_has_no_numbers(ran: tuple[t08.Inputs, t08.Run]) -> None:
    found = ran[1]
    nothing = found._replace(statistic={cell: {m: None for m in v} for cell, v in found.statistic.items()})
    assert t08_probe.numbers(nothing, GROUPS) == t08_probe.Seed(None, None, None, None, None, 0, 2, 75)
    rows = pl.DataFrame({"chain": ["a", "b"], "launch_id": ["L", "L"]})
    assert t08_probe.numbers(found._replace(scored={"LSS_holder_own": rows}), GROUPS).launches == 2


def test_the_synthetic_market_takes_its_stable_share_and_an_empty_sample_has_no_median(
        ran: tuple[t08.Inputs, t08.Run]) -> None:
    assert ts.market(pi_stable=0.0).pi_stable == 0.0
    absent = ts.synthetic(0, warmup_days=8, pi_stable=0.0)
    assert absent.manifest == {"synthetic": "seed=0; warmup_days=8; pi_stable=0.0"}
    assert digest((absent.entries, absent.history)) != digest((ran[0].entries.drop("capped"), ran[0].history))
    assert absent.market.observed_until == sy.build(ts.market(8, 0.0), 0)[0].observed_until  # the built market's
    assert ts.scored_past_median(absent._replace(entries=absent.entries.clear())) is None


def test_a_holders_cells_before_its_first_buy_here_are_not_rows(monkeypatch: pytest.MonkeyPatch,
                                                                 ran: tuple[t08.Inputs, t08.Run],
                                                                 labelled: tg.Labels, every_row: pl.DataFrame) -> None:
    inputs = ran[0]
    every = every_row
    key = every.select("chain", "launch_id", "holder_id").row(0)
    cells = every.filter((pl.col("chain") == key[0]) & (pl.col("launch_id") == key[1]) & (pl.col("holder_id") == key[2]))
    later = int(cells["t"].sort()[1])  # its first buy moved after its first cell (a transfer in, then a buy)
    real = t08.first_buys
    monkeypatch.setattr(t08, "first_buys", lambda swaps: {**real(swaps), key: (later, 0, 0)})
    moved = coordinates(inputs, labelled).filter(
        (pl.col("chain") == key[0]) & (pl.col("launch_id") == key[1]) & (pl.col("holder_id") == key[2]))
    assert moved.height == cells.height - 1 and moved["t"].min() == later


def test_twelve_holder_cells_are_rows_not_columns(ran: tuple[t08.Inputs, t08.Run], labelled: tg.Labels,
                                                  every_row: pl.DataFrame) -> None:
    inputs = ran[0]
    counts = every_row.group_by("chain", "launch_id", "holder_id").len().sort(
        "len", "chain", "launch_id", "holder_id")
    chosen, total = [], 0
    for c, ln, h, n in counts.iter_rows():
        if total + n <= 12:
            chosen.append((c, ln, h))
            total += n
    assert total == 12
    few = inputs.entries.join(pl.DataFrame(chosen, schema=["chain", "launch_id", "holder_id"], orient="row"),
                              on=["chain", "launch_id", "holder_id"], how="semi")
    rows = coordinates(inputs._replace(entries=few), labelled)
    assert rows.height == 12 == rows.width and rows.schema["holder_id"] == pl.String


def small_measured(seed: int, pi: float) -> tuple[t08.Run, dict[str, str]]:
    """`t08_probe.measured` on the small market of these pins: importable by name, so a spawned worker can run it."""
    inputs = small_inputs(seed, pi)
    return t08.run(inputs, ts.SYNTHETIC_TARGET, SPANS, groups=GROUPS), inputs.manifest


class Pools(ProcessPoolExecutor):
    """`ProcessPoolExecutor` that records the workers and the start method it is given."""

    made: list[tuple[int | None, str | None]] = []

    def __init__(self, max_workers: int | None = None, mp_context: object = None) -> None:
        Pools.made.append((max_workers, None if mp_context is None else mp_context.get_start_method()))  # type: ignore[attr-defined]
        # refused before any work is sent: a forked worker hangs, polars's pool does not survive a fork (J-013)
        assert Pools.made[-1][1] == "spawn", f"the probe's pool must spawn its workers, not {Pools.made[-1][1]}"
        super().__init__(max_workers, mp_context=mp_context)  # type: ignore[arg-type]


def exact(x: object) -> str:
    """The whole value, floats unrounded: two runs compare exactly."""
    if isinstance(x, pl.DataFrame):
        return repr((x.columns, x.rows()))
    if isinstance(x, dict):
        return repr(sorted((repr(k), exact(v)) for k, v in x.items()))
    if isinstance(x, (list, tuple)):
        return repr([exact(v) for v in x])
    return repr(x)


# Decision: J-126, the coordinator's ruling on the probe's pool: one seed of the small market through two spawned
# workers equals the same seed run in this process, exactly and in order
def test_two_spawned_workers_give_what_one_process_gives(monkeypatch: pytest.MonkeyPatch,
                                                         ran: tuple[t08.Inputs, t08.Run]) -> None:
    monkeypatch.setattr(t08_probe, "measured", small_measured)
    monkeypatch.setattr(t08_probe, "ProcessPoolExecutor", Pools)
    Pools.made.clear()
    pairs = [(0, 0.5), (0, 0.0)]  # the other arm second: the results come back in the pairs' order
    pooled = t08_probe.measured_all(pairs, 2)
    assert Pools.made == [(2, "spawn")]
    alone = (ran[1], ran[0].manifest)  # the same seed and market run in this process (the module fixture)
    assert exact(pooled[0]) == exact(alone)
    assert [m for _, m in pooled] == [{"synthetic": "seed=0; warmup_days=8; pi_stable=0.5"},
                                      {"synthetic": "seed=0; warmup_days=8; pi_stable=0.0"}]
