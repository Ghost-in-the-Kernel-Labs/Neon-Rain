"""R-058 (2): Avalanche's census batches read by the labelling pass (`labelpass.read_batches`, `scripts/chain/label.py
--chain avalanche`), on batches made by hand in the shapes `scripts/checks/avaxframes.py` writes (made-up addresses;
never a real response). Two launches: A in batch 100, created the last second of May; B in batch 0, the first second
of June; each one curve buy whose mint shares its key. The AVAX series is 1 USD and covers both."""
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest
from tkh_frames import frame, move, swap

from scripts.chain import label
from scripts.checks import labelpass, launchfetch

AGE = launchfetch.AGE
MAY_END = int(datetime(2026, 5, 31, 23, 59, 59, tzinfo=UTC).timestamp())
JUNE_START = MAY_END + 1
BATCHES = {100: ("0xa", MAY_END), 0: ("0xb", JUNE_START)}
ARENA_LABELS = [("avalanche", "0xpad", "pool"), ("avalanche", "0xreserve", "contract")]


def batch_frames(launch: str, created: int, extra: list[tuple] = ()) -> dict[str, pl.DataFrame]:
    """One batch's six frames: a launch on its curve, one buy at (created + 100, index 2) and its mint there."""
    venue = f"0xpad:{launch}"
    plain = {"launches": [("avalanche", launch, created, created + AGE - 1)],
             "venues": [("avalanche", launch, venue, "curve", 0, created, "AVAX")],
             "swaps": [swap(created + 100, 2, "BUYER", "buy", 100.0, 30.0, venue, launch, "avalanche")],
             "transfers": [move(created + 100, 2, None, "BUYER", 100.0, launch, "avalanche"), *extra],
             "labels": ARENA_LABELS, "creates": [("avalanche", launch, "CREATOR", created, 0)]}
    return {name: frame(plain[name], launchfetch.SCHEMAS[name]) for name in launchfetch.SCHEMAS}


def write_census(folder: Path, extra: list[tuple] = ()) -> Path:
    """Both batches under `folder` and their index.tsv; `extra` transfers go to batch 100."""
    lines = []
    for first, (launch, created) in BATCHES.items():
        where = folder / f"batch_{first}"
        counts = {"launches_found": 1, "launches_kept": 1, "left_out": {}, "skipped": {"zero_amount": first // 100}}
        launchfetch.write_window(where, launchfetch.Window(batch_frames(launch, created, extra if first else ()), counts))
        lines += [f"{first}\t{n}\t{hashlib.sha256((where / n).read_bytes()).hexdigest()}" for n in launchfetch.FILES]
    (folder / "index.tsv").write_text("".join(line + "\n" for line in lines))
    return folder / "index.tsv"


def write_quote(path: Path, last: int = JUNE_START + AGE + 1000) -> Path:
    frame([("AVAX", MAY_END - 1000, 1.0), ("AVAX", last, 1.0)],
          {"quote_asset": pl.String, "time": pl.Int64, "usd": pl.Float64}).write_parquet(path)
    return path


def test_read_batches_in_id_order_with_arenas_labels_once_and_a_table_by_first_launch(tmp_path: Path) -> None:
    index = write_census(tmp_path)
    unfinished = tmp_path / "batch_200"
    launchfetch.write_window(unfinished, launchfetch.Window(batch_frames("0xc", JUNE_START), {}))
    (unfinished / "counts.json").unlink()
    frames, table = labelpass.read_batches(tmp_path, index)
    assert frames.launches["launch_id"].to_list() == ["0xb", "0xa"] and sorted(frames.counts) == [0, 100]
    assert frames.labels.rows() == ARENA_LABELS
    assert table.rows() == [(0, JUNE_START), (100, MAY_END)]


def test_the_month_counts_take_a_batchs_counts_to_its_first_launchs_creation_month(tmp_path: Path) -> None:
    frames, table = labelpass.read_batches(tmp_path, write_census(tmp_path))
    quote = labelpass.read_quote(write_quote(tmp_path / "q.parquet"))
    document = labelpass.month_counts(frames, labelpass.label(frames, quote), quote, table)
    months = document["months"]
    assert (months["2026-05"]["found"], months["2026-05"]["kept"], months["2026-05"]["skipped"]) == (1, 1, {"zero_amount": 1})
    assert (months["2026-06"]["found"], months["2026-06"]["kept"], months["2026-06"]["skipped"]) == (1, 1, {"zero_amount": 0})


def test_a_file_that_differs_from_its_hash_or_has_no_row_is_refused(tmp_path: Path) -> None:
    index = write_census(tmp_path)
    (tmp_path / "batch_0" / "counts.json").write_text(json.dumps({"launches_found": 2}))
    with pytest.raises(launchfetch.FetchError, match="batch_0/counts.json"):
        labelpass.read_batches(tmp_path, index)
    write_census(tmp_path)
    index.write_text("".join(line + "\n" for line in index.read_text().splitlines() if "swaps" not in line))
    with pytest.raises(launchfetch.FetchError, match="swaps.parquet"):
        labelpass.read_batches(tmp_path, index)


def test_a_caught_mint_refuses_the_reading_with_its_counts(tmp_path: Path) -> None:
    index = write_census(tmp_path, [move(MAY_END + 50, 9, None, "GIFT", 5.0, "0xa", "avalanche")])
    with pytest.raises(labelpass.CatchError) as raised:
        labelpass.read_batches(tmp_path, index)
    assert raised.value.caught == {"GIFT": 1}


def test_a_batch_with_no_launch_is_refused(tmp_path: Path) -> None:
    write_census(tmp_path)
    empty = {name: frame([], launchfetch.SCHEMAS[name]) for name in launchfetch.SCHEMAS}
    launchfetch.write_window(tmp_path / "batch_300", launchfetch.Window(empty, {"launches_found": 1}))
    lines = [f"300\t{n}\t{hashlib.sha256((tmp_path / 'batch_300' / n).read_bytes()).hexdigest()}"
             for n in launchfetch.FILES]
    with (tmp_path / "index.tsv").open("a") as out:
        out.write("".join(line + "\n" for line in lines))
    with pytest.raises(launchfetch.FetchError, match=r"\[300\]"):
        labelpass.read_batches(tmp_path, tmp_path / "index.tsv")


def command(tmp_path: Path, quote: Path, more: tuple[str, ...] = ()) -> list[str]:
    return ["--chain", "avalanche", "--windows", str(tmp_path), "--index", str(tmp_path / "index.tsv"),
            "--quote", str(quote), "--out", str(tmp_path / "out"), *more]


def test_the_command_labels_the_batches_and_writes_the_month_table(tmp_path: Path,
                                                                    capsys: pytest.CaptureFixture) -> None:
    write_census(tmp_path)
    assert label.main(command(tmp_path, write_quote(tmp_path / "q.parquet"))) == 0
    assert pl.read_parquet(tmp_path / "out" / "launches_labelled.parquet").height == 2
    assert "| 2026-05 | 1 | 1 |" in capsys.readouterr().out


def test_the_command_returns_a_catch_or_an_unpriced_launch_to_the_ruling_tier(tmp_path: Path) -> None:
    write_census(tmp_path, [move(MAY_END + 50, 9, None, "GIFT", 5.0, "0xa", "avalanche")])
    assert label.main(command(tmp_path, write_quote(tmp_path / "q.parquet"))) == label.RULING
    write_census(tmp_path)
    assert label.main(command(tmp_path, write_quote(tmp_path / "q.parquet", last=JUNE_START))) == label.RULING
    assert not (tmp_path / "out").exists()


def test_the_command_refuses_avalanche_without_an_index_or_with_a_download(tmp_path: Path) -> None:
    quote = write_quote(tmp_path / "q.parquet")
    plain = ["--chain", "avalanche", "--windows", str(tmp_path), "--quote", str(quote), "--out", str(tmp_path / "o")]
    assert label.main(plain) == 2
    assert label.main(command(tmp_path, quote, ("--from-r2", str(tmp_path / "index.tsv")))) == 2
    assert label.main(["--windows", str(label.ROOT), "--quote", str(quote), "--out", str(tmp_path / "o")]) == 2
    assert label.main(command(tmp_path, quote)) == 1  # no index file and no batch: refused, not an empty pass
    write_census(tmp_path)
    (tmp_path / "index.tsv").unlink()
    assert label.main(command(tmp_path, quote)) == 1
