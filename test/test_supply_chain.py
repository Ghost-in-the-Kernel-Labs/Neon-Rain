"""No workflow, hook or worm artefact, and no import the lock lacks; each, planted, is caught (TODO 0.5)."""
import hashlib
import shutil
from pathlib import Path

import pytest

from scripts.checks import supply_chain


def plant(tmp_path: Path, root: Path, files: dict[str, str]) -> Path:
    """A root with the real requirements.lock and the given files, e.g. {".github/workflows/ci.yml": ""}."""
    shutil.copy(root / "requirements.lock", tmp_path / "requirements.lock")
    (tmp_path / "docs").mkdir(exist_ok=True)
    shutil.copy(root / "docs" / "REVIEWED-VERSIONS.md", tmp_path / "docs" / "REVIEWED-VERSIONS.md")
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tmp_path


def test_the_real_repository_holds(root: Path) -> None:
    assert supply_chain.problems(root) == []


def test_a_clean_plant_holds(tmp_path: Path, root: Path) -> None:
    files = {"neonrain/harness/m.py": "import json\nimport numpy\nimport scipy.stats\nfrom polars import col\n"}
    assert supply_chain.problems(plant(tmp_path, root, files)) == []


def test_an_empty_workflow_is_caught(tmp_path: Path, root: Path) -> None:
    found = supply_chain.problems(plant(tmp_path, root, {".github/workflows/ci.yml": ""}))
    assert found == [".github/workflows/ci.yml is a workflow (R-003)"]


def test_a_claude_hook_is_caught(tmp_path: Path, root: Path) -> None:
    found = supply_chain.problems(plant(tmp_path, root, {".claude/settings.json": '{"hooks": {}}'}))
    assert found == [".claude/settings.json has hooks"]


def test_claude_settings_without_hooks_hold(tmp_path: Path, root: Path) -> None:
    assert supply_chain.problems(plant(tmp_path, root, {".claude/settings.json": '{"model": "x"}'})) == []


def test_a_folder_open_task_is_caught(tmp_path: Path, root: Path) -> None:
    tasks = '{"tasks": [{"runOptions": {"runOn": "folderOpen"}}]}'
    found = supply_chain.problems(plant(tmp_path, root, {".vscode/tasks.json": tasks}))
    assert found == [".vscode/tasks.json runs a task on folder open"]


def test_a_git_hook_is_caught(tmp_path: Path, root: Path) -> None:
    files = {".git/hooks/pre-commit": "#!/bin/sh\n", ".git/hooks/pre-push.sample": "", ".git/config": "[core]\n"}
    assert supply_chain.problems(plant(tmp_path, root, files)) == [".git/hooks/pre-commit is a git hook"]


def test_a_hooks_path_is_caught(tmp_path: Path, root: Path) -> None:
    found = supply_chain.problems(plant(tmp_path, root, {".git/config": "[core]\n\thooksPath = x\n"}))
    assert found == [".git/config sets core.hooksPath"]


def test_worm_artefacts_are_caught(tmp_path: Path, root: Path) -> None:
    files = {"a/setup_bun.js": "", ".vscode/setup.mjs": "", "tools/setup.mjs": ""}
    found = supply_chain.problems(plant(tmp_path, root, files))
    assert sorted(found) == [
        ".vscode/setup.mjs is a known worm artefact: stop, change nothing, report it",
        "a/setup_bun.js is a known worm artefact: stop, change nothing, report it",
    ]


def test_an_import_the_lock_lacks_is_caught(tmp_path: Path, root: Path) -> None:
    found = supply_chain.problems(plant(tmp_path, root, {"neonrain/models/net.py": "import torch\n"}))
    assert found == ["neonrain/models/net.py imports torch, which requirements.lock does not pin"]


def test_a_broker_in_a_script_is_caught(tmp_path: Path, root: Path) -> None:
    found = supply_chain.problems(plant(tmp_path, root, {"scripts/trade.py": "import ccxt\n"}))
    assert found == ["scripts/trade.py imports ccxt: no broker or order client, ever (MOD-03)"]


def test_lock_names_are_normalised() -> None:
    assert supply_chain.locked("Typing_Extensions==4.1 \\\nnumpy==2.0\n    # via x\n") == {"typing-extensions", "numpy"}


def test_worm_artefacts_inside_the_tools_folders_are_not_ours(tmp_path: Path, root: Path) -> None:
    files = {".venv/lib/setup_bun.js": "", "mutants/Math_Symbol.js": "", ".claude/setup.mjs": ""}
    found = supply_chain.problems(plant(tmp_path, root, files))
    assert found == [".claude/setup.mjs is a known worm artefact: stop, change nothing, report it"]


def test_a_skipped_folder_is_skipped_at_any_depth_and_a_folder_beside_it_is_not(tmp_path: Path, root: Path) -> None:
    files = {"a/b/__pycache__/setup_bun.js": "", "a/.venv/Math_Symbol.js": "", "a/b/bun_environment.js": "",
             "pycache/gh-token-monitor": ""}
    found = supply_chain.problems(plant(tmp_path, root, files))
    assert sorted(found) == [
        "a/b/bun_environment.js is a known worm artefact: stop, change nothing, report it",
        "pycache/gh-token-monitor is a known worm artefact: stop, change nothing, report it",
    ]


def test_ours_lists_every_file_but_a_directory_or_a_dangling_link(tmp_path: Path) -> None:
    (tmp_path / "d" / "e").mkdir(parents=True)
    (tmp_path / "d" / "e" / "f.txt").write_text("x")
    (tmp_path / "g.txt").write_text("x")
    (tmp_path / "dangling").symlink_to(tmp_path / "nowhere")
    (tmp_path / "via").symlink_to(tmp_path / "g.txt")
    (tmp_path / ".git").write_text("gitdir: elsewhere")  # a worktree's .git is a file; it is git's, so skipped like the folder
    assert sorted(p.relative_to(tmp_path).as_posix() for p in supply_chain.ours(tmp_path)) == [
        "d/e/f.txt", "g.txt", "via"]


def test_hooks_in_local_settings_are_caught(tmp_path: Path, root: Path) -> None:
    found = supply_chain.problems(plant(tmp_path, root, {".claude/settings.local.json": '{"hooks": {}}'}))
    assert found == [".claude/settings.local.json has hooks"]


def test_every_hook_and_every_unpinned_import_is_reported(tmp_path: Path, root: Path) -> None:
    files = {
        ".github/workflows/a.yml": "", ".git/hooks/pre-push": "", ".git/config": "[core]\n\thooksPath = x\n",
        "neonrain/models/a.py": "import torch\n", "neonrain/scorer/b.py": "import anthropic\n",
        "test/t.py": "import ccxt\n", "scripts/s.py": "import anthropic\n",
    }
    assert supply_chain.problems(plant(tmp_path, root, files)) == [
        ".github/workflows/a.yml is a workflow (R-003)",
        ".git/hooks/pre-push is a git hook",
        ".git/config sets core.hooksPath",
        "neonrain/models/a.py imports torch, which requirements.lock does not pin",
        "neonrain/scorer/b.py imports anthropic, which requirements.lock does not pin",
        "scripts/s.py imports anthropic: only scorer imports a model client (MOD-01)",
        "test/t.py imports ccxt: no broker or order client, ever (MOD-03)",
    ]


def test_distribution_names_are_normalised_before_matching() -> None:
    assert not supply_chain.unlocked("yaml", {"pyyaml"}, {"yaml": ["PyYAML"]})
    assert not supply_chain.unlocked("typing_extensions", {"typing-extensions"}, {"typing_extensions": ["typing_extensions"]})
    assert not supply_chain.unlocked("zope", {"zope-interface"}, {"zope": ["zope.interface"]})
    assert supply_chain.unlocked("yaml", {"numpy"}, {"yaml": ["PyYAML"]})
    assert not supply_chain.unlocked("json", set(), {})


READ_ONLY = "---\nname: x\ntools: Read, Grep, Glob\n---\nbody\n"


def pin(monkeypatch: pytest.MonkeyPatch, name: str, text: str) -> None:
    monkeypatch.setitem(supply_chain.PINNED_AGENTS, name, hashlib.sha256(text.encode()).hexdigest())


def test_the_reviewer_is_there_pinned_and_read_only(root: Path) -> None:
    path = root / ".claude" / "agents" / "patch-reviewer.md"
    assert list(supply_chain.PINNED_AGENTS) == [".claude/agents/patch-reviewer.md"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == supply_chain.PINNED_AGENTS[".claude/agents/patch-reviewer.md"]
    lines = path.read_text().splitlines()
    assert [line for line in lines if line.startswith("tools:")] == ["tools: Read, Grep, Glob"]
    assert supply_chain.REVIEWER_TOOLS == "tools: Read, Grep, Glob"
    assert lines[:2] == ["---", "name: patch-reviewer"]


def test_a_pinned_read_only_agent_holds(tmp_path: Path, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pin(monkeypatch, ".claude/agents/x.md", READ_ONLY)
    assert supply_chain.problems(plant(tmp_path, root, {".claude/agents/x.md": READ_ONLY})) == []


def test_an_unpinned_agent_is_caught(tmp_path: Path, root: Path) -> None:
    found = supply_chain.problems(plant(tmp_path, root, {".claude/agents/y.md": READ_ONLY}))
    assert found == [".claude/agents/y.md is an agent file nobody pinned: stop and ask Ghost"]


def test_a_changed_pinned_agent_is_caught(tmp_path: Path, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pin(monkeypatch, ".claude/agents/x.md", READ_ONLY)
    found = supply_chain.problems(plant(tmp_path, root, {".claude/agents/x.md": READ_ONLY + "more\n"}))
    assert found == [".claude/agents/x.md differs from its pinned hash: a change to a pinned file needs Ghost"]


def test_an_agent_with_a_shell_is_caught_even_when_its_hash_was_updated(tmp_path: Path, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text = READ_ONLY.replace("Glob", "Glob, Bash")
    pin(monkeypatch, ".claude/agents/x.md", text)
    found = supply_chain.problems(plant(tmp_path, root, {".claude/agents/x.md": text}))
    assert found == [".claude/agents/x.md lacks the line 'tools: Read, Grep, Glob'"]


def test_the_lock_is_read_as_versions_and_hashes() -> None:
    lock = "# c\nTyping_Extensions==4.1 \\\n    --hash=sha256:" + "a" * 64 + " \\\n    --hash=sha256:" + "b" * 64 + "\n    # via x\nnumpy==2.0 \\\n    --hash=sha256:" + "c" * 64 + "\n"
    assert supply_chain.lock_entries(lock) == {"typing-extensions": ("4.1", {"a" * 64, "b" * 64}), "numpy": ("2.0", {"c" * 64})}


def test_the_real_lock_is_read_whole(root: Path) -> None:
    entries = supply_chain.lock_entries((root / "requirements.lock").read_text())
    assert entries["coverage"][0] == "7.16.2" and len(entries["coverage"][1]) == 121
    assert set(entries) == supply_chain.locked((root / "requirements.lock").read_text())


def record(tmp_path: Path, root: Path, rows: str) -> Path:
    head = "# r\n\n| package | version | how reviewed | date | decision | publisher |\n| --- | --- | --- | --- | --- | --- |\n"
    plant(tmp_path, root, {})
    (tmp_path / "docs" / "REVIEWED-VERSIONS.md").write_text(head + rows)
    return tmp_path


def seed_rows(root: Path, skip: str = "") -> str:
    versions = supply_chain.lock_entries((root / "requirements.lock").read_text())
    return "".join(f"| {n} | {v} | seed | 2026-11-01 | grandfathered | none |\n" for n, (v, _) in versions.items() if n != skip)


def test_every_locked_package_has_a_row_at_its_locked_version(root: Path) -> None:
    assert supply_chain.record_problems(root) == []
    rows = supply_chain.record_rows((root / "docs" / "REVIEWED-VERSIONS.md").read_text())
    assert len(rows) == len(supply_chain.lock_entries((root / "requirements.lock").read_text()))
    assert {row[2] for row in rows} == {"locked before R-038; not diff-reviewed"}


def test_a_locked_package_without_a_row_is_caught(tmp_path: Path, root: Path) -> None:
    found = supply_chain.record_problems(record(tmp_path, root, seed_rows(root, skip="numpy")))
    assert found == ["docs/REVIEWED-VERSIONS.md has no row for numpy, which requirements.lock pins"]


def test_a_row_at_another_version_is_caught_and_a_later_row_mends_it(tmp_path: Path, root: Path) -> None:
    rows = seed_rows(root).replace("| click | 8.5.0 |", "| click | 8.4.2 |")
    found = supply_chain.record_problems(record(tmp_path, root, rows))
    assert found == ["docs/REVIEWED-VERSIONS.md: the last row of click is 8.4.2, the lock pins 8.5.0"]
    later = rows + "| Click | 8.5.0 | scanned, SAFE | 2026-11-09 | automatic | none |\n"
    assert supply_chain.record_problems(record(tmp_path, root, later)) == []


def test_a_row_with_the_wrong_number_of_cells_is_caught(tmp_path: Path, root: Path) -> None:
    found = supply_chain.record_problems(record(tmp_path, root, seed_rows(root) + "| click | 8.5.0 | x |\n"))
    assert "docs/REVIEWED-VERSIONS.md: the row click 8.5.0 has 3 cells, not 6" in found


def test_a_row_names_a_package_as_the_lock_does_and_a_short_row_is_not_a_row(tmp_path: Path, root: Path) -> None:
    rows = seed_rows(root).replace("| typing-extensions |", "| Typing_Extensions |") + "| x |\n"
    assert supply_chain.record_problems(record(tmp_path, root, rows)) == []
    found = supply_chain.record_problems(record(tmp_path, root, seed_rows(root) + "| click | 8.5.0 |\n"))
    assert found == ["docs/REVIEWED-VERSIONS.md: the row click 8.5.0 has 2 cells, not 6"]


def test_an_agent_file_is_read_whatever_bytes_it_holds(tmp_path: Path, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = b"---\ntools: Read, Grep, Glob\n---\n\xff\xfe\n"
    plant(tmp_path, root, {})
    (tmp_path / ".claude" / "agents").mkdir(parents=True)
    (tmp_path / ".claude" / "agents" / "z.md").write_bytes(data)
    monkeypatch.setitem(supply_chain.PINNED_AGENTS, ".claude/agents/z.md", hashlib.sha256(data).hexdigest())
    assert supply_chain.problems(tmp_path) == []


def test_a_package_no_longer_locked_may_keep_its_rows(tmp_path: Path, root: Path) -> None:
    extra = seed_rows(root) + "| gone | 1.0 | seed | 2026-11-01 | removed | none |\n"
    assert supply_chain.record_problems(record(tmp_path, root, extra)) == []
