"""docs/SUPPLY-CHAIN.md's rules a file can show (test/test_supply_chain.py): no workflow, no hook, no worm,
and every outside import under neonrain/ is in requirements.lock or the standard library."""
import hashlib
import json
import os
import re
import sys
from importlib.metadata import packages_distributions
from pathlib import Path

from scripts.checks import imports, modules, tables

WORM_FILES: frozenset[str] = frozenset({"setup_bun.js", "bun_environment.js", "Math_Symbol.js", "gh-token-monitor"})
# R-038 layer 6: the reviewer's file is pinned. Its `tools:` line is its privileges; a change to either needs Ghost, so
# this hash is never updated to make a check pass (docs/rules/dependencies.md).
PINNED_AGENTS: dict[str, str] = {
    ".claude/agents/patch-reviewer.md": "5e7ac68b489bf75ee16e13a5899c451140187e77cc84ccec2b6e5c152a961c81",
}
REVIEWER_TOOLS = "tools: Read, Grep, Glob"
RECORD = "docs/REVIEWED-VERSIONS.md"
SKIPPED_DIRS: frozenset[str] = frozenset({".git", ".venv", "mutants", "__pycache__", ".pytest_cache", ".ruff_cache"})


# Decision: R-024 (c). rglob("*") walked every folder of the venv (tens of thousands of files, 2.3 s) to throw them away
# after; pruning a skipped folder as it is met gives the same files without ever entering it.
def ours(root: Path) -> list[Path]:
    """Every file under root but the ones git, the venv and the tools make, however deep a skipped folder is."""
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(name for name in dirs if name not in SKIPPED_DIRS)
        found += [path for path in (Path(folder) / name for name in sorted(files) if name not in SKIPPED_DIRS) if path.is_file()]
    return found


def worm_problems(root: Path) -> list[str]:
    """The named worm artefacts, anywhere; setup.mjs only inside .claude/ or .vscode/ (rule 7)."""
    found = []
    for path in ours(root):
        where = path.relative_to(root)
        in_editor_dir = where.parts[0] in (".claude", ".vscode")
        if path.name in WORM_FILES or (path.name == "setup.mjs" and in_editor_dir):
            found.append(f"{where} is a known worm artefact: stop, change nothing, report it")
    return found


# Decision: R-003 (no workflow); docs/SUPPLY-CHAIN.md rule 4 (no hooks)
def hook_problems(root: Path) -> list[str]:
    """A workflow, a Claude Code hook, a folder-open task, or a git hook."""
    found = [f"{p.relative_to(root)} is a workflow (R-003)" for p in (root / ".github" / "workflows").rglob("*") if p.is_file()]
    for name in ("settings.json", "settings.local.json"):
        path = root / ".claude" / name
        if path.is_file() and "hooks" in json.loads(path.read_text()):
            found.append(f".claude/{name} has hooks")
    tasks = root / ".vscode" / "tasks.json"
    if tasks.is_file() and "folderOpen" in tasks.read_text():
        found.append(".vscode/tasks.json runs a task on folder open")
    git = root / ".git"
    if git.is_dir():
        found += [f".git/hooks/{p.name} is a git hook" for p in (git / "hooks").glob("*") if not p.name.endswith(".sample")]
        if "hookspath" in (git / "config").read_text().lower():
            found.append(".git/config sets core.hooksPath")
    return found


def locked(lock: str) -> set[str]:
    """The distributions a lock pins, normalised: "Typing_Extensions==4.1 \\" gives {"typing-extensions"}."""
    return {re.sub(r"[-_.]+", "-", m).lower() for m in re.findall(r"^([A-Za-z0-9_.-]+)==", lock, re.MULTILINE)}


def lock_entries(lock: str) -> dict[str, tuple[str, set[str]]]:
    """Each distribution a lock pins, normalised, with its version and the hashes it allows."""
    found = {}
    for m in re.finditer(r"^([A-Za-z0-9_.-]+)==(\S+)((?: \\\n\s+(?:--hash=sha256:[0-9a-f]+|# via.*))*)", lock, re.MULTILINE):
        found[re.sub(r"[-_.]+", "-", m[1]).lower()] = (m[2], set(re.findall(r"sha256:([0-9a-f]{64})", m[3])))
    return found


def unlocked(name: str, pinned: set[str], providers: dict[str, list[str]]) -> bool:
    """Whether an imported top-level name is neither standard library nor provided by a pinned distribution."""
    if name in sys.stdlib_module_names:
        return False
    return not {re.sub(r"[-_.]+", "-", d).lower() for d in providers.get(name, [])} & pinned


def import_problems(root: Path) -> list[str]:
    """Outside imports under neonrain/ the lock does not pin, and brokers anywhere in our code (MOD-03)."""
    pinned = locked((root / "requirements.lock").read_text())
    providers = packages_distributions()
    found = []
    for path in sorted(root.glob("neonrain/**/*.py")):
        for node in imports.statements(path.read_text()):
            names = [n for n in imports.external(node) if unlocked(n, pinned, providers)]
            found += [f"{path.relative_to(root)} imports {n}, which requirements.lock does not pin" for n in names]
    for path in sorted(root.glob("scripts/**/*.py")) + sorted(root.glob("test/**/*.py")):
        for node in imports.statements(path.read_text()):
            found += modules.external_problems(str(path.relative_to(root)), False, imports.external(node))
    return found


# Decision: R-038
def agent_problems(root: Path) -> list[str]:
    """R-038 layer 6: every agent file under .claude/agents is pinned by hash and has exactly the read-only tool line."""
    found = []
    for path in sorted((root / ".claude" / "agents").glob("*")):
        name = path.relative_to(root).as_posix()
        data = path.read_bytes()
        if name not in PINNED_AGENTS:
            found.append(f"{name} is an agent file nobody pinned: stop and ask Ghost")
        elif hashlib.sha256(data).hexdigest() != PINNED_AGENTS[name]:
            found.append(f"{name} differs from its pinned hash: a change to a pinned file needs Ghost")
        if REVIEWER_TOOLS not in data.decode(errors="replace").splitlines():
            found.append(f"{name} lacks the line '{REVIEWER_TOOLS}'")
    return found


def record_rows(text: str) -> list[list[str]]:
    """The rows of the reviewed-versions table, each as its cells: [package, version, how, date, decision, publisher]."""
    rows = [tables.cells(line) for block in tables.TABLE.findall(text) for line in block.splitlines()]
    return [row for row in rows[2:] if len(row) > 1]


# Decision: R-038
def record_problems(root: Path) -> list[str]:
    """R-038's record: every locked package has a row, and its last row is the locked version."""
    rows = record_rows((root / RECORD).read_text())
    last = {re.sub(r"[-_.]+", "-", row[0]).lower(): row for row in rows}
    found = [f"{RECORD}: the row {row[0]} {row[1]} has {len(row)} cells, not 6" for row in rows if len(row) != 6]
    for name, (version, _hashes) in sorted(lock_entries((root / "requirements.lock").read_text()).items()):
        if name not in last:
            found.append(f"{RECORD} has no row for {name}, which requirements.lock pins")
        elif last[name][1] != version:
            found.append(f"{RECORD}: the last row of {name} is {last[name][1]}, the lock pins {version}")
    return found


def problems(root: Path) -> list[str]:
    """Everything docs/SUPPLY-CHAIN.md forbids that a file under root shows."""
    return worm_problems(root) + hook_problems(root) + import_problems(root) + agent_problems(root) + record_problems(root)
