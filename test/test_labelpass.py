"""TODO 10.1: the labelling pass (R-049, R-050) on launches made by hand with made-up addresses.

The quote series is 1 USD a SOL, so a swap's price is its quote over its tokens and it qualifies from a quote of 20.
Five launches on one curve each: A (created the last second of May, alive), B (created the first second of June, dead),
C (quoted in another coin: no SOL venue), D (born after the series ends: no USD price) and E (June, a collapse; its
create transaction had one buyer). A trade is (time offset from creation, holder, side, tokens, quote)."""
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

import polars as pl
from tkh_frames import frame, move, swap

from scripts.checks import labelpass, launchfetch, r2store

AGE = launchfetch.AGE


def epoch(text: str) -> int:
    """UTC epoch seconds of an ISO timestamp."""
    return int(datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp())


MAY_END, JUNE_START = epoch("2026-05-31T23:59:59"), epoch("2026-06-01T00:00:00")
SERIES = [("SOL", MAY_END - 1000, 1.0), ("SOL", JUNE_START + AGE + 1000, 1.0)]
AFTER = JUNE_START + AGE + 5000  # past the series' last row plus its slack
SPECS = {"A": (MAY_END, "SOL"), "B": (JUNE_START, "SOL"), "C": (JUNE_START + 10, "WEIRD"), "D": (AFTER, "SOL"),
         "E": (JUNE_START + 20, "SOL")}
TRADES = {
    "A": [(100, "H1", "buy", 100.0, 30.0), (AGE - 1000, "H2", "buy", 100.0, 30.0)],  # a swap in the last day: alive
    "B": [(100, "H1", "buy", 100.0, 30.0)],
    "C": [(100, "H1", "buy", 100.0, 30.0)],
    "D": [(100, "H1", "buy", 100.0, 30.0)],
    "E": [(100, "H1", "buy", 100.0, 30.0), (200, "H3", "sell", 1000.0, 20.0)],  # 0.3 then 0.02: a collapse
}


def made() -> labelpass.Frames:
    """The five launches' frames as the fetcher writes them."""
    launches, venues, swaps, transfers, creates = [], [], [], [], []
    for name, (created, quote) in SPECS.items():
        launches.append(("solana", name, created, created + AGE - 1))
        venues.append(("solana", name, f"V{name}", "curve", 0, created, quote))
        for i, (offset, who, side, tokens, quoted) in enumerate(TRADES[name]):
            swaps.append(swap(created + offset, i, who, side, tokens, quoted, f"V{name}", launch=name))
        creates.append(("solana", name, f"CRE{name}", created, 7))
    swaps.append(swap(JUNE_START + 20, 7005, "BUYER", "buy", 5.0, 1.0, "VE", launch="E"))  # E's create transaction
    plain = {"launches": launches, "venues": venues, "swaps": swaps, "transfers": transfers, "creates": creates,
             "labels": []}
    frames = {name: frame(plain[name], launchfetch.SCHEMAS[name]) for name in launchfetch.SCHEMAS}
    return labelpass.Frames(**frames, counts={})


def quote() -> pl.DataFrame:
    """The 1-USD series."""
    return frame(SERIES, {"quote_asset": pl.String, "time": pl.Int64, "usd": pl.Float64})


def table(starts: list[int]) -> pl.DataFrame:
    """A windows table: day_index and start."""
    return pl.DataFrame({"day_index": list(range(len(starts))), "start": starts})


def test_create_buyers_are_the_holders_of_the_create_transaction() -> None:
    swaps = frame([swap(10, 7001, "BUYER", "buy", 1.0, 1.0, "V"), swap(10, 7999, "BUYER2", "buy", 1.0, 1.0, "V"),
                   swap(10, 8001, "OTHER_TX", "buy", 1.0, 1.0, "V"), swap(11, 7005, "OTHER_HEIGHT", "buy", 1.0, 1.0, "V"),
                   swap(10, 7005, "ELSEWHERE", "buy", 1.0, 1.0, "V", launch="L2")], launchfetch.SWAPS)
    creates = frame([("solana", "L1", "CRE", 10, 7), ("solana", "L2", "CRE2", 99, 7)], launchfetch.CREATES)
    assert labelpass.create_buyers(swaps, creates) == {"L1": {"BUYER", "BUYER2"}}


def test_the_insider_set_is_the_creator_the_create_buyers_and_their_receivers() -> None:
    frames = made()
    frames = frames._replace(transfers=frame([move(5000, 1, "BUYER", "FRIEND", 1.0, launch="E")], launchfetch.TRANSFERS))
    buyers = labelpass.create_buyers(frames.swaps, frames.creates)
    assert buyers == {"E": {"BUYER"}}
    sets = labelpass.insider_sets(frames, frames.launches.filter(pl.col("launch_id") == "E"), buyers)
    assert sets == {"E": {"CREE", "BUYER", "FRIEND"}}


def test_price_states() -> None:
    frames = made()
    states = dict(labelpass.price_states(frames.launches, frames.venues, quote()).iter_rows())
    assert states == {"A": "ok", "B": "ok", "C": "no_sol_venue", "D": "no_usd_price", "E": "ok"}


def test_dead_and_alive_in_their_months_and_unpriced_launches_counted_apart() -> None:
    frames = made()
    done = labelpass.label(frames, quote())
    kinds = dict(done.launches.select("launch_id", "end_kind").iter_rows())
    assert kinds["A"] == "alive" and kinds["B"] == "dead" and kinds["E"] == "dead"
    counts = {1: {"launches_found": 3, "launches_kept": 1, "left_out": {"pool_event_no_venue": 2},
                  "skipped": {"curve_extra_lamports": 4}}, 0: {"launches_found": 2, "launches_kept": 2, "left_out": {},
                                                               "skipped": {}}}
    months = labelpass.month_rows(done, counts, table([MAY_END - 30, JUNE_START + 30]))
    assert list(months) == ["2026-05", "2026-06"]
    may, june = months["2026-05"], months["2026-06"]
    assert (may["kept"], may["alive"], may["dead"], may["found"]) == (1, 1, 0, 2)
    assert (june["kept"], june["alive"], june["dead"], june["rugged"], june["found"]) == (4, 0, 2, 0, 3)
    assert (june["no_sol_venue"], june["no_usd_price"]) == (1, 1)
    assert june["left_out"] == {"pool_event_no_venue": 2} and june["skipped"] == {"curve_extra_lamports": 4}


def test_a_rug_row_is_joined_through_and_counted_by_kind_and_insider() -> None:
    done = labelpass.label(made(), quote())
    assert done.rugs.select("launch_id", "kind", "rug_time", "detected", "insider").rows() == [
        ("E", "collapse", JUNE_START + 20 + 100, JUNE_START + 20 + 200, False)]
    assert done.insiders["E"] == {"CREE", "BUYER"}
    june = labelpass.month_rows(done, {}, table([]))["2026-06"]
    assert (june["rugs_collapse"], june["rugs_insider_dump"], june["rugs_insider"], june["rugs_not_insider"]) == (1, 0, 0, 1)


def test_design_rates_cover_the_first_thirty_days_only() -> None:
    done = labelpass.label(made(), quote())
    rates = labelpass.design_rates(done, first_day="2026-05-31", days=30)
    assert rates["launches"] == 3  # A, B and E: C and D have no price
    assert rates["kinds"]["collapse"] == {"launches": 1, "share": 1 / 3, "outside_band": False}
    assert rates["kinds"]["insider_dump"]["outside_band"] is True  # 0 of 3 is under 1%
    short = labelpass.design_rates(done, first_day="2026-05-31", days=1)
    assert short["launches"] == 1 and short["kinds"]["collapse"]["launches"] == 0  # only A is created the first day


def test_markdown_has_a_row_a_month_and_the_design_table() -> None:
    done = labelpass.label(made(), quote())
    frames = made()
    document = labelpass.month_counts(frames, done, quote(), table([]))
    text = labelpass.markdown(document)
    assert "| 2026-05 |" in text and "| 2026-06 |" in text and "| collapse | 1 | 33.33% | no |" in text
    assert text.count("\n| 2026-0") == 2
    assert document["quote"] == {"rows": 2, "first": SERIES[0][1], "last": SERIES[1][1]}


def test_read_windows_skips_a_window_without_counts_and_joins_the_rest(tmp_path: Path) -> None:
    frames = made()
    plain = {name: getattr(frames, name) for name in launchfetch.SCHEMAS}
    launchfetch.write_window(launchfetch.window_folder(tmp_path, 2), launchfetch.Window(plain, {"launches_found": 5}))
    unfinished = launchfetch.window_folder(tmp_path, 4)
    launchfetch.write_window(unfinished, launchfetch.Window(plain, {}))
    (unfinished / "counts.json").unlink()
    read = labelpass.read_windows(tmp_path)
    assert sorted(read.counts) == [2] and read.launches.height == 5
    assert labelpass.read_windows(tmp_path, days=[0]).launches.height == 0


def test_write_outputs_and_the_json_roundtrip(tmp_path: Path) -> None:
    done = labelpass.label(made(), quote())
    document = labelpass.month_counts(made(), done, quote(), table([]))
    paths = labelpass.write_outputs(tmp_path / "out", done, document)
    assert [p.name for p in paths] == ["launches_labelled.parquet", "rugs.parquet", "month_counts.json"]
    assert pl.read_parquet(paths[0]).height == 5 and pl.read_parquet(paths[1]).height == 1
    assert json.loads(paths[2].read_text())["months"]["2026-05"]["alive"] == 1


class Bucket:
    """A fake bucket that answers a GET of an object by its hash."""

    def __init__(self, blobs: list[bytes]) -> None:
        self.by_hash = {r2store.hash_of(b): b for b in blobs}

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        assert method == "GET"
        return 200, self.by_hash[unquote(urlparse(url).path).rsplit("/", 1)[1]]


def test_fetch_windows_downloads_a_whole_window_by_hash(tmp_path: Path) -> None:
    source = tmp_path / "source"
    frames = made()
    plain = {name: getattr(frames, name) for name in launchfetch.SCHEMAS}
    launchfetch.write_window(launchfetch.window_folder(source, 3), launchfetch.Window(plain, {"launches_found": 5}))
    folder = launchfetch.window_folder(source, 3)
    lines = [f"3\t{name}\t{r2store.hash_of((folder / name).read_bytes())}" for name in launchfetch.FILES]
    half = [f"5\t{name}\t{'0' * 64}" for name in launchfetch.FILES[:3]]  # a window not whole is not fetched
    index = tmp_path / "index.tsv"
    index.write_text("".join(line + "\n" for line in lines + half))
    bucket = Bucket([(folder / name).read_bytes() for name in launchfetch.FILES])
    target = tmp_path / "target"
    assert labelpass.fetch_windows(bucket, "acct", index, target) == [3]
    assert labelpass.read_windows(target).launches.height == 5
    assert labelpass.fetch_windows(bucket, "acct", index, target) == []


def test_read_windows_labels_a_minted_address_other_than_the_curve_contract(tmp_path: Path) -> None:
    # R-057 (1): stored windows are labelled on reading (the R2 files are not rewritten); the curve's mint is not
    frames = made()
    plain = {name: getattr(frames, name) for name in launchfetch.SCHEMAS}
    plain["transfers"] = frame([move(JUNE_START, 1, None, "VB", 1e9, launch="B"),
                                move(JUNE_START, 2, None, "VAULT", 1e9, launch="B"),
                                move(JUNE_START + 20, 1, None, "VAULT", 1e9, launch="E")],
                               launchfetch.SCHEMAS["transfers"])
    plain["labels"] = frame([("solana", "VB", "pool")], launchfetch.SCHEMAS["labels"])
    launchfetch.write_window(launchfetch.window_folder(tmp_path, 2), launchfetch.Window(plain, {"launches_found": 5}))
    read = labelpass.read_windows(tmp_path)
    assert read.labels.rows() == [("solana", "VB", "pool"), ("solana", "VAULT", "contract")]
