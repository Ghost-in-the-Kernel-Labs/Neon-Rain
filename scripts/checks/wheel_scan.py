"""R-038 layer 5: the rule-based scan of what a wheel adds. Fixed rules over text, no judgement. It reads files and
never imports or runs anything from a package; a hit is not proof, it is a hunk the reviewer must explain."""
import os
import re
from collections import Counter
from pathlib import Path
from typing import NamedTuple

Tree = dict[str, bytes]

ELF_MAGIC = bytes((0x7F,)) + b"ELF"
BIG_FILE = 100_000
LONG_LINE = 1000
CODE_SUFFIXES: frozenset[str] = frozenset({".py", ".js", ".mjs", ".cjs"})
DOC_SUFFIXES: frozenset[str] = frozenset({".md", ".rst"})
NATIVE_SUFFIXES: frozenset[str] = frozenset({".so", ".pyd", ".dll", ".dylib", ".exe", ".bin", ".node", ".wasm"})
BUILD_FILES: frozenset[str] = frozenset({"setup.py", "setup.cfg", "pyproject.toml"})
STARTUP_FILES: frozenset[str] = frozenset({"sitecustomize.py", "usercustomize.py"})
CI_PARTS: tuple[str, ...] = (".github/", ".gitlab-ci", ".circleci/", "azure-pipelines")

DIST_DIR = re.compile(r"^(?P<name>[^/-]+)-[^/-]+\.(?P<kind>dist-info|data)(?=/)")
HASHED_CHUNK = re.compile(r"\.(?=[A-Za-z_-]*\d)[A-Za-z0-9_-]{8,16}(?=\.(?:js|mjs|css|map)$)")
OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
RAW_IP = rf"(?<![\d.])(?!127\.|0\.0\.0\.0)(?:{OCTET}\.){{3}}{OCTET}(?![\d.])"
PASTE = (r"webhook\.site|pastebin|paste\.ee|hastebin|ghostbin|ngrok|trycloudflare|serveo|localtunnel|requestbin|"
         r"pipedream|interactsh|burpcollaborator|discord(?:app)?\.com/api/webhooks|transfer\.sh")

# The rules a line can break: (name, pattern). Why each is here: docs/SUPPLY-CHAIN.md, "The scan".
LINE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple((name, re.compile(rx, re.IGNORECASE)) for name, rx in (
    ("token-name", r"NPM_TOKEN|NODE_AUTH_TOKEN|GITHUB_TOKEN|GH_TOKEN|PYPI_TOKEN|TWINE_(?:USERNAME|PASSWORD)|AWS_\w*(?:KEY|SECRET)"
                   r"|AZURE_\w*SECRET|GOOGLE_APPLICATION_CREDENTIALS|ANTHROPIC_API_KEY|OPENAI_API_KEY|\.npmrc|\.pypirc|\.netrc"
                   r"|\.git-credentials|id_rsa|\.aws/credentials|\.ssh/"),
    ("secret-scanner", r"trufflehog|gitleaks|detect-secrets"),
    ("ci-foothold", r"\.github/workflows|actions/checkout|git push"),
    ("self-propagation", r"twine upload|upload\.pypi\.org|pypi\.org/legacy|flit publish|poetry publish|npm publish|npm whoami"),
    ("second-stage", r"\b(?:curl|wget|powershell|Invoke-WebRequest)\b|\b(?:bash|sh) -c\b"),
    ("exfil-host", rf"{PASTE}|{RAW_IP}"),
    ("dynamic-code", r"(?<![\w.])(?:exec|eval|compile)\(|marshal\.loads|__import__\("),
    ("decoding", r"b64decode|b32decode|b85decode|a85decode|decodebytes|codecs\.decode|zlib\.decompress|bytes\.fromhex"
                 r"|unhexlify|a2b_"),
    ("process", r"\bsubprocess\b|os\.(?:system|popen|exec\w+|spawn\w+)\(|pty\.spawn"),
    ("network", r"urllib\.request|urlopen\(|socket\.(?:socket|create_connection)|import (?:requests|httpx|aiohttp|http\.client|"
                r"ftplib|smtplib)|requests\.(?:get|post|put)\("),
    ("env-dump", r"dict\(os\.environ\)|os\.environ\.(?:copy|items|keys|values)\(|\*\*os\.environ|(?:str|repr|dumps|print)\((?:os\.)?environ\b"),
    ("long-encoded", r"[A-Za-z0-9+/]{200,}={0,2}|(?:\\x[0-9a-fA-F]{2}){40,}"),
    ("build-door", r"build-backend|cmdclass\b|setup_requires"),
))


class Finding(NamedTuple):
    """One hit: the rule, the file in the new wheel, the line (0 for a whole file) and what to look at."""
    rule: str
    path: str
    line: int
    excerpt: str


def normalise(path: str) -> str:
    """A path without what changes on every release: click-8.5.0.dist-info/RECORD gives click.dist-info/RECORD."""
    return DIST_DIR.sub(lambda m: f"{m['name']}.{m['kind']}", path)


def unhashed(path: str) -> str:
    """A bundled chunk without its hash: static/main.Cx91aQ0e.js gives static/main.js."""
    return HASHED_CHUNK.sub("", path)


# Decision: R-038
def keyed(tree: Tree) -> Tree:
    """A tree under release-independent names, so a renamed dist-info or chunk pairs with its old self; a name two
    files would share keeps its own (nothing is paired by guessing)."""
    names = {path: unhashed(normalise(path)) for path in tree}
    count = Counter(names.values())
    return {(names[path] if count[names[path]] == 1 else path): data for path, data in tree.items()}


def is_binary(data: bytes) -> bool:
    """Whether a file holds a NUL in its first 8 KB: not text, so no line rule reads it."""
    return b"\0" in data[:8000]


def printable(text: str, width: int = 100) -> str:
    """A line as a finding shows it: trimmed, cut at `width`, unprintable characters as '?'. It is a stranger's text."""
    shown = "".join(c if c.isprintable() else "?" for c in text.strip())
    return shown if len(shown) <= width else shown[:width] + "..."


def added_lines(before: bytes | None, after: bytes) -> list[tuple[int, str]]:
    """The lines of `after` not matched by a line of `before` (as a multiset), with their numbers."""
    seen = Counter(before.decode(errors="replace").splitlines()) if before else Counter()
    found = []
    for number, line in enumerate(after.decode(errors="replace").splitlines(), 1):
        if seen[line] > 0:
            seen[line] -= 1
        else:
            found.append((number, line))
    return found


def native(path: str, data: bytes) -> bool:
    """Whether a file is compiled code: by suffix, or by an ELF or PE header."""
    return Path(path).suffix in NATIVE_SUFFIXES or data[:4] == ELF_MAGIC or data[:2] == b"MZ"


def file_findings(path: str, before: bytes | None, data: bytes) -> list[Finding]:
    """The rules about a file as a whole: its name, its kind, its size, whether it is new or changed."""
    name, new, found = Path(path).name, before is None, []
    if path.endswith(".pth"):
        found.append(Finding("pth-file", path, 0, "a .pth file runs at every interpreter start"))
    if name in STARTUP_FILES:
        found.append(Finding("startup-hook", path, 0, f"{name} runs at every interpreter start"))
    if name in BUILD_FILES:
        found.append(Finding("build-door", path, 0, f"{name} in a wheel"))
    if ".data/scripts/" in path or ".data/data/" in path:
        found.append(Finding("data-install", path, 0, "installs outside the package folder"))
    if any(part in path for part in CI_PARTS):
        found.append(Finding("ci-file", path, 0, "a CI file in package code"))
    if new and len(data) > BIG_FILE:
        found.append(Finding("big-file", path, 0, f"new, {len(data)} bytes"))
    if new and native(path, data):
        found.append(Finding("new-native", path, 0, f"new compiled file, {len(data)} bytes"))
    return found


def line_findings(path: str, lines: list[tuple[int, str]]) -> list[Finding]:
    """The rules about added lines. METADATA is read for its Requires-Dist only (its body is the README); docs for none."""
    found = []
    if path.endswith(".dist-info/METADATA"):
        return [Finding("new-requirement", path, n, printable(s)) for n, s in lines if s.startswith("Requires-Dist:")]
    if path.endswith(".dist-info/entry_points.txt"):
        return [Finding("entry-point", path, n, printable(s)) for n, s in lines if "=" in s]
    if Path(path).suffix in DOC_SUFFIXES:
        return found
    for number, line in lines:
        found += [Finding(rule, path, number, printable(line)) for rule, rx in LINE_RULES if rx.search(line)]
    long = [n for n, line in lines if len(line) > LONG_LINE]
    if long and Path(path).suffix in CODE_SUFFIXES:
        found.append(Finding("long-line", path, long[0], f"{len(long)} lines over {LONG_LINE} characters"))
    return found


# Decision: R-038
def scan(old: Tree, new: Tree) -> list[Finding]:
    """Every finding for what `new` adds or changes against `old` ({} for a new package: all of it is added)."""
    old, new, found = keyed(old), keyed(new), []
    for path in sorted(new):
        before, data = old.get(path), new[path]
        if before == data or path.endswith(".dist-info/RECORD"):
            continue
        found += file_findings(path, before, data)
        if not is_binary(data):
            found += line_findings(path, added_lines(before, data))
    return found


def read_tree(folder: Path) -> Tree:
    """Every file under an unpacked wheel as bytes, by relative path. A symlink is not followed: it reads as its target."""
    tree: Tree = {}
    for here, _dirs, files in os.walk(folder):
        for name in files:
            path = Path(here) / name
            key = path.relative_to(folder).as_posix()
            tree[key] = b"-> " + os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
    return tree


def report(old: Path | None, new: Path) -> tuple[str, int]:
    """The scan of two unpacked wheels as text, and its number of findings; old=None is a new package's whole review."""
    before, after = (read_tree(old) if old else {}), read_tree(new)
    found = scan(before, after)
    names_before, names_after = {normalise(unhashed(p)) for p in before}, {normalise(unhashed(p)) for p in after}
    lines = [f"scan of {new} against {old if old else 'nothing (the whole package)'}",
             f"files: {len(after)} now, {len(names_after - names_before)} added, {len(names_before - names_after)} removed"]
    lines += [f"added: {p}" for p in sorted(names_after - names_before)]
    lines += [f"removed: {p}" for p in sorted(names_before - names_after)]
    lines += [f"FINDING {f.rule} {f.path}:{f.line} {f.excerpt}" for f in found]
    lines.append(f"findings: {len(found)}")
    return "\n".join(lines) + "\n", len(found)
