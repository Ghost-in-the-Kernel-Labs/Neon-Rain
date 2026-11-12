"""R-039's scoring: each open TODO item scored from facts, with no model, and placed in a tier (scripts/token_score.py
prints it; test/test_token_score.py). The facts come from the item's own text and CLAUDE.md's routing rows: the files it
names, the rows those files fall under (their working set in tokens), the code layers it names, a contract id or a
pinned file, a `Check:` line a machine can run, and whether it waits on Ghost. The points are Suite Builder's (its
docs/TOKEN-POSTURE.md section 1); the tiers, their edges, tool-call limits and models are docs/rules/tiers.md's table.
"""
import re
from dataclasses import dataclass
from pathlib import Path

from scripts.checks import tables, todo

# Decision: R-039 (1): one point per 10k tokens, 2 per layer beyond the first, 3 for a contract, -2 for a mechanical pass
TOKENS_PER_POINT = 10_000
EXTRA_LAYER = 2
CONTRACT = 3
MECHANICAL = -2
CHARS_PER_TOKEN = 4
TIER_HEADER = ["Tier", "Model", "Most points", "Tool calls"]
ROUTING_HEADER = ["Task", "Start here"]
NAME = re.compile(r"`([^`]+)`")
PATH = re.compile(r"^[\w.-]+(?:/[\w.-]*)*$")
EXTENSION = re.compile(r"\.(?:py|md|json|tsv|toml|lock|sh)$")
CONTRACT_ID = re.compile(r"\b(?:R|HAR|MOD|AGT|NL|P|D)-\d+\b")
WAITS = re.compile(r"\b(?:waits? on|asks?|goes to) Ghost\b|\bGhost(?:'s)? (?:call|decides|word|answer|approval|approves|choice)\b")
RUNNABLE = re.compile(r"^(?:test|scripts/|\.venv/)")
# Decision: R-002, R-036, R-038 (frozen or hash-held: a change to one is a contract change)
PINNED: tuple[str, ...] = ("theGhost.md", "docs/HARNESS.md", "docs/ROADMAP.md", "neonrain/harness/", "harness/goldens/",
                           "harness/token_goldens/",
                           "test/mirror_har07.py", "test/test_harness_adversarial.py", "requirements.lock", ".claude/")


@dataclass(frozen=True)
class Tier:
    """One row of docs/rules/tiers.md's table; the last tier has no edge (None) and takes everything above."""

    name: str
    model: str
    most_points: int | None
    tool_calls: int | None


@dataclass(frozen=True)
class Facts:
    """What the script reads of one item: rows pairs a routing row's task with its working set in tokens; tokens is 0
    when the item names no file that exists."""

    files: tuple[str, ...]
    rows: tuple[tuple[str, int], ...]
    tokens: int
    layers: tuple[str, ...]
    contracts: tuple[str, ...]
    pinned: tuple[str, ...]
    mechanical: bool
    waits: bool


def number(cell: str) -> int | None:
    """A table cell's whole number ("1,200" gives 1200); None for an empty cell or a dash."""
    digits = cell.replace(",", "")
    return int(digits) if digits.isdigit() else None


def tiers(text: str) -> list[Tier]:
    """The tiers of docs/rules/tiers.md, cheapest first, from the table whose header starts Tier, Model, Most points."""
    for table in tables.TABLE.findall(text):
        lines = table.splitlines()
        if tables.cells(lines[0])[:4] == TIER_HEADER:
            rows = [tables.cells(line) for line in lines[2:]]
            return [Tier(row[0].lower(), row[1], number(row[2]), number(row[3])) for row in rows]
    return []


def tier_of(points: int, waits: bool, ladder: list[Tier]) -> Tier:
    """The cheapest tier whose edge holds the points; a wait on Ghost is the last tier whatever the points."""
    if not waits:
        for tier in ladder:
            if tier.most_points is not None and points <= tier.most_points:
                return tier
    return ladder[-1]


def paths(text: str) -> list[str]:
    """The backticked names in text that are paths ("scripts/fetch/", "TODO.md"), in order, each once."""
    named = [name for name in NAME.findall(text) if PATH.match(name) and ("/" in name or EXTENSION.search(name))]
    return list(dict.fromkeys(named))


def covers(row_name: str, path: str) -> bool:
    """A routing row's name covers a path: the same, one inside the other's folder, or the same file name."""
    if row_name == path or path.endswith(f"/{row_name}"):
        return True
    return (row_name.endswith("/") and path.startswith(row_name)) or (path.endswith("/") and row_name.startswith(path))


def routing_rows(claude: str) -> list[tuple[str, list[str], list[str]]]:
    """CLAUDE.md's routing rows: (task, the Start-here paths, the Start-here and Tests paths together)."""
    for table in tables.TABLE.findall(claude):
        lines = table.splitlines()
        if tables.cells(lines[0])[:2] == ROUTING_HEADER:
            rows = [tables.cells(line) for line in lines[2:]]
            return [(row[0], paths(row[1]), paths(row[1]) + paths(row[3])) for row in rows]
    return []


def files_of(name: str, root: Path) -> list[Path]:
    """The files a name opens: a folder its .py files, a file itself, a name not yet built nothing."""
    target = root / name
    if target.is_dir():
        return sorted(target.glob("*.py"))
    return [target] if target.is_file() else []


def tokens(files: list[Path]) -> int:
    """The files' size in tokens, at four characters a token, each file counted once."""
    return sum(len(path.read_text()) for path in dict.fromkeys(files)) // CHARS_PER_TOKEN


def layer(path: str) -> str | None:
    """The code layer a path is in: a module of neonrain, scripts, or the harness's files; tests and documents none."""
    parts = path.split("/")
    if parts[0] == "neonrain" and len(parts) > 2:
        return f"neonrain/{parts[1]}"
    return parts[0] if parts[0] in ("scripts", "harness") and len(parts) > 1 else None


def check_names(body: str) -> list[str]:
    """The backticked names in the item's line beginning `Check:` and the lines that continue it; none without one."""
    found = re.search(r"^Check:.*?(?=^\S+:|\Z)", body, flags=re.MULTILINE | re.DOTALL)
    return NAME.findall(found.group(0)) if found else []


def facts(body: str, claude: str, root: Path) -> Facts:
    """The facts of one item, from its body (heading to the next heading), CLAUDE.md and the files under root."""
    named = paths(body)
    matched = [(task, start) for task, start, every in routing_rows(claude) if any(covers(n, p) for n in every for p in named)]
    row_files = [[f for name in start for f in files_of(name, root)] for _, start in matched]
    every_file = [f for group in row_files for f in group] + [f for name in named for f in files_of(name, root)]
    layers = tuple(dict.fromkeys(found for found in map(layer, named) if found))
    pinned = tuple(p for p in named if any(covers(pin, p) for pin in PINNED))
    runnable = any(RUNNABLE.match(name) for name in check_names(body))
    return Facts(tuple(named), tuple((task, tokens(group)) for (task, _), group in zip(matched, row_files)),
                 tokens(every_file), layers,
                 tuple(dict.fromkeys(CONTRACT_ID.findall(body))), pinned, runnable, bool(WAITS.search(body)))


def score(found: Facts) -> tuple[int | None, list[str]]:
    """The points and the parts that made them; None for an item that names no file and waits on no one (unplaced)."""
    if found.tokens == 0 and not found.waits:
        return None, []
    parts = [(f"working set {found.tokens:,} tokens", found.tokens // TOKENS_PER_POINT),
             (f"layers {', '.join(found.layers)}", max(0, len(found.layers) - 1) * EXTRA_LAYER),
             ("a contract or a pinned file", CONTRACT if found.contracts or found.pinned else 0),
             ("a mechanical pass line", MECHANICAL if found.mechanical else 0)]
    kept = [(why, points) for why, points in parts if points]
    return max(0, sum(points for _, points in kept)), [f"{why} ({points:+d})" for why, points in kept]


def items(todo_text: str) -> list[tuple[str, str]]:
    """Each open item's number and body (its heading to the next heading of level two or three)."""
    found = []
    for match in todo.ITEM.finditer(todo_text):
        rest = todo_text[match.end():]
        following = re.search(r"^#{2,3} ", rest, flags=re.MULTILINE)
        found.append((f"{match.group(1)}.{match.group(2)}", todo_text[match.start(): match.end() + (following.start() if following else len(rest))]))
    return found


def report(root: Path) -> list[str]:
    """One line per open item of root's TODO.md, with its tier, model, tool-call limit, points and facts."""
    claude, ladder = (root / "CLAUDE.md").read_text(), tiers((root / "docs/rules/tiers.md").read_text())
    lines = []
    for item, body in items((root / "TODO.md").read_text()):
        found = facts(body, claude, root)
        points, parts = score(found)
        if points is None:
            lines.append(f"{item}: unplaced (names no file): a mid-tier agent scores it and writes the facts it used")
            continue
        tier = tier_of(points, found.waits, ladder)
        limit = f", {tier.tool_calls} tool calls" if tier.tool_calls else ""
        waits = "; waits on Ghost" if found.waits else ""
        rows = "; ".join(f"{task.split(' (')[0]} {size:,}" for task, size in found.rows) or "none"
        lines.append(f"{item}: {tier.name} ({tier.model}{limit}), {points} points: {', '.join(parts) or 'nothing'}{waits}; "
                     f"rows: {rows}; contracts: {', '.join(found.contracts) or 'none'}; pinned: {', '.join(found.pinned) or 'none'}")
    return lines


# Decision: R-039 (models are named in one map, docs/rules/tiers.md; everywhere an agent reads its instructions, the tier)
TIER_MAP = "docs/rules/tiers.md"
INSTRUCTIONS: tuple[tuple[str, str], ...] = (("CLAUDE.md", ""), ("docs/HANDOFF.md", ""), ("docs/ESCALATIONS.md", "| Date"),
                                              ("docs/NAVIGATION-LOG.md", "## Entries"))
PRODUCT = " scorer"


def models(tier_map: str) -> list[str]:
    """The model names the tier map gives ("Claude Opus" gives "Opus"), each once."""
    return list(dict.fromkeys(re.findall(r"\bClaude (\w+)", tier_map)))


def instruction_texts(root: Path) -> list[tuple[str, str]]:
    """(path, text) for each file an agent reads its instructions in: docs/rules/ but the map, and the INSTRUCTIONS,
    each cut at its marker (the part after is a record, not an instruction)."""
    rules = [(f"docs/rules/{p.name}", p.read_text()) for p in sorted((root / "docs/rules").glob("*.md")) if p.name != "tiers.md"]
    named = [(path, (root / path).read_text()) for path, _ in INSTRUCTIONS]
    cut = [text.partition(marker)[0] if marker else text for (_, text), (_, marker) in zip(named, INSTRUCTIONS)]
    return rules + list(zip([p for p, _ in named], cut))


def stray_models(root: Path) -> list[str]:
    """Each instruction file that names a model rather than a tier, with the names; [] when only the map names them.
    The news scorer's pinned model ("the Haiku scorer") is the product's, not a tier, and is not counted."""
    names = models((root / TIER_MAP).read_text())
    found = []
    for path, text in instruction_texts(root):
        hits = [name for name in names if re.search(rf"\b{name}\b(?!{PRODUCT})", text)]
        if hits:
            found.append(f"{path} names {', '.join(hits)}: name the tier ({TIER_MAP} maps tiers to models, R-039)")
    return found
