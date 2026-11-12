"""docs/TOKENHARNESS.md's invariants are numbered in sequence, each names its test, and the code names only them (R-042)."""
import re
from pathlib import Path

HEADING = re.compile(r"^## (TKH-\d{2}) (.*)$", re.MULTILINE)
REFERENCE = re.compile(r"\bTKH-\d{2}\b")
HELD = re.compile(r"· held by `test/[a-z_]+\.py`")


def numbering_problems(document: str) -> list[str]:
    """Headings TKH-01, TKH-02, ... each once and with no gap."""
    numbers = [number for number, _ in HEADING.findall(document)]
    found = [f"{n} appears {numbers.count(n)} times" for n in sorted(set(numbers)) if numbers.count(n) > 1]
    for position, number in enumerate(numbers, start=1):
        if number != f"TKH-{position:02d}":
            return found + [f"invariant {position} is {number}, expected TKH-{position:02d}"]
    return found


def holder_problems(document: str) -> list[str]:
    """Every invariant's heading names the test that holds it: "· held by `test/....py`"."""
    return [f"{number} names no test on its heading" for number, rest in HEADING.findall(document) if not HELD.search(rest)]


def unknown(document: str, code: Path) -> list[str]:
    """Invariants the code names and the document does not have."""
    named: set[str] = set()
    for path in sorted(code.rglob("*.py")):
        named |= set(REFERENCE.findall(path.read_text()))
    extra = named - {number for number, _ in HEADING.findall(document)}
    return [f"{code.name}/ names {n}, which docs/TOKENHARNESS.md does not have" for n in sorted(extra)]


def problems(document: str, code: Path) -> list[str]:
    """Everything wrong with the document against the code; [] when it holds."""
    return numbering_problems(document) + holder_problems(document) + unknown(document, code)
