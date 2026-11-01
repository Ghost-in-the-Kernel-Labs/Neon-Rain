"""R-038's registry layers as pure functions over what PyPI and OSV answer: the cooldown, the publisher, the advisory
ids, the wheel to read, the folder to unpack into. The network lives in scripts/fetch_wheel.py, which calls these."""
import re
from datetime import datetime
from pathlib import Path, PurePosixPath

COOLDOWN_DAYS = 7
PORTABLE_WHEEL = re.compile(r"-(?:cp312-cp312|cp3\d+-abi3)-manylinux[^-]*x86_64[^-]*\.whl$")


# Decision: R-038
def cooldown_problem(uploaded: str, now: datetime, days: int = COOLDOWN_DAYS) -> str | None:
    """Why a file uploaded at an ISO 8601 time (PyPI's upload_time_iso_8601) is too young, or None (R-018, R-038 layer 1)."""
    age = now - datetime.fromisoformat(uploaded)
    if age.days < days:
        return f"uploaded {uploaded}, {age.days} days before now: the cooldown is {days} days"
    return None


def publisher(provenance: dict[str, object] | None) -> str:
    """Who PyPI's attestations say published a file: "GitHub:pallets/click:publish.yaml", or "none" without any."""
    bundles = (provenance or {}).get("attestation_bundles")
    found = set()
    for bundle in bundles if isinstance(bundles, list) else []:
        data = bundle.get("publisher") or {}
        rest = [str(v) for k, v in sorted(data.items()) if k not in ("kind", "environment")]
        found.add(":".join([str(data.get("kind", "?"))] + rest))
    return "+".join(sorted(found)) or "none"


# Decision: R-038
def publisher_change(before: str, after: str) -> str | None:
    """A question for Ghost when the publisher differs from the last reviewed version's (losing provenance most of all)."""
    if before == after:
        return None
    return f"publisher changed from {before} to {after}"


def advisory_ids(osv: dict[str, object]) -> list[str]:
    """The ids in an OSV /v1/query answer, sorted: [] is no advisory. An id starting MAL- names malware."""
    vulns = osv.get("vulns")
    return sorted(str(v["id"]) for v in vulns) if isinstance(vulns, list) else []


# Decision: R-038
def pick_wheel(files: list[dict[str, str]], locked: set[str] | None = None) -> dict[str, str] | None:
    """The wheel to read among a release's files (each with filename, packagetype, sha256): the pure-Python one, else the
    CPython 3.12 manylinux x86_64 one this project installs on. With `locked`, only a file whose hash the lock holds."""
    wheels = sorted((f for f in files if f["packagetype"] == "bdist_wheel" and (locked is None or f["sha256"] in locked)),
                    key=lambda f: f["filename"])
    for wanted in (lambda n: n.endswith("-none-any.whl"), lambda n: bool(PORTABLE_WHEEL.search(n))):
        for wheel in wheels:
            if wanted(wheel["filename"]):
                return wheel
    return None


# Decision: R-038
def unsafe_members(names: list[str]) -> list[str]:
    """The names in an archive that would unpack outside the folder: absolute, a backslash, or a '..' component."""
    return [n for n in names if n.startswith("/") or "\\" in n or ".." in PurePosixPath(n).parts]


def dest_problem(dest: Path, repo: Path) -> str | None:
    """Why a folder may not take an unpacked wheel: inside the repository, or not new and empty."""
    resolved = dest.resolve()
    if resolved == repo.resolve() or repo.resolve() in resolved.parents:
        return f"{dest} is inside the repository: unpack outside it"
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        return f"{dest} is not empty: use a new empty folder"
    return None
