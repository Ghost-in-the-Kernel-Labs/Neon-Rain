"""The viewer runs on Windows (Ghost's order 2026-11-18; `docs/LOCAL.md`): what `scripts/frontend.py` imports, followed
through every module of ours it reaches, holds nothing Windows lacks, and needs nothing `requirements-viewer.lock`
does not pin (test/test_portable.py).

Read from the syntax, as `imports.py` reads it. Caught: an import of a POSIX-only module (`POSIX_ONLY`) outside a
`try` whose handler takes ImportError (`filelock.py`'s fallback to msvcrt is such a try); a POSIX-only function of
`os` or `signal` (`POSIX_OS`, `POSIX_SIGNAL`); an outside import that is neither the standard library nor provided by a
package the viewer's lock pins. The viewer's lock is a part of `requirements.lock`: each of its packages at the main
lock's version, with hashes the main lock holds (`lock_problems`), so it brings in no file the main lock does not."""
import ast
from importlib.metadata import packages_distributions
from pathlib import Path

from scripts.checks import imports, supply_chain

ENTRY = "scripts/frontend.py"
PULL = "scripts/pull_data.py"  # the data pull Ghost runs before the viewer (R-062 (6)): held to the same rules
VIEWER_LOCK = "requirements-viewer.lock"
OURS: frozenset[str] = frozenset({"scripts", "neonrain"})
POSIX_ONLY: frozenset[str] = frozenset({
    "fcntl", "termios", "tty", "pty", "pwd", "grp", "resource", "posix", "syslog", "crypt", "spwd", "nis", "readline",
    "curses", "_curses", "_posixsubprocess", "_posixshmem",
})
POSIX_OS: frozenset[str] = frozenset({
    "fork", "forkpty", "setsid", "getuid", "geteuid", "getgid", "getegid", "setuid", "setgid", "getpgid", "setpgid",
    "killpg", "wait3", "wait4", "getloadavg", "chown", "lchown", "fchown", "mkfifo", "mknod", "nice", "sync",
    "statvfs", "fstatvfs", "pathconf", "fpathconf",
})
POSIX_SIGNAL: frozenset[str] = frozenset({
    "SIGKILL", "SIGALRM", "SIGHUP", "SIGUSR1", "SIGUSR2", "SIGCHLD", "SIGPIPE", "SIGQUIT", "SIGSTOP", "SIGCONT",
    "alarm", "setitimer", "getitimer", "pause", "pthread_kill", "pthread_sigmask", "siginterrupt", "sigwait",
})
FALLBACK_ERRORS: frozenset[str] = frozenset({"ImportError", "ModuleNotFoundError"})


def module_files(root: Path, dotted: str) -> list[Path]:
    """The files of ours importing `dotted` runs: each package's __init__.py on the way, and the module's own file."""
    parts = dotted.split(".")
    if parts[0] not in OURS:
        return []
    found = [root.joinpath(*parts[:n], "__init__.py") for n in range(1, len(parts) + 1)]
    found.append(root.joinpath(*parts[:-1], parts[-1] + ".py"))
    return [path for path in found if path.is_file()]


def targets(node: ast.Import | ast.ImportFrom, where: Path) -> list[str]:
    """The dotted modules one import statement may name: `from a.b import c` gives a.b and a.b.c (c may be a module)."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    base = node.module.split(".") if node.module else []
    if node.level:
        package = list(where.parent.parts)
        base = package[:len(package) - node.level + 1] + base
    dotted = ".".join(base)
    return [dotted] + [f"{dotted}.{alias.name}" for alias in node.names]


def closure(root: Path, entry: str = ENTRY) -> list[Path]:
    """Every file of ours the entry imports, at any depth, the entry first (paths relative to root)."""
    seen, queue = [Path(entry)], [Path(entry)]
    while queue:
        where = queue.pop(0)
        for node in imports.statements((root / where).read_text()):
            for dotted in targets(node, where):
                for path in module_files(root, dotted):
                    relative = path.relative_to(root)
                    if relative not in seen:
                        seen.append(relative)
                        queue.append(relative)
    return seen


def fallback(handler: ast.ExceptHandler) -> bool:
    """Whether an except clause takes ImportError (alone or in a tuple)."""
    kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(isinstance(kind, ast.Name) and kind.id in FALLBACK_ERRORS for kind in kinds)


def guarded(tree: ast.AST) -> set[int]:
    """The ids of import statements inside a try whose handler takes ImportError: a fallback, not a requirement."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and any(fallback(h) for h in node.handlers):
            found |= {id(inner) for stmt in node.body for inner in ast.walk(stmt)}
    return found


def posix_calls(tree: ast.AST) -> list[str]:
    """`os.fork`, `signal.SIGALRM` and the like: a POSIX-only attribute of os or signal."""
    only = {"os": POSIX_OS, "signal": POSIX_SIGNAL}
    return [f"{node.value.id}.{node.attr}" for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
            and node.attr in only.get(node.value.id, frozenset())]


def file_problems(where: Path, source: str, pinned: set[str], providers: dict[str, list[str]]) -> list[str]:
    """What one file of the viewer's path does that Windows, or the viewer's lock, cannot hold."""
    tree = ast.parse(source)
    skip = guarded(tree)
    found = []
    for node in [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]:
        if id(node) in skip:
            continue
        for name in [n for n in imports.external(node) if n not in OURS]:
            if name in POSIX_ONLY:
                found.append(f"{where.as_posix()} imports {name}, which Windows lacks")
            elif supply_chain.unlocked(name, pinned, providers):
                found.append(f"{where.as_posix()} imports {name}, which {VIEWER_LOCK} does not pin")
    found += [f"{where.as_posix()} uses {call}, which Windows lacks" for call in posix_calls(tree)]
    return found


def problems(root: Path, entry: str = ENTRY) -> list[str]:
    """Everything on the entry's import path (the viewer's by default) that would keep it from starting on Windows
    from the viewer's lock."""
    pinned = supply_chain.locked((root / VIEWER_LOCK).read_text())
    providers = packages_distributions()
    found = []
    for where in closure(root, entry):
        found += file_problems(where, (root / where).read_text(), pinned, providers)
    return found


def lock_problems(root: Path) -> list[str]:
    """The viewer's lock against the main one: each package there, at its version, with only hashes it holds."""
    main = supply_chain.lock_entries((root / "requirements.lock").read_text())
    viewer = supply_chain.lock_entries((root / VIEWER_LOCK).read_text())
    found = [] if viewer else [f"{VIEWER_LOCK} pins nothing"]
    for name, (version, hashes) in sorted(viewer.items()):
        if name not in main:
            found.append(f"{VIEWER_LOCK} pins {name}, which requirements.lock does not")
        elif version != main[name][0]:
            found.append(f"{VIEWER_LOCK} pins {name} {version}, requirements.lock {main[name][0]}")
        elif not hashes:
            found.append(f"{VIEWER_LOCK}: {name} has no hash")
        elif not hashes <= main[name][1]:
            found.append(f"{VIEWER_LOCK}: {name} has {len(hashes - main[name][1])} hashes requirements.lock does not")
    return found

