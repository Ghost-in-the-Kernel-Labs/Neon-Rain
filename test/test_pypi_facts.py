"""The registry layers of R-038 as pure functions: cooldown, publisher, advisories, the wheel to read, the folder to unpack in."""
from datetime import UTC, datetime
from pathlib import Path

from scripts.checks import pypi_facts

NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)


def test_the_cooldown_is_seven_whole_days() -> None:
    assert pypi_facts.cooldown_problem("2026-10-25T12:00:00Z", NOW) is None
    assert pypi_facts.cooldown_problem("2026-10-25T12:00:01Z", NOW) == (
        "uploaded 2026-10-25T12:00:01Z, 6 days before now: the cooldown is 7 days")
    assert pypi_facts.cooldown_problem("2026-11-01T11:00:00Z", NOW) == (
        "uploaded 2026-11-01T11:00:00Z, 0 days before now: the cooldown is 7 days")
    assert pypi_facts.cooldown_problem("2026-10-30T12:00:00Z", NOW, days=2) is None
    assert pypi_facts.COOLDOWN_DAYS == 7


def test_an_offset_time_is_compared_in_utc() -> None:
    assert pypi_facts.cooldown_problem("2026-10-25T14:00:00+02:00", NOW) is None


def test_the_publisher_is_read_from_the_attestation_bundles() -> None:
    github = {"kind": "GitHub", "repository": "pallets/click", "workflow": "publish.yaml", "environment": "publish"}
    assert pypi_facts.publisher({"attestation_bundles": [{"publisher": github}]}) == "GitHub:pallets/click:publish.yaml"
    other = {"kind": "GitLab", "repository": "g/p", "workflow_filepath": "ci.yml"}
    assert pypi_facts.publisher({"attestation_bundles": [{"publisher": other}, {"publisher": github}]}) == (
        "GitHub:pallets/click:publish.yaml+GitLab:g/p:ci.yml")
    assert pypi_facts.publisher({"attestation_bundles": [{"publisher": github}, {"publisher": github}]}) == (
        "GitHub:pallets/click:publish.yaml")
    assert pypi_facts.publisher({"attestation_bundles": [{"publisher": {}}]}) == "?"


def test_no_attestation_is_none() -> None:
    assert pypi_facts.publisher(None) == "none"
    assert pypi_facts.publisher({}) == "none"
    assert pypi_facts.publisher({"attestation_bundles": []}) == "none"
    assert pypi_facts.publisher({"attestation_bundles": "x"}) == "none"
    assert pypi_facts.publisher({"attestation_bundles": [{}]}) == "?"


def test_a_changed_publisher_is_a_question() -> None:
    assert pypi_facts.publisher_change("GitHub:a/b:w", "GitHub:a/b:w") is None
    assert pypi_facts.publisher_change("GitHub:a/b:w", "none") == "publisher changed from GitHub:a/b:w to none"
    assert pypi_facts.publisher_change("none", "GitHub:a/b:w") == "publisher changed from none to GitHub:a/b:w"


def test_advisory_ids_are_sorted_and_empty_is_none_found() -> None:
    assert pypi_facts.advisory_ids({}) == []
    assert pypi_facts.advisory_ids({"vulns": "x"}) == []
    assert pypi_facts.advisory_ids({"vulns": [{"id": "PYSEC-2"}, {"id": "MAL-1"}, {"id": "GHSA-x"}]}) == ["GHSA-x", "MAL-1", "PYSEC-2"]


FILES = [
    {"filename": "p-1.tar.gz", "packagetype": "sdist", "sha256": "s"},
    {"filename": "p-1-cp312-cp312-manylinux_2_28_x86_64.whl", "packagetype": "bdist_wheel", "sha256": "m"},
    {"filename": "p-1-cp312-cp312-win_amd64.whl", "packagetype": "bdist_wheel", "sha256": "w"},
    {"filename": "p-1-py3-none-any.whl", "packagetype": "bdist_wheel", "sha256": "a"},
]


def test_the_pure_python_wheel_is_preferred_then_the_linux_one_and_an_sdist_never() -> None:
    assert pypi_facts.pick_wheel(FILES) == FILES[3]
    assert pypi_facts.pick_wheel(FILES[:3]) == FILES[1]
    assert pypi_facts.pick_wheel(FILES[:1]) is None
    assert pypi_facts.pick_wheel([FILES[2]]) is None


def test_only_a_wheel_the_lock_holds_is_picked() -> None:
    assert pypi_facts.pick_wheel(FILES, {"m", "s"}) == FILES[1]
    assert pypi_facts.pick_wheel(FILES, {"s", "w"}) is None
    assert pypi_facts.pick_wheel(FILES, set()) is None


def test_abi3_and_other_python_tags_follow_the_same_rule() -> None:
    abi3 = {"filename": "p-1-cp39-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl", "packagetype": "bdist_wheel", "sha256": "b"}
    arm = {"filename": "p-1-cp312-cp312-manylinux_2_28_aarch64.whl", "packagetype": "bdist_wheel", "sha256": "c"}
    old = {"filename": "p-1-cp311-cp311-manylinux_2_28_x86_64.whl", "packagetype": "bdist_wheel", "sha256": "d"}
    assert pypi_facts.pick_wheel([arm, old, abi3]) == abi3
    assert pypi_facts.pick_wheel([arm, old]) is None


def test_members_that_would_unpack_outside_are_named() -> None:
    names = ["a/b.py", "/etc/x", "a/../../x", "..", "a\\b", "a/..b/c", "x.dist-info/RECORD"]
    assert pypi_facts.unsafe_members(names) == ["/etc/x", "a/../../x", "..", "a\\b"]


def test_a_folder_inside_the_repository_or_not_empty_is_refused(tmp_path: Path) -> None:
    repo, free = tmp_path / "repo", tmp_path / "free"
    (repo / "sub").mkdir(parents=True)
    free.mkdir()
    assert pypi_facts.dest_problem(free / "new", repo) is None
    assert pypi_facts.dest_problem(free, repo) is None
    assert pypi_facts.dest_problem(repo / "sub", repo) == f"{repo / 'sub'} is inside the repository: unpack outside it"
    assert pypi_facts.dest_problem(repo, repo) == f"{repo} is inside the repository: unpack outside it"
    (free / "f").write_text("x")
    assert pypi_facts.dest_problem(free, repo) == f"{free} is not empty: use a new empty folder"
    assert pypi_facts.dest_problem(free / "f", repo) == f"{free / 'f'} is not empty: use a new empty folder"
