"""Scores each open TODO item and places it in a tier, with no model (R-039 (1); docs/rules/tiers.md).

Run: .venv/bin/python scripts/token_score.py
One line per open item: its tier, that tier's model and tool-call limit, the points and the facts that made them.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.checks import token_score  # noqa: E402


def main(root: Path) -> int:
    """Prints the scores; exit 1 when an instruction file names a model rather than a tier."""
    for line in token_score.report(root):
        print(line)
    stray = token_score.stray_models(root)
    for problem in stray:
        print(problem, file=sys.stderr)
    return 1 if stray else 0


if __name__ == "__main__":
    sys.exit(main(ROOT))
