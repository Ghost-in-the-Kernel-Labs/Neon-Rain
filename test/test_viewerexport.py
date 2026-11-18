"""The viewer's standalone package (`scripts/checks/viewerexport.py`, `scripts/export_viewer.py`), offline and with no
chain data: exactly the import closure, the page, the lock and a README; the README says nothing internal; the sample
is checked by hash; the package's own data folder is not refused, the repository still is."""
import hashlib
import zipfile
from pathlib import Path

import pytest

from scripts import export_viewer as cli
from scripts import frontend
from scripts.checks import portable
from scripts.checks import viewerexport as x

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def package(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("export") / "neon-rain-viewer"
    assert cli.main(["--out", str(out)]) == 0
    return out


def test_the_package_is_the_closure_the_page_the_lock_and_the_readme(package: Path) -> None:
    held = sorted(path.relative_to(package).as_posix() for path in package.rglob("*") if path.is_file())
    page = [path.relative_to(ROOT).as_posix() for path in (ROOT / x.PAGE).rglob("*") if path.is_file()]
    want = [path.as_posix() for path in portable.closure(ROOT)] + page + [portable.VIEWER_LOCK, "README.md"]
    assert held == sorted(want) and len(held) == len(set(want))
    assert "scripts/frontend.py" in held and "scripts/frontend/index.html" in held
    for internal in ("theGhost.md", "CLAUDE.md", "docs", "test", ".claude", "data", "harness", "TODO.md"):
        assert not (package / internal).exists(), internal
    for member in [m for m in held if m != "README.md"]:
        assert (package / member).read_bytes() == (ROOT / member).read_bytes(), member


def test_the_zip_holds_the_package_under_one_folder_and_its_hash_beside(package: Path) -> None:
    archive = package.with_suffix(".zip")
    with zipfile.ZipFile(archive) as handle:
        names = handle.namelist()
    assert names == sorted(names) and all(name.startswith("neon-rain-viewer/") for name in names)
    assert len(names) == sum(1 for path in package.rglob("*") if path.is_file())
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert (package.parent / "neon-rain-viewer.zip.sha256").read_text() == f"{sha}  neon-rain-viewer.zip\n"


def test_the_readme_names_no_internal_path_and_no_interview(package: Path) -> None:
    text = (package / "README.md").read_text()
    assert x.readme_problems(text) == [] and "interview" not in text.lower() and "/home/" not in text
    assert "{sample}" not in text and "## The sample data" not in text and "## An empty data folder works" in text
    for needed in ("--require-hashes -r requirements-viewer.lock", "python -X utf8 scripts", "PowerShell",
                   "macOS", "Shared for evaluation only; all rights reserved.", "429", "7 days", "2,000", "10,000"):
        assert needed in text, needed
    assert "617 Arena" in x.readme((ROOT / x.README).read_text(), 617)


def test_the_readme_check_catches_what_must_not_leave() -> None:
    bad = "See theGhost.md and R-062; an agent; mail ghost@example.com; claude.ai/code/x; /home/user/nr-data; Interview"
    kinds = " ".join(x.readme_problems(bad))
    for word in ("interview", "session URL", "email address", "machine path", "theGhost", "R-062", "agent"):
        assert word in kinds, word
    assert x.leaks({"a.py": "token = 'ghp_" + "A" * 20 + "'\nfine\n"}) == [f"a.py:1: key or token: token = 'ghp_{'A' * 20}'"]


def test_the_sample_is_avalanches_census_and_names_checked_by_hash(tmp_path: Path) -> None:
    good, bad = b"launches", b"swaps"
    listing = "\n".join(["# a comment", f"avax/census/b1/launches.parquet\t{hashlib.sha256(good).hexdigest()}\t8",
                         f"avax/census/b1/swaps.parquet\t{'0' * 64}\t5", f"names/avalanche.jsonl\t{'1' * 64}\t3",
                         f"universe/w1/swaps.parquet\t{'2' * 64}\t1", f"quote/solusd.parquet.ckpt\t{'3' * 64}\t1",
                         f"avax/quote/avax_usd.parquet.ckpt\t{'4' * 64}\t1", f"names/solana.jsonl\t{'5' * 64}\t1", ""])
    rows = x.sample_rows(listing)
    assert [row[0] for row in rows] == ["avax/census/b1/launches.parquet", "avax/census/b1/swaps.parquet",
                                        "names/avalanche.jsonl"]
    data = tmp_path / "data-in"
    (data / "avax/census/b1").mkdir(parents=True)
    (data / "avax/census/b1/launches.parquet").write_bytes(good)
    (data / "avax/census/b1/swaps.parquet").write_bytes(bad)
    out = tmp_path / "out"
    assert x.copy_sample(data, out, rows) == [
        f"avax/census/b1/swaps.parquet: its bytes do not hash to {x.LISTING}'s",
        f"names/avalanche.jsonl: not in {data}",
    ]
    assert (out / "data/avax/census/b1/launches.parquet").read_bytes() == good
    assert not (out / "data/avax/census/b1/swaps.parquet").exists()


def test_the_listed_sample_is_avalanche_only() -> None:
    rows = x.sample_rows((ROOT / x.LISTING).read_text())
    assert rows and all(path.startswith(x.SAMPLE_PREFIX) or path == x.SAMPLE_NAMES for path, _, _ in rows)
    assert {path.rsplit("/", 1)[1] for path, _, _ in rows} == {
        "launches.parquet", "swaps.parquet", "transfers.parquet", "labels.parquet", "avalanche.jsonl"}


def test_the_export_is_refused_inside_the_repository_or_over_a_folder_in_use(tmp_path: Path) -> None:
    assert x.out_problem(ROOT / "export", ROOT) == f"{ROOT / 'export'} is inside the repository: export outside it"
    assert cli.main(["--out", str(ROOT)]) == 2
    (tmp_path / "used").mkdir()
    (tmp_path / "used/keep.txt").write_text("mine")
    assert x.out_problem(tmp_path / "used", ROOT) == f"{tmp_path / 'used'} is not a new or empty folder"
    (tmp_path / "zipped.zip").write_text("")
    assert x.out_problem(tmp_path / "zipped", ROOT) == f"{tmp_path / 'zipped.zip'} exists already"
    assert x.out_problem(tmp_path / "new", ROOT) is None
    assert (tmp_path / "used/keep.txt").read_text() == "mine"


def test_a_data_folder_inside_is_refused_in_the_repository_not_in_the_package(tmp_path: Path) -> None:
    assert frontend.inside_repository(ROOT, ROOT / "data") and frontend.inside_repository(ROOT, ROOT)
    assert not frontend.inside_repository(tmp_path, tmp_path / "data")  # the package: no mark of the repository
    assert not frontend.inside_repository(ROOT, tmp_path / "data")
    for mark in frontend.REPOSITORY_MARKS:
        repo = tmp_path / mark.strip(".")
        repo.mkdir()
        (repo / mark).write_text("")
        assert frontend.inside_repository(repo, repo / "data"), mark
