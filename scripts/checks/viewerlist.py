"""What the viewer reads under `--data`, as a list of hashes (R-062 (6)): `data/viewer.tsv`, which `scripts/pull_data.py`
fills a data folder from. `scripts/viewer_list.py` is its command; this is its logic.

The files, read off the viewer's own code (`scripts/checks/frontend.py`'s NETWORKS, `frontheat.py`, `frontnames.py`):
  * each network's frames, `<frames>/<batch>/{launches,swaps,transfers,labels}.parquet` (frontend: launches and swaps;
    frontheat: transfers and labels); `venues`, `creates` and `counts.json` sit beside them and are not read;
  * each network's quote series, `<series>` when whole, else its checkpoint `<series>.ckpt` (frontend.usd_series);
  * each network's names table, `names/<network>.jsonl` (frontnames.table), when there is one;
  * the exit index, `avax/exits/{index.json,legs.parquet,entries.parquet}` (frontexits, R-059's sixth amendment (7)),
    when all three are there; the raw histories it is built from are never listed.
Not listed: `live/` (written by the viewer itself), the lock folders (written by it), and `frontrecord`'s files, which
are the repository's. A checkpoint is still being appended to while its fetch runs, so it is taken as a snapshot cut
at its last whole line (`snapshot`): the bytes hashed are the bytes stored, and a checkpoint read back is whole.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from scripts.checks import frontend, frontexits, frontnames, pull, r2store

FRAMES = ("launches", "swaps", "transfers", "labels")
CHECKPOINT = ".ckpt"
HEADER = """The files the viewer (scripts/frontend.py) reads under its --data folder, by SHA-256 in R2 (R-044, R-062 (6)):
relative path, sha256, bytes. Hashes only: the chain data itself never enters the repository.
Filled into a data folder by: python scripts/pull_data.py --data DIR (docs/LOCAL.md).
Regenerated from a data folder by: .venv/bin/python scripts/viewer_list.py --data /home/user/nr-data --store
(scripts/checks/viewerlist.py: --store puts every listed file in R2 first). A quote series still fetching is listed
as its checkpoint, cut at its last whole line; regenerate when the series are whole."""


def viewer_files(data: Path) -> list[str]:
    """The relative paths (in `/` form) of every file under `data` the viewer reads, by network."""
    found: list[str] = []
    for net in frontend.NETWORKS:
        for name in FRAMES:
            found += [p.relative_to(data).as_posix() for p in sorted((data / net.frames).glob(f"*/{name}.parquet"))]
        series = data / net.series
        checkpoint = series.with_name(series.name + CHECKPOINT)
        found += [p.relative_to(data).as_posix() for p in (series, checkpoint) if p.is_file()][:1]
        names = frontnames.table(data, net.key)
        found += [names.relative_to(data).as_posix()] if names.is_file() else []
    return found + exit_index(data)


def exit_index(data: Path) -> list[str]:
    """The exit index's three files (`frontexits`), when all three are there; else none."""
    found = [f"{frontexits.FOLDER}/{name}" for name in (frontexits.INDEX, frontexits.LEGS, frontexits.ENTRIES)]
    return found if all((data / name).is_file() for name in found) else []


def snapshot(path: Path) -> bytes:
    """The file's bytes; a checkpoint's cut after its last newline (a line being written is not yet a line)."""
    data = path.read_bytes()
    return data[:data.rfind(b"\n") + 1] if path.name.endswith(CHECKPOINT) else data


def rows(data: Path, store: Callable[[bytes], None] | None = None) -> list[pull.Row]:
    """A row per viewer file: its snapshot's hash and size; each snapshot handed to `store` first when one is given."""
    found = []
    for relative in viewer_files(data):
        content = snapshot(data / relative)
        if store is not None:
            store(content)
        found.append(pull.Row(relative, r2store.hash_of(content), len(content)))
    return found


def write(data: Path, out: Path, store: Callable[[bytes], None] | None = None) -> list[pull.Row]:
    """Writes the list for `data` to `out` (LF line ends) and returns its rows."""
    found = rows(data, store)
    out.write_bytes(pull.render(found, HEADER).encode())
    return found
