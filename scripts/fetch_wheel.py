"""R-038 step 1: download a wheel by its hash into a new empty folder outside the repository, unpack it, install nothing.

    python3 -I scripts/fetch_wheel.py NAME VERSION DEST

DEST gets `tree/` (the unpacked wheel), `wheel/` (the downloaded file) and `facts.json` (upload time, the cooldown
verdict, the publisher PyPI attests, the advisories PyPI and OSV list, Requires-Dist). If NAME VERSION is what
requirements.lock pins, only a wheel whose hash the lock holds is taken. Nothing in the wheel is imported or run; a
member that would unpack outside DEST stops it. A layer the network does not answer is written as "unreachable",
which is not a pass (docs/rules/dependencies.md).
"""
import hashlib
import json
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.checks import pypi_facts, supply_chain  # noqa: E402

PYPI = "https://pypi.org"


def get(url: str, body: bytes | None = None) -> bytes | None:
    """The answer to a request: b"" for a 404 (PyPI has nothing there), None for a network that does not answer."""
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"} if body else {})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return answer.read()
    except urllib.error.HTTPError as error:
        return b"" if error.code == 404 else None
    except (urllib.error.URLError, TimeoutError):
        return None


def unreachable(what: str) -> str:
    print(f"{what}: UNREACHABLE (a blocked layer is not a passed layer)")
    return "unreachable"


def advisories(name: str, version: str, listed: list[dict[str, str]]) -> dict[str, object]:
    """PyPI's own list of the version's advisories, and OSV's answer ("unreachable" when OSV does not answer)."""
    query = json.dumps({"package": {"name": name, "ecosystem": "PyPI"}, "version": version}).encode()
    answer = get("https://api.osv.dev/v1/query", query)
    osv = unreachable("OSV") if answer is None else pypi_facts.advisory_ids(json.loads(answer or b"{}"))
    return {"pypi": sorted(v["id"] for v in listed), "osv": osv}


def unpack(archive: Path, tree: Path) -> None:
    """Unpack a wheel into `tree`, refusing one with a member that would land outside it."""
    with zipfile.ZipFile(archive) as wheel:
        bad = pypi_facts.unsafe_members(wheel.namelist())
        if bad:
            sys.exit(f"refused: members that unpack outside the folder: {bad}")
        wheel.extractall(tree)


def choose(name: str, version: str, release: dict[str, object]) -> dict[str, str]:
    """The wheel to read: one the lock holds when the version is the locked one. Exits when there is none."""
    entry = supply_chain.lock_entries((ROOT / "requirements.lock").read_text()).get(name.lower().replace("_", "-"))
    files = [{"filename": u["filename"], "packagetype": u["packagetype"], "sha256": u["digests"]["sha256"],
              "url": u["url"], "uploaded": u["upload_time_iso_8601"]} for u in release["urls"]]
    wheel = pypi_facts.pick_wheel(files, entry[1] if entry and entry[0] == version else None)
    if wheel is None:
        sys.exit("no wheel to read (or none the lock holds): a package with no wheel is a question for Ghost")
    return wheel


def facts_of(name: str, version: str, release: dict[str, object], wheel: dict[str, str]) -> dict[str, object]:
    """What the registries say about the version: the cooldown, the publisher, the advisories, its requirements."""
    prov = get(f"{PYPI}/integrity/{name}/{version}/{wheel['filename']}/provenance")
    publisher = unreachable("integrity API") if prov is None else pypi_facts.publisher(json.loads(prov) if prov else None)
    return {"package": name, "version": version, "wheel": wheel["filename"], "sha256": wheel["sha256"],
            "uploaded": wheel["uploaded"], "yanked": release["urls"][0].get("yanked", False),
            "cooldown": pypi_facts.cooldown_problem(wheel["uploaded"], datetime.now(UTC)) or "passed",
            "publisher": publisher, "advisories": advisories(name, version, release["vulnerabilities"]),
            "requires_dist": release["info"].get("requires_dist") or []}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: fetch_wheel.py NAME VERSION DEST", file=sys.stderr)
        return 2
    name, version, dest = argv[0], argv[1], Path(argv[2])
    if problem := pypi_facts.dest_problem(dest, ROOT):
        sys.exit(problem)
    page = get(f"{PYPI}/pypi/{name}/{version}/json")
    if not page:
        sys.exit("PyPI's JSON api does not answer for this version: nothing can be reviewed from here")
    release = json.loads(page)
    wheel = choose(name, version, release)
    data = get(wheel["url"])
    if not data or hashlib.sha256(data).hexdigest() != wheel["sha256"]:
        sys.exit("the download is missing or does not match its hash: stop")
    (dest / "wheel").mkdir(parents=True)
    archive = dest / "wheel" / wheel["filename"]
    archive.write_bytes(data)
    unpack(archive, dest / "tree")
    facts = facts_of(name, version, release, wheel)
    (dest / "facts.json").write_text(json.dumps(facts, indent=1) + "\n")
    print(json.dumps(facts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
