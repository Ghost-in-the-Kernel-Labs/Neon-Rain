"""The viewer exported as a standalone package (Ghost's order 2026-11-18): the code a reviewer runs on their own machine,
with none of the repository's records. CLI: `scripts/export_viewer.py --out DIR [--data DATA]`.

What goes in (`members`): exactly the viewer's import closure (`portable.closure`, from `scripts/frontend.py`), the
page (`scripts/frontend/`), `requirements-viewer.lock`, and a README written from `scripts/export/README.md`. Nothing
else: no decision log, journal, agent instructions, documents, tests or data lists. Without the repository's documents
the record panel says "not in this package" (`frontrecord.NOT_HERE`), and the viewer's refusal of a data folder inside
the repository does not apply to the package (`frontend.inside_repository`), so `DIR/data` may hold the sample.

The sample (`--data`): the rows of `data/viewer.tsv` under `avax/census/` and `names/avalanche.jsonl`, each copied
from DATA and checked against the list's SHA-256 (a mismatch is refused, not copied). No Solana frame, no quote series,
no `live/`. Chain data never enters the repository: DIR must be outside it, and so is the zip (`DIR.zip`, with
`DIR.zip.sha256` beside it). DIR must be new or empty: the export never deletes.

`leaks` greps the package's text for what should not leave (`LEAKS`); the CLI prints each hit and copies on: code
comments citing decision ids are fine, and a hit is a question for the person shipping it."""
from __future__ import annotations

import hashlib
import re
import shutil
import zipfile
from pathlib import Path

from scripts.checks import frontnames, portable

PAGE = "scripts/frontend"
README = "scripts/export/README.md"
LISTING = "data/viewer.tsv"
SAMPLE_PREFIX = "avax/census/"
SAMPLE_NAMES = frontnames.table(Path(), "avalanche").as_posix()  # the names folder is frontnames' alone
LEAKS = {
    "interview": re.compile(r"interview", re.IGNORECASE),
    "session URL": re.compile(r"claude\.ai/code"),
    "email address": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
    "key or token": re.compile(r"\b(?:ghp_|github_pat_|sk-|AKIA|xox[bp]-)[A-Za-z0-9_-]{8,}|BEGIN [A-Z ]*PRIVATE KEY"),
    "machine path": re.compile(r"/home/user|/tmp/claude"),
}
README_INTERNAL = re.compile(r"\b(?:R|J|HAR|TKH|MOD|AGT)-\d+|theGhost|CLAUDE\.md|docs/|\bagent|\bAI\b|Claude")


def members(root: Path) -> list[Path]:
    """The repository files the package copies, relative to root: the closure, the page, the lock."""
    page = sorted(path.relative_to(root) for path in (root / PAGE).rglob("*") if path.is_file())
    return portable.closure(root) + page + [Path(portable.VIEWER_LOCK)]


def sample_rows(listing: str) -> list[tuple[str, str, int]]:
    """(relative path, sha256, bytes) of the listed files the sample holds: Avalanche's census and names."""
    rows = []
    for line in listing.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        path, sha, size = line.split("\t")
        if path.startswith(SAMPLE_PREFIX) or path == SAMPLE_NAMES:
            rows.append((path, sha, int(size)))
    return rows


def digest(path: Path) -> str:
    """A file's SHA-256, read in blocks."""
    found = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            found.update(block)
    return found.hexdigest()


def copy_sample(data: Path, out: Path, rows: list[tuple[str, str, int]]) -> list[str]:
    """Copy each listed file from data to out/data; the problems (missing, wrong hash) of those not copied."""
    problems = []
    for path, sha, _ in rows:
        source = data / path
        if not source.is_file():
            problems.append(f"{path}: not in {data}")
        elif digest(source) != sha:
            problems.append(f"{path}: its bytes do not hash to {LISTING}'s")
        else:
            dest = out / "data" / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
    return problems


def readme(template: str, launches: int | None) -> str:
    """The reviewer's README: the template with its sample section, or with none when no sample is packed."""
    sample = "" if launches is None else (
        "\n## The sample data\n\n"
        f"`data/` holds {launches:,} Arena launchpad launches from a census of Avalanche's C-Chain, each with its swaps, "
        "transfers and address labels for its first 7 days, and a table of token names. Point the viewer at it:\n\n"
        "```sh\n.venv/bin/python -X utf8 scripts/frontend.py --data data\n```\n\n"
        "(Windows: `.venv\\Scripts\\python -X utf8 scripts\\frontend.py --data data`.) Pick a launch in the token box, "
        "or type a name. A live fetch writes under `data/live`.\n")
    empty = ("\n## An empty data folder works\n\nStarted over an empty folder, the page loads and says there are no "
             "launches frames under it; live tokens still work: Newest launches, or an address, then Count and Fetch."
             "\n")
    return template.replace("{sample}", empty + sample)


def leaks(files: dict[str, str]) -> list[str]:
    """`path:line: kind: text` for each line of the package's text that matches a LEAKS pattern."""
    found = []
    for name, text in sorted(files.items()):
        for number, line in enumerate(text.splitlines(), 1):
            found += [f"{name}:{number}: {kind}: {line.strip()[:120]}" for kind, pattern in LEAKS.items()
                      if pattern.search(line)]
    return found


def readme_problems(text: str) -> list[str]:
    """What the README must never say: a LEAKS hit, an internal id or path, a mention of AI or agents."""
    hits = leaks({"README.md": text})
    hits += [f"README.md: names {m.group(0)!r}" for m in README_INTERNAL.finditer(text)]
    return hits


def out_problem(out: Path, root: Path) -> str | None:
    """Why the package may not be written to out: inside the repository, or a folder that is not new and empty."""
    out = out.resolve()
    if out == root or root in out.parents:
        return f"{out} is inside the repository: export outside it"
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        return f"{out} is not a new or empty folder"
    if out.with_suffix(".zip").exists():
        return f"{out.with_suffix('.zip')} exists already"
    return None


def build(root: Path, out: Path, data: Path | None, launches: int | None) -> dict:
    """Write the package to out (checked by `out_problem` first) and its zip beside it; what was written."""
    out.mkdir(parents=True, exist_ok=True)
    texts = {}
    for member in members(root):
        dest = out / member
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / member, dest)
        texts[member.as_posix()] = (root / member).read_text(encoding="utf-8")
    text = readme((root / README).read_text(encoding="utf-8"), launches)
    (out / "README.md").write_text(text, encoding="utf-8")
    texts["README.md"] = text
    problems = copy_sample(data, out, sample_rows((root / LISTING).read_text())) if data else []
    archive = zip_folder(out)
    return {"members": len(texts), "leaks": leaks(texts), "readme": readme_problems(text), "data": problems,
            "zip": archive, "sha256": digest(archive)}


def zip_folder(out: Path) -> Path:
    """`out.zip` beside out, every file under one top folder named as out, in a fixed order; its `.sha256` beside."""
    archive = out.with_suffix(".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as handle:
        for path in sorted((p for p in out.rglob("*") if p.is_file()), key=lambda p: p.relative_to(out).as_posix()):
            handle.write(path, (Path(out.name) / path.relative_to(out)).as_posix())
    sha = digest(archive)
    archive.with_name(archive.name + ".sha256").write_text(f"{sha}  {archive.name}\n")
    return archive
