"""T-08's launches whose transfers are incomplete (scripts/checks/t08_incomplete.py; R-057 as amended 2026-11-18,
NR-F-22): a launch TKH-04 would refuse at a cell the run builds is left out whole, one within the tolerance is kept,
the kept pass the harness's own ledger and the dropped are refused by it, any other refusal still stops, the
synthetic market loses nothing; the phantom-holder bound. Hand-built fixtures; no real rows."""
from pathlib import Path

import polars as pl
import pytest

from neonrain.harness.market import LayoutRefused
from neonrain.tokenharness import price as px
from neonrain.tokenharness import targets as tg
from neonrain.tokenharness.market import (LAUNCHES, LABELS, NEGATIVE_TOLERANCE, QUOTE_USD, SWAPS, TRANSFERS, VENUES,
                                          TokenMarket, chain_labels, check_token_market)
from scripts.checks import labelpass, launchfetch, t08_incomplete, t08_real
from scripts.checks import t08_synthetic as ts

C = 1_000_000
DAY = 86_400
MINTED = 1e9
TOL = NEGATIVE_TOLERANCE * MINTED  # 1.0: a balance of −TOL is read as 0, one below it refused (TKH-04)
CONFIG = tg.TargetConfig()


def launch_rows(launch: str, deficit: float, at: int, back: int | None = None) -> tuple[list, list]:
    """One launch's swaps and transfers: the mint to the curve, a buy of 100 by `a` at C + 10 (a priced print), then
    at `at` a transfer of 100 + `deficit` from `a` to `b`, which leaves `a` at −`deficit`; with `back`, `b` returns
    the deficit to `a` at that second. A row's height is its second, its index the launch's and the row's number:
    keys unique and time never decreasing along the chain's key (TKH-03)."""
    n = 10 * (ord(launch[-1]) - ord("A"))
    swaps = [("sol", launch, C + 10, 11, n + 1, "a", "buy", 100.0, 1.0, f"{launch}-curve")]
    moves = [("sol", launch, C, 1, n, None, f"{launch}-curve", MINTED),
             ("sol", launch, C + 10, 11, n + 1, f"{launch}-curve", "a", 100.0),
             ("sol", launch, at, at - C + 1, n + 2, "a", "b", 100.0 + deficit)]
    if back is not None:
        moves.append(("sol", launch, back, back - C + 1, n + 3, "b", "a", deficit))
    return swaps, moves


def market(launches: list[tuple[str, float, int, int | None]]) -> TokenMarket:
    """A checked market of these launches (alive, observed for 3 days, one curve each) and a whole SOL series."""
    names = [spec[0] for spec in launches]
    swaps, moves = [], []
    for spec in launches:
        s, m = launch_rows(*spec)
        swaps += s
        moves += m
    until = C + 3 * DAY
    built = TokenMarket(
        pl.DataFrame([("sol", n, C, None, "alive", until) for n in names], schema=LAUNCHES, orient="row"),
        pl.DataFrame([("sol", n, f"{n}-curve", "curve", 0, C, "SOL") for n in names], schema=VENUES, orient="row"),
        pl.DataFrame(swaps, schema=SWAPS, orient="row").sort("height", "index"),
        pl.DataFrame(moves, schema=TRANSFERS, orient="row").sort("height", "index"),
        pl.DataFrame([("sol", f"{n}-curve", "pool") for n in names], schema=LABELS, orient="row"),
        pl.DataFrame([("SOL", t, 150.0) for t in range(C - 300, until + 1, DAY)], schema=QUOTE_USD, orient="row"),
        until)
    check_token_market(built)
    return built


def harness_refuses(built: TokenMarket, launch: str) -> bool:
    """Whether the harness's own `targets.launch_labels` refuses the launch (TKH-04)."""
    one = next(x for x in px.launches(built) if x.launch_id == launch)
    mine = built.transfers.filter(pl.col("launch_id") == launch)
    try:
        tg.launch_labels(one, mine, chain_labels(built.labels, "sol"), px.usd_series(built.quote_usd), CONFIG)
    except LayoutRefused:
        return True
    return False


def test_a_deficit_launch_is_found_one_within_the_tolerance_kept() -> None:
    built = market([("LA", 0.0, C + 100, None), ("LB", TOL, C + 100, None), ("LC", 2 * TOL, C + 100, None),
                    ("LD", 1e6, C + 100, None)])
    assert t08_incomplete.incomplete(built, CONFIG) == [("sol", "LC"), ("sol", "LD")]
    # the harness agrees: the kept pass its own ledger at every cell, the found are refused by it
    assert [harness_refuses(built, n) for n in ("LA", "LB", "LC", "LD")] == [False, False, True, True]


def test_only_the_cells_the_run_builds_count() -> None:
    # a deficit made good before the first priced cell (C + 60), or made after the last cell (C + 2 days), is never
    # seen by the run's ledger: kept; one made good only after a cell is refused at that cell
    built = market([("LA", 5.0, C + 20, C + 30), ("LB", 5.0, C + 2 * DAY + 1, None), ("LC", 5.0, C + 20, C + 61),
                    ("LD", 5.0, C + 2 * DAY, None)])
    assert tg.grid(C, None, C + 3 * DAY, CONFIG)[0] == C + 60 and tg.grid(C, None, C + 3 * DAY, CONFIG)[-1] == C + 2 * DAY
    assert t08_incomplete.incomplete(built, CONFIG) == [("sol", "LC"), ("sol", "LD")]
    assert [harness_refuses(built, n) for n in ("LA", "LB", "LC", "LD")] == [False, False, True, True]


def test_a_cell_without_a_price_or_a_quote_builds_no_ledger() -> None:
    built = market([("LA", 5.0, C + 20, C + 4000)])
    no_quote = built._replace(quote_usd=built.quote_usd.filter(pl.col("time") > C + 4000))
    assert t08_incomplete.incomplete(no_quote, CONFIG) == []  # cells to C + 3600 have no quote: dropped_no_quote
    no_price = built._replace(swaps=built.swaps.with_columns(quote_amount=pl.lit(0.1)))  # 15 USD < q_min
    assert t08_incomplete.incomplete(no_price, CONFIG) == []
    assert t08_incomplete.incomplete(built, CONFIG) == [("sol", "LA")]


def test_the_synthetic_market_loses_nothing() -> None:
    inputs = ts.synthetic(0)
    assert t08_incomplete.incomplete(inputs.market, ts.SYNTHETIC_TARGET) == []
    assert t08_incomplete.incomplete(inputs.market, CONFIG) == []


def test_without_leaves_a_launch_out_whole_and_recomputes_observed_until() -> None:
    built = market([("LA", 0.0, C + 100, None), ("LB", 5.0, C + 100, None)])
    late = built.launches.with_columns(observed_until=pl.when(pl.col("launch_id") == "LB").then(C + 4 * DAY)
                                       .otherwise(pl.col("observed_until")))
    quote = pl.DataFrame([("SOL", t, 150.0) for t in range(C - 300, C + 4 * DAY + 1, DAY)], schema=QUOTE_USD,
                         orient="row")
    kept = t08_incomplete.without(built._replace(launches=late, quote_usd=quote, observed_until=C + 4 * DAY),
                                  [("sol", "LB")])
    for name in ("launches", "venues", "swaps", "transfers"):
        assert getattr(kept, name)["launch_id"].unique().to_list() == ["LA"], name
    assert kept.transfers.equals(built.transfers.filter(pl.col("launch_id") == "LA"))  # rows and order kept
    assert kept.observed_until == C + 3 * DAY and kept.quote_usd["time"].max() == C + 3 * DAY - 300
    assert kept.labels.equals(built.labels)  # the labels frame stays whole (address_labels' hash)
    check_token_market(kept)
    same = t08_incomplete.without(built, [])
    assert all(getattr(same, n).equals(getattr(built, n)) for n in built._fields[:6])
    assert same.observed_until == built.observed_until


def test_the_entries_of_the_left_out_launches_are_counted_by_stratum() -> None:
    found = pl.DataFrame([("sol", "LA", "a", False, 0), ("sol", "LB", "a", True, 0), ("sol", "LB", "b", False, 0),
                          ("sol", "LC", "c", True, 0), ("sol", "LC", "d", True, 0), ("eth", "LC", "e", True, 0)],
                         schema=t08_real.ENTRY, orient="row")
    assert t08_incomplete.entry_counts(found, [("sol", "LB"), ("sol", "LC")]) == {
        "uncapped": 1, "capped": 3, "launches": 2}
    assert t08_incomplete.entry_counts(found, []) == {"uncapped": 0, "capped": 0, "launches": 0}


def test_the_notes_count_launches_and_entries() -> None:
    left = {"incomplete_transfers": ["a", "b", "c"], "incomplete_transfers_entries": {"uncapped": 20, "capped": 32,
                                                                                       "launches": 4}}
    assert t08_incomplete.notes(left) == ("incomplete_transfers=3", "incomplete_entries=52")
    with pytest.raises(KeyError):
        t08_incomplete.notes({"launch_not_in_market": 0})


def test_market_leaves_out_an_incomplete_launch_before_its_check() -> None:
    # t08_real.market on frames whose L2 sends more than it received: L2 is left out whole; any other refusal stops
    built = market([("LA", 0.0, C + 100, None), ("LB", 50.0, C + 100, None)])
    frames = labelpass.Frames(built.launches.select(list(launchfetch.LAUNCH_SCHEMA)), built.venues, built.swaps,
                              built.transfers, built.labels, pl.DataFrame(schema=launchfetch.CREATES), {})
    labelled = built.launches.with_columns(price_state=pl.lit("ok"))
    quote = built.quote_usd.vstack(pl.DataFrame([("SOL", C + 4 * DAY, 150.0)], schema=QUOTE_USD, orient="row"))
    kept = t08_real.market(frames, labelled, quote)
    assert kept.launches["launch_id"].to_list() == ["LA"] and kept.swaps["launch_id"].unique().to_list() == ["LA"]
    assert t08_real.left_out_launches(labelled, kept.launches) == [("sol", "LB")]
    broken = frames._replace(swaps=frames.swaps.with_columns(side=pl.lit("hold")))
    with pytest.raises(LayoutRefused, match="side is not buy or sell"):
        t08_real.market(broken, labelled, quote)


def test_any_other_refusal_still_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    # only Ledger.at's refusal (TKH-04's rule) marks a launch incomplete: a refusal from anywhere else is raised
    built = market([("LA", 0.0, C + 100, None)])

    def other(launch: object, series: object, t: int) -> None:
        raise LayoutRefused("another refusal")
    monkeypatch.setattr(px, "active_usd", other)
    with pytest.raises(LayoutRefused, match="another refusal"):
        t08_incomplete.incomplete(built, CONFIG)


def entries(pairs: list[tuple[str, str]]) -> pl.DataFrame:
    return pl.DataFrame([("sol", ln, h, False, 0) for ln, h in pairs], schema=t08_real.ENTRY, orient="row")


def test_never_falls_reads_transfers_out_after_the_last_buy() -> None:
    swaps = pl.DataFrame([("sol", "L", 10, 1, 0, "a", "buy", 1.0, 1.0, "v"), ("sol", "L", 20, 2, 5, "a", "buy", 1.0, 1.0, "v"),
                          ("sol", "L", 30, 3, 0, "a", "sell", 1.0, 1.0, "v"),
                          ("sol", "L", 10, 1, 1, "b", "buy", 1.0, 1.0, "v"), ("sol", "L", 10, 1, 2, "c", "buy", 1.0, 1.0, "v"),
                          ("sol", "L", 10, 1, 3, "d", "buy", 1.0, 1.0, "v"), ("sol", "M", 50, 9, 0, "a", "buy", 1.0, 1.0, "v")],
                         schema=SWAPS, orient="row")
    moves = pl.DataFrame([("sol", "L", 20, 2, 4, "a", "x", 1.0), ("sol", "L", 20, 2, 5, "a", "x", 1.0),  # at or before
                          ("sol", "L", 20, 2, 6, "b", "x", 1.0),  # b: after its buy, same second, later key
                          ("sol", "L", 25, 4, 0, "x", "c", 1.0),  # c: only receives
                          ("sol", "M", 40, 8, 0, "a", "x", 1.0),  # another launch's out, before a's buy there
                          ("sol", "L", 9, 0, 0, "d", "x", 1.0)], schema=TRANSFERS, orient="row")
    found = entries([("L", "a"), ("L", "b"), ("L", "c"), ("L", "d"), ("M", "a")])
    assert t08_incomplete.never_falls(found, swaps, moves) == {("sol", "L", "a"), ("sol", "L", "c"),
                                                                ("sol", "L", "d"), ("sol", "M", "a")}
    later = moves.vstack(pl.DataFrame([("sol", "L", 21, 3, 0, "a", "x", 1.0)], schema=TRANSFERS, orient="row"))
    assert ("sol", "L", "a") not in t08_incomplete.never_falls(found, swaps, later)


def rows(spec: list[tuple[str, str, int, bool, bool]]) -> pl.DataFrame:
    return pl.DataFrame([("sol", ln, h, past, capped, ends) for ln, h, past, capped, ends in spec],
                        schema={"chain": pl.String, "launch_id": pl.String, "holder_id": pl.String, "past": pl.Int64,
                                "capped": pl.Boolean, "ends_in_window": pl.Boolean}, orient="row")


def test_the_phantom_bound_reads_the_uncapped_scored_rows_and_their_launches() -> None:
    found = rows([("L1", "a", 3, False, False), ("L1", "a", 3, False, False), ("L1", "b", 9, False, False),
                  ("L2", "c", 3, False, False), ("L3", "a", 2, False, False), ("L4", "a", 5, True, False),
                  ("L5", "a", 5, False, True)])
    phantoms = {("sol", "L1", "a"), ("sol", "L3", "a"), ("sol", "L4", "a"), ("sol", "L5", "a")}
    assert t08_incomplete.phantom_bound(found, phantoms) == {
        "rows": 2, "of_rows": 4, "row_share": 0.5, "launches": 1, "of_launches": 2, "launch_share": 0.5}
    assert t08_incomplete.phantom_bound(found.clear(), phantoms) == {
        "rows": 0, "of_rows": 0, "row_share": None, "launches": 0, "of_launches": 0, "launch_share": None}


def test_the_dry_run_names_a_ledger_refusal_and_gives_no_inputs(monkeypatch: pytest.MonkeyPatch,
                                                               tmp_path: Path) -> None:
    from test_t08_real_assembly import stored
    windows, held, quote_path, labels_path = stored(tmp_path)
    report, inputs = t08_real.assemble(windows, held, quote_path, labels_path, {})
    assert inputs is not None and report["refused"] == []
    assert report["left_out"]["incomplete_transfers"] == []
    assert report["left_out"]["incomplete_transfers_entries"] == {"uncapped": 0, "capped": 0, "launches": 0}

    def refused(built: object, config: object) -> None:
        raise LayoutRefused("sol:L1 at 5: x has balance -3.0, below −1e−9 × minted 1.0")
    monkeypatch.setattr(tg, "labels", refused)
    report, inputs = t08_real.assemble(windows, held, quote_path, labels_path, {})
    assert inputs is None and report["ledgers"] is None and report["phantom"] is None
    assert report["refused"] == ["T-08: the harness refused a kept launch's ledger: sol:L1 at 5: x has balance -3.0, "
                                 "below −1e−9 × minted 1.0"]


def test_the_dry_assembly_counts_a_left_out_launch_and_its_entries(tmp_path: Path) -> None:
    # the stored universe with L1's mint missing: its curve sends 100 it never received, so L1 is left out whole
    from test_t08_real import frames, labelled
    from test_t08_real_assembly import stored
    windows, held, quote_path, labels_path = stored(tmp_path)
    plain = {name: getattr(frames(), name) for name in launchfetch.SCHEMAS}
    plain["transfers"] = plain["transfers"].filter(pl.col("from_id").is_not_null())
    launchfetch.write_window(launchfetch.window_folder(windows, 0), launchfetch.Window(plain, {"n": 0}))
    labelled(("ok", "ok")).write_parquet(labels_path)
    report, inputs = t08_real.assemble(windows, held, quote_path, labels_path, {})
    assert inputs is not None and report["refused"] == []
    assert report["left_out"]["incomplete_transfers"] == ["L1"]
    assert report["left_out"]["incomplete_transfers_entries"] == {"uncapped": 1, "capped": 0, "launches": 1}
    assert inputs.market.launches["launch_id"].to_list() == ["L2"] and inputs.market.transfers.height == 0
    assert inputs.entries["launch_id"].to_list() == ["L2"]  # L1's entry left out with it
    assert (report["market"]["launches"], report["market"]["entries"]) == (1, 1)
    # every kept cell of L2 (4 early offsets, then hourly to 6 days: 144) has its ledger built; none has a holder
    assert report["ledgers"] == {"launches": 1, "cells": 148}
    assert report["phantom"]["of_rows"] == 0
