"""The viewer's list of hashes (R-062 (6)): which files of a data folder the viewer reads, the checkpoint snapshot,
and the committed `data/viewer.tsv` read back. Offline: a made-up data folder, no R2."""
import hashlib
import re
from pathlib import Path

from scripts.checks import frontend, pull, viewerlist


def folder(tmp_path: Path) -> Path:
    """A data folder with every kind of file the viewer reads, and some it does not."""
    data = tmp_path / "nr-data"
    for frames, batch in (("universe", "day_001"), ("avax/census", "batch_112800")):
        (data / frames / batch).mkdir(parents=True)
        for name in (*viewerlist.FRAMES, "venues", "creates"):
            (data / frames / batch / f"{name}.parquet").write_bytes(name.encode())
        (data / frames / batch / "counts.json").write_text("{}")
        (data / frames / "index.tsv").write_text("x")
    (data / "quote").mkdir()
    (data / "quote" / "solusd.parquet.ckpt").write_bytes(b'{"g": 1}\n{"g": 2}\n{"g"')
    (data / "avax" / "quote").mkdir(parents=True)
    (data / "avax" / "quote" / "avax_usd.parquet").write_bytes(b"whole")
    (data / "avax" / "quote" / "avax_usd.parquet.ckpt").write_bytes(b"left over\n")
    (data / "names").mkdir()
    (data / "names" / "avalanche.jsonl").write_text('{"name": "x"}\n')
    (data / "avax" / "exits").mkdir(parents=True)
    for name in ("index.json", "legs.parquet", "entries.parquet"):
        (data / "avax" / "exits" / name).write_bytes(name.encode())
    (data / "avax" / "histories").mkdir(parents=True)
    (data / "avax" / "histories" / "histories.jsonl").write_text("{}\n")
    (data / "live" / "avalanche" / "0xabc").mkdir(parents=True)
    (data / "live" / "avalanche" / "0xabc" / "launches.parquet").write_bytes(b"live")
    return data


def test_the_files_listed_are_those_the_viewer_reads(tmp_path: Path) -> None:
    found = viewerlist.viewer_files(folder(tmp_path))
    assert found == [
        "universe/day_001/launches.parquet", "universe/day_001/swaps.parquet", "universe/day_001/transfers.parquet",
        "universe/day_001/labels.parquet", "quote/solusd.parquet.ckpt",
        "avax/census/batch_112800/launches.parquet", "avax/census/batch_112800/swaps.parquet",
        "avax/census/batch_112800/transfers.parquet", "avax/census/batch_112800/labels.parquet",
        "avax/quote/avax_usd.parquet", "names/avalanche.jsonl",
        "avax/exits/index.json", "avax/exits/legs.parquet", "avax/exits/entries.parquet",
    ]


def test_an_exit_index_missing_a_file_is_not_listed(tmp_path: Path) -> None:
    data = folder(tmp_path)
    (data / "avax" / "exits" / "legs.parquet").unlink()
    assert not [p for p in viewerlist.viewer_files(data) if "exits" in p or "histories" in p]


def test_the_frames_follow_the_networks_table() -> None:
    assert [n.frames for n in frontend.NETWORKS] == ["universe", "avax/census"]
    assert [n.series for n in frontend.NETWORKS] == ["quote/solusd.parquet", "avax/quote/avax_usd.parquet"]


def test_a_checkpoint_is_cut_at_its_last_whole_line(tmp_path: Path) -> None:
    data = folder(tmp_path)
    assert viewerlist.snapshot(data / "quote" / "solusd.parquet.ckpt") == b'{"g": 1}\n{"g": 2}\n'
    assert viewerlist.snapshot(data / "names" / "avalanche.jsonl") == b'{"name": "x"}\n'
    (data / "half.ckpt").write_bytes(b"no line yet")
    assert viewerlist.snapshot(data / "half.ckpt") == b""


def test_write_lists_and_stores_the_same_bytes(tmp_path: Path) -> None:
    data = folder(tmp_path)
    stored: list[bytes] = []
    out = tmp_path / "viewer.tsv"
    rows = viewerlist.write(data, out, stored.append)
    assert [r.sha256 for r in rows] == [hashlib.sha256(b).hexdigest() for b in stored]
    assert [r.size for r in rows] == [len(b) for b in stored]
    assert pull.parse(out.read_text()) == sorted(rows)
    assert b"\r" not in out.read_bytes() and out.read_text().startswith("# The files the viewer")


def test_a_pull_of_the_list_rebuilds_what_the_viewer_reads(tmp_path: Path) -> None:
    data = folder(tmp_path)
    blobs: dict[str, bytes] = {}
    rows = viewerlist.rows(data, lambda b: blobs.update({hashlib.sha256(b).hexdigest(): b}))

    def fetch(name: str, dest: Path) -> int:
        dest.write_bytes(blobs[name])
        return len(blobs[name])

    copy = tmp_path / "copy"
    counts = pull.pull(rows, copy, fetch, lambda _: None)
    assert counts["fetched"] == len(rows) == 14
    assert viewerlist.viewer_files(copy) == viewerlist.viewer_files(data)


def test_the_committed_list_parses_and_names_only_viewer_files(root: Path) -> None:
    text = (root / "data" / "viewer.tsv").read_text()
    rows = pull.parse(text)
    shapes = re.compile(r"^(universe|avax/census)/[^/]+/(launches|swaps|transfers|labels)\.parquet$"
                        r"|^(quote/solusd|avax/quote/avax_usd)\.parquet(\.ckpt)?$|^names/(solana|avalanche)\.jsonl$"
                        r"|^avax/exits/(index\.json|legs\.parquet|entries\.parquet)$")
    assert rows and all(shapes.match(r.path) for r in rows)
    assert {"avax/exits/index.json", "avax/exits/legs.parquet", "avax/exits/entries.parquet"} <= {r.path for r in rows}
    assert text == pull.render(rows, viewerlist.HEADER)
