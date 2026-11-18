"""The viewer's data pulled from R2 (R-062 (6), `docs/LOCAL.md`): the list's files, each downloaded by its SHA-256 into
the data folder at its relative path, as a library; `scripts/pull_data.py` is its command. Or copied from a local clone
of Neon-Rain-Data (R-064): `copier` takes each file from the same relative path under the clone's `chain/` folder.

The list (`data/viewer.tsv`, written by `scripts/checks/viewerlist.py`): `#` lines are comments, every other line is
`relative path<TAB>sha256<TAB>bytes`, the path in `/` form, relative, with no `..`, no backslash and no drive. A file
already in place with the listed size and hash is skipped, so a pull interrupted is resumed by running it again; any
other is fetched through `fetch(hash, dest)` (r2store.get: a temp file beside dest, renamed into place only when the
bytes hash to the name), or through `copier` (the same: a temp file, renamed only when its bytes hash to the row), so a
refused or half-done download leaves the old file, or none, never a wrong one. Standard
library only: it runs on the viewer's lock (`requirements-viewer.lock`) on Windows, and reads no clock or network itself.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from scripts.checks import r2store

CHUNK = 1 << 20
FIELDS = 3
SOURCE_FOLDER = "chain"  # in a clone of Neon-Rain-Data, the folder that mirrors the list (Data D-003)


class ListError(Exception):
    """A list line that is not `path<TAB>sha256<TAB>bytes`, or a path that could leave the data folder."""


class SourceError(Exception):
    """A listed file a local clone lacks, or whose bytes there do not hash to the list."""


class Row(NamedTuple):
    """One file of the list."""
    path: str
    sha256: str
    size: int


def safe_path(text: str) -> str:
    """The path if it is relative, in `/` form, with no `..`, `.`, empty part, backslash or drive; else ListError."""
    pure = PurePosixPath(text)
    parts = text.split("/")
    if not text or pure.is_absolute() or "\\" in text or ":" in text or any(p in ("", ".", "..") for p in parts):
        raise ListError(f"not a plain relative path: {text!r}")
    return text


def parse(text: str) -> list[Row]:
    """The rows of a list's text; ListError naming the line of the first bad one, or a path listed twice."""
    rows: list[Row] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        try:
            if len(fields) != FIELDS:
                raise ListError(f"{len(fields)} fields, not {FIELDS}")
            if not fields[2].isdigit():
                raise ListError(f"size {fields[2]!r} is not a whole number")
            rows.append(Row(safe_path(fields[0]), r2store.check_hash(fields[1]), int(fields[2])))
        except (ListError, r2store.R2Error) as error:
            raise ListError(f"line {number}: {error}") from error
    paths = [row.path for row in rows]
    if len(set(paths)) != len(paths):
        raise ListError("a path is listed twice")
    return rows


def render(rows: list[Row], header: str) -> str:
    """The list's text: each header line as a `#` comment, then the rows sorted by path."""
    comments = [f"# {line}".rstrip() for line in header.splitlines()]
    return "\n".join([*comments, *(f"{r.path}\t{r.sha256}\t{r.size}" for r in sorted(rows))]) + "\n"


def hash_file(path: Path) -> str:
    """The SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def present(dest: Path, row: Row) -> bool:
    """Whether the file is in place with the row's size and hash."""
    return dest.is_file() and dest.stat().st_size == row.size and hash_file(dest) == row.sha256


def inside(path: Path, folder: Path) -> bool:
    """Whether the resolved path is the folder or below it."""
    path, folder = path.resolve(), folder.resolve()
    return path == folder or folder in path.parents


def copier(source: Path, data: Path) -> Callable[[str, Path], int]:
    """A fetch for `pull` that copies from a local folder: `dest`'s path under `data`, read at the same path under
    `source`, through a temp file beside dest, renamed into place only when the bytes hash to `name`. A file missing
    there, or leading outside `source`, or of other bytes, raises SourceError and leaves nothing behind. Returns the
    byte count. No network."""
    def fetch(name: str, dest: Path) -> int:
        origin = source.joinpath(dest.relative_to(data))
        if not inside(origin, source) or not origin.is_file():
            raise SourceError(f"not in the source: {origin}")
        digest, size = hashlib.sha256(), 0
        handle, temp = tempfile.mkstemp(dir=dest.parent, prefix=".pull-")
        try:
            with os.fdopen(handle, "wb") as out, origin.open("rb") as source_file:
                for chunk in iter(lambda: source_file.read(CHUNK), b""):
                    digest.update(chunk)
                    out.write(chunk)
                    size += len(chunk)
            if digest.hexdigest() != name:
                raise SourceError(f"refused: {origin} hashes to {digest.hexdigest()}, the list says {name}; "
                                  "nothing written")
            os.replace(temp, dest)
        finally:
            Path(temp).unlink(missing_ok=True)
        return size
    return fetch


def pull(rows: list[Row], data: Path, fetch: Callable[[str, Path], int],
         say: Callable[[str], None]) -> dict[str, int]:
    """Every row into `data`: skipped when present, else fetched; a refused one is said and counted, the rest go on.
    Returns the counts (`listed`, `skipped`, `fetched`, `failed`) and bytes (`fetched_bytes`, `listed_bytes`)."""
    counts = {"listed": len(rows), "skipped": 0, "fetched": 0, "failed": 0, "fetched_bytes": 0,
              "listed_bytes": sum(r.size for r in rows)}
    for at, row in enumerate(rows, 1):
        dest = data.joinpath(*row.path.split("/"))
        if not inside(dest, data):
            raise ListError(f"{row.path} leads outside {data}")
        if present(dest, row):
            counts["skipped"] += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            fetch(row.sha256, dest)
        except (r2store.R2Error, SourceError, OSError) as error:
            counts["failed"] += 1
            say(f"[{at}/{len(rows)}] FAILED {row.path}: {error}")
            continue
        if dest.stat().st_size != row.size:
            counts["failed"] += 1
            say(f"[{at}/{len(rows)}] FAILED {row.path}: {dest.stat().st_size} bytes, the list says {row.size}")
            continue
        counts["fetched"] += 1
        counts["fetched_bytes"] += row.size
        say(f"[{at}/{len(rows)}] {row.path} ({row.size:,} bytes)")
    return counts


def summary(counts: dict[str, int], data: Path) -> str:
    """One line for the end of a pull."""
    mb = counts["listed_bytes"] / 1e6
    text = (f"{counts['listed']} files listed ({mb:.1f} MB) in {data}: {counts['fetched']} fetched "
            f"({counts['fetched_bytes'] / 1e6:.1f} MB), {counts['skipped']} already in place, {counts['failed']} failed")
    return text + ("; run the same command again to retry them" if counts["failed"] else "")
