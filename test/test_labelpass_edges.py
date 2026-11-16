"""The labelling pass's edges (TODO 10.1, R-049, R-050, R-058 (2)): the folder names, the index, the series' bounds,
the restriction to priced launches, the month counts and the written text, on frames and folders made by hand with
made-up addresses (never a real response)."""
import hashlib
from pathlib import Path
from urllib.parse import unquote, urlparse

import polars as pl
import pytest
from test_label_avalanche import write_census
from test_labelpass import JUNE_START, made, quote
from tkh_frames import frame, move, swap

from scripts.checks import labelpass, launchfetch, r2store

QUOTE = {"quote_asset": pl.String, "time": pl.Int64, "usd": pl.Float64}


def test_finished_days_reads_the_whole_number_after_day_and_skips_other_names(tmp_path: Path) -> None:
    for name in ("day_002", "day_123", "day_x12"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "counts.json").write_text("{}")
    (tmp_path / "day_005").mkdir()  # no counts.json: not finished
    assert labelpass.finished_days(tmp_path) == [2, 123]


def test_a_batch_with_no_row_in_the_index_is_refused_and_a_missing_index_too(tmp_path: Path) -> None:
    index = write_census(tmp_path)
    index.write_text("".join(line + "\n" for line in index.read_text().splitlines() if not line.startswith("0\t")))
    with pytest.raises(launchfetch.FetchError, match="has no row in the index"):
        labelpass.read_batches(tmp_path, index)
    index.unlink()
    with pytest.raises(launchfetch.FetchError, match=f"^no index file {index} or no finished batch under {tmp_path}$"):
        labelpass.read_batches(tmp_path, index)


def test_the_batch_table_is_whole_numbers(tmp_path: Path) -> None:
    _, table = labelpass.read_batches(tmp_path, write_census(tmp_path))
    assert table.schema == {"day_index": pl.Int64, "start": pl.Int64}


def test_a_catch_names_its_addresses_and_launches() -> None:
    error = labelpass.CatchError({"0xa": 2, "0xb": 1})
    assert str(error) == "R-058 (1) caught 2 address(es) on 3 launch(es): {'0xa': 2, '0xb': 1}"


def test_read_windows_keeps_the_labels_in_their_order_once_each(tmp_path: Path) -> None:
    frames = made()
    plain = {name: getattr(frames, name) for name in launchfetch.SCHEMAS}
    rows = [("solana", f"L{i % 400:03d}", "pool") for i in range(800)]
    plain["labels"] = frame(rows, launchfetch.SCHEMAS["labels"])
    launchfetch.write_window(launchfetch.window_folder(tmp_path, 1), launchfetch.Window(plain, {"launches_found": 5}))
    assert labelpass.read_windows(tmp_path).labels.rows() == rows[:400]


def test_insider_sets_go_past_a_launch_without_a_create_and_leave_swap_legs_out() -> None:
    frames = made()
    sell = JUNE_START + 500
    swaps = pl.concat([frames.swaps, frame([swap(sell, 9000, "BUYER", "sell", 1.0, 1.0, "VE", launch="E")],
                                           launchfetch.SWAPS)])
    moves = frame([move(sell, 9000, "BUYER", "VE", 1.0, launch="E")], launchfetch.TRANSFERS)  # the sell's own leg
    frames = frames._replace(swaps=swaps, transfers=moves)
    order = pl.DataFrame({"launch_id": ["NO_CREATE", "E"]})
    assert labelpass.insider_sets(frames, order, {"E": {"BUYER"}}) == {"E": {"CREE", "BUYER"}}


def states(series: list[tuple]) -> dict[str, str]:
    """`price_states` of four SOL launches against `series`: (created, observed_until) by name."""
    lives = {"EDGES": (1000, 2600), "EARLY": (999, 1500), "LATE": (1000, 2601), "INSIDE": (1500, 1700)}
    launches = frame([("solana", k, c, o) for k, (c, o) in lives.items()], launchfetch.SCHEMAS["launches"])
    venues = frame([("solana", k, f"V{k}", "curve", 0, c, "SOL") for k, (c, _) in lives.items()],
                   launchfetch.SCHEMAS["venues"])
    return dict(labelpass.price_states(launches, venues, frame(series, QUOTE)).iter_rows())


def test_price_states_include_both_ends_of_the_series_and_its_slack() -> None:
    assert states([("SOL", 1000, 1.0), ("SOL", 2000, 1.0)]) == {  # last + QUOTE_SLACK = 2600
        "EDGES": "ok", "EARLY": "no_usd_price", "LATE": "no_usd_price", "INSIDE": "ok"}
    assert set(states([]).values()) == {"no_sol_venue"}


def test_pick_keeps_the_given_launches_in_every_frame_but_labels() -> None:
    frames = made()._replace(transfers=frame([move(JUNE_START, 1, None, "X", 1.0, launch=k) for k in "BE"],
                                             launchfetch.TRANSFERS),
                             labels=frame([("solana", "POOL", "pool")], launchfetch.SCHEMAS["labels"]))
    kept = labelpass.pick(frames, pl.Series(["E"]))
    for name in ("launches", "venues", "swaps", "transfers", "creates"):
        assert set(getattr(kept, name)["launch_id"]) == {"E"}, name
    assert kept.labels.rows() == [("solana", "POOL", "pool")]


def test_label_keeps_the_launches_in_their_order() -> None:
    names = [f"L{i:04d}" for i in range(1500, 0, -1)]
    launches = frame([("solana", k, 1000, 1000 + launchfetch.AGE - 1) for k in names], launchfetch.SCHEMAS["launches"])
    venues = frame([("solana", k, f"V{k}", "curve", 0, 1000, "WEIRD") for k in names], launchfetch.SCHEMAS["venues"])
    frames = made()._replace(launches=launches, venues=venues, swaps=made().swaps.clear(), creates=made().creates.clear())
    done = labelpass.label(frames, quote())
    assert done.launches["launch_id"].to_list() == names


def test_window_counts_add_up_two_windows_of_one_month() -> None:
    counts = {0: {"launches_found": 2, "left_out": {"a": 1}, "skipped": {}},
              1: {"launches_found": 3, "left_out": {"a": 2}, "skipped": {"s": 1}}}
    months = labelpass.window_counts(counts, pl.DataFrame({"day_index": [0, 1], "start": [JUNE_START, JUNE_START + 9]}))
    assert months == {"2026-06": {"found": 5, "left_out": {"a": 3}, "skipped": {"s": 1}}}
    done = labelpass.label(made(), quote())
    assert labelpass.month_rows(done, {}, pl.DataFrame({"day_index": [], "start": []}))["2026-06"]["found"] == 0


def test_rug_counts_split_the_rows_by_insider() -> None:
    rows = pl.DataFrame({"kind": ["collapse", "insider_dump", "collapse"], "insider": [True, True, False]})
    assert labelpass.rug_counts(rows) == {"rugs_collapse": 2, "rugs_insider_dump": 1, "rugs_insider": 2,
                                          "rugs_not_insider": 1}


def test_a_share_at_either_end_of_the_band_is_inside_it() -> None:
    names = [f"L{i:03d}" for i in range(100)]
    launches = pl.DataFrame({"launch_id": names, "created": [JUNE_START] * 100, "price_state": ["ok"] * 100})
    rugs = pl.DataFrame({"launch_id": names[:1] + names[:50], "kind": ["collapse"] + ["insider_dump"] * 50})
    rates = labelpass.design_rates(labelpass.Labelled(launches, rugs, {}), first_day="2026-06-01")
    assert rates["kinds"]["collapse"] == {"launches": 1, "share": 0.01, "outside_band": False}
    assert rates["kinds"]["insider_dump"] == {"launches": 50, "share": 0.5, "outside_band": False}


def test_quote_span_of_one_row_and_of_none() -> None:
    assert labelpass.quote_span(frame([("SOL", 7, 1.0)], QUOTE)) == {"rows": 1, "first": 7, "last": 7}
    assert labelpass.quote_span(frame([], QUOTE)) == {"rows": 0, "first": None, "last": None}


def test_left_out_cell() -> None:
    assert labelpass.left_out_cell({}) == "0"
    assert labelpass.left_out_cell({"b": 2, "a": 1}) == "3 (a 1, b 2)"


ROW = {"found": 9, "kept": 7, "left_out": {"x": 2}, "no_sol_venue": 1, "no_usd_price": 0, "dead": 4, "alive": 2,
       "rugged": 0, "rugs_collapse": 3, "rugs_insider_dump": 1, "rugs_insider": 1, "rugs_not_insider": 3,
       "skipped": {"a": 1, "b": 4}}
TEXT = """\
| month (UTC) | launched (found) | kept | left out | no SOL venue | no USD price | dead | alive | rugged | rug: collapse \
| rug: insider dump | rugs insider / not | skipped events |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-06 | 9 | 7 | 2 (x 2) | 1 | 0 | 4 | 2 | 0 | 3 | 1 | 1 / 3 | 5 |

R-049 (e) on the design slice (first 30 days of the sample, 6 priced launches):

| kind | launches | share | outside 1% to 50% |
| --- | --- | --- | --- |
| collapse | 0 | n/a | no |
| insider_dump | 4 | 66.67% | yes |

Insider set by create block (R-058 (2)): 2 launches with any create-block buy, 1 with more than one create-block buyer.
"""


def test_markdown_writes_the_whole_text() -> None:
    document = {"months": {"2026-06": ROW}, "create_block": {"launches_with_buy": 2, "launches_over_one_buyer": 1},
                "design": {"days": 30, "launches": 6, "kinds": {
                    "collapse": {"launches": 0, "share": None, "outside_band": False},
                    "insider_dump": {"launches": 4, "share": 4 / 6, "outside_band": True}}}}
    assert labelpass.markdown(document) == TEXT


class Bucket:
    """A fake bucket that answers a GET of an object by its hash, in account `acct` only."""

    def __init__(self, blobs: list[bytes]) -> None:
        self.by_hash = {r2store.hash_of(b): b for b in blobs}
        self.asked: list[str] = []

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        path = unquote(urlparse(url).path)
        assert method == "GET" and "/acct/" in path
        self.asked.append(path.rsplit("/", 1)[1])
        return 200, self.by_hash[path.rsplit("/", 1)[1]]


def test_fetch_windows_passes_a_whole_window_and_completes_a_half_one(tmp_path: Path) -> None:
    frames = made()
    plain = {name: getattr(frames, name) for name in launchfetch.SCHEMAS}
    source, target = tmp_path / "source", tmp_path / "target"
    lines = []
    for day in (1, 3):
        launchfetch.write_window(launchfetch.window_folder(source, day), launchfetch.Window(plain, {"launches_found": day}))
        folder = launchfetch.window_folder(source, day)
        lines += [f"{day}\t{n}\t{r2store.hash_of((folder / n).read_bytes())}" for n in launchfetch.FILES]
    (tmp_path / "index.tsv").write_text("".join(line + "\n" for line in lines))
    launchfetch.write_window(launchfetch.window_folder(target, 1), launchfetch.Window(plain, {"launches_found": 1}))
    half = launchfetch.window_folder(target, 3)
    half.mkdir()
    (half / "launches.parquet").write_bytes((launchfetch.window_folder(source, 3) / "launches.parquet").read_bytes())
    blobs = [(launchfetch.window_folder(source, d) / n).read_bytes() for d in (1, 3) for n in launchfetch.FILES]
    bucket = Bucket(blobs)
    assert labelpass.fetch_windows(bucket, "acct", tmp_path / "index.tsv", target) == [3]
    assert len(bucket.asked) == len(launchfetch.FILES) - 1  # the file already there is kept
    assert sorted(labelpass.read_windows(target).counts) == [1, 3]


def test_write_outputs_makes_the_folder_and_writes_sorted_indented_json(tmp_path: Path) -> None:
    done = labelpass.label(made(), quote())
    out = tmp_path / "a" / "b"
    labelpass.write_outputs(out, done, {"b": 1, "a": [2]})
    labelpass.write_outputs(out, done, {"b": 1, "a": [2]})  # a second pass into the same folder
    assert (out / "month_counts.json").read_text() == '{\n "a": [\n  2\n ],\n "b": 1\n}\n'


def test_read_batches_keeps_arenas_labels_in_their_order_once_each(tmp_path: Path) -> None:
    index = write_census(tmp_path)
    rows = [("avalanche", f"0x{i % 400:03d}", "pool") for i in range(800)]
    for first in (0, 100):
        frame(rows, launchfetch.SCHEMAS["labels"]).write_parquet(tmp_path / f"batch_{first}" / "labels.parquet")
    lines = [line.split("\t") for line in index.read_text().splitlines()]
    index.write_text("".join(f"{d}\t{n}\t{hashlib.sha256((tmp_path / f'batch_{d}' / n).read_bytes()).hexdigest()}\n"
                             for d, n, _ in lines))
    frames, _ = labelpass.read_batches(tmp_path, index)
    assert frames.labels.rows() == rows[:400]
