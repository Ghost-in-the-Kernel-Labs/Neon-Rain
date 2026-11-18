"""T-08's phantom control, `LSS_holder_own_moved` (R-052 (C) 9, Precision 14 of docs/TOKENHARNESS.md): S on the
uncapped stratum's rows of the wallet-entries that are not never-movers (`t08.never_falls`, the dry assembly's one
predicate), written after LSD_holder_own, its note carrying the never-movers' and the largest launch's counts. On the
small synthetic market of test/test_t08_pins.py."""
import polars as pl
import pytest
from t08_small import GROUPS, SPANS, small_inputs, small_run

from scripts.checks import t08, t08_incomplete, t08_lines, t08_real
from scripts.checks import t08_synthetic as ts

H = ts.SYNTHETIC_TARGET.H


@pytest.fixture(scope="module")
def ran() -> tuple[t08.Inputs, t08.Run]:
    return small_run()


def keys(frame: pl.DataFrame) -> list[tuple]:
    return list(frame.select("chain", "launch_id", "holder_id").iter_rows())


def test_the_moved_rows_are_the_uncapped_scored_rows_less_the_never_movers(ran: tuple[t08.Inputs, t08.Run]) -> None:
    inputs, found = ran
    market = inputs.market
    never = t08.never_falls(inputs.entries, market.swaps, market.transfers)
    assert found.never == tuple(sorted(never)) and 0 < len(never) < inputs.entries.height
    uncapped, moved = found.scored["LSS_holder_own"], found.scored[t08.MOVED]
    assert keys(moved) == [k for k in keys(uncapped) if k not in never]
    assert 0 < moved.height < uncapped.height and not moved["capped"].any()
    assert set(found.scored) == {*t08.OWN_METRICS, t08.MOVED}
    defined = [v[t08.MOVED] for v in found.statistic.values() if v[t08.MOVED] is not None]
    assert defined and any(v[t08.MOVED] != v["LSS_holder_own"] for v in found.statistic.values()
                           if v[t08.MOVED] is not None)


def test_with_no_never_mover_it_is_the_criterion_and_with_all_it_is_undefined(monkeypatch: pytest.MonkeyPatch) -> None:
    inputs = small_inputs()
    monkeypatch.setattr(t08, "never_falls", lambda *a: set())
    none = t08.run(inputs, ts.SYNTHETIC_TARGET, SPANS, groups=GROUPS)
    assert none.never == ()
    assert all(v[t08.MOVED] == v["LSS_holder_own"] for v in none.statistic.values())
    assert none.scored[t08.MOVED].equals(none.scored["LSS_holder_own"])
    every = set(keys(inputs.entries))
    monkeypatch.setattr(t08, "never_falls", lambda *a: every)
    gone = t08.run(inputs, ts.SYNTHETIC_TARGET, SPANS, groups=GROUPS)
    assert all(v[t08.MOVED] is None for v in gone.statistic.values()) and gone.scored[t08.MOVED].height == 0
    last = t08_lines.lines(gone, H).own[-1]
    assert last[:3] == (t08.MOVED, None, None)
    assert last[3].endswith("; undefined: no (fold, group) cell defined (Precision 14)")
    assert "never_mover_rows=" in last[3] and "thin_folds" in last[3]


def test_it_is_written_last_with_its_note(ran: tuple[t08.Inputs, t08.Run]) -> None:
    _, found = ran
    own = t08_lines.lines(found, H, ("incomplete_transfers=19", "incomplete_entries=52")).own
    assert [line[0] for line in own[-5:]] == [*t08.OWN_METRICS, t08.LSD, t08.MOVED]
    assert t08_lines.ORDER == (*t08.OWN_METRICS, t08.LSD, t08.MOVED)
    head = t08_lines.own_note(found.scored[t08.MOVED], H, found.folds)
    assert own[-1][3] == f"{head}; {t08_lines.moved_note(found)}; incomplete_transfers=19; incomplete_entries=52"
    assert own[-1][1] is not None and own[-1][2] is not None


def frame(rows: list[tuple[str, str, int]]) -> pl.DataFrame:
    """Scored rows: (launch, holder, t), uncapped, three past positions, not ending in the window."""
    return pl.DataFrame([{"chain": "sol", "launch_id": ln, "holder_id": h, "t": t, "past": 3, "capped": False,
                          "ends_in_window": False} for ln, h, t in rows])


def test_the_note_counts_the_never_movers_and_the_largest_launch(ran: tuple[t08.Inputs, t08.Run]) -> None:
    _, found = ran
    rows = frame([("L1", "a", 1), ("L1", "a", 2), ("L1", "b", 1), ("L2", "c", 1), ("L3", "d", 1), ("L3", "d", 2)])
    made = found._replace(scored={**found.scored, "LSS_holder_own": rows},
                          never=(("sol", "L1", "a"), ("sol", "L3", "d"), ("sol", "L9", "z")))
    assert t08_lines.moved_note(made) == "never_mover_rows=4/6; never_mover_launches=2/3; largest_launch_rows=3/6"
    empty = found._replace(scored={**found.scored, "LSS_holder_own": rows.clear()}, never=())
    assert t08_lines.moved_note(empty) == "never_mover_rows=0/0; never_mover_launches=0/0; largest_launch_rows=0/0"


def test_the_never_mover_predicate_is_one_function() -> None:
    # R-052 (C) 9: the dry assembly's phantom bound and the metric read the same function, never a second copy
    assert not hasattr(t08_incomplete, "never_falls") and not hasattr(t08_incomplete, "latest")
    assert "t08.never_falls(" in open(t08_real.__file__).read()


def test_the_largest_launch_is_keyed_by_chain_and_launch(ran: tuple[t08.Inputs, t08.Run]) -> None:
    _, found = ran
    rows = frame([("L1", "a", 1), ("L1", "b", 1)])
    rows = pl.concat([rows, rows.head(1).with_columns(pl.lit("avax").alias("chain"))])  # the same id on another chain
    made = found._replace(scored={**found.scored, "LSS_holder_own": rows}, never=())
    assert t08_lines.moved_note(made).endswith("largest_launch_rows=2/3")
