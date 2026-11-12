"""TKH-29: what the token harness imports unchanged from the equity harness resolves, is the same object the token
modules use, and the equity harness's goldens stay identical (the equity code, its goldens and `harness/trials.tsv` are
never edited). The copies carry a line naming their original."""
import importlib
from pathlib import Path

import pytest

from neonrain.harness import goldens as equity_goldens
from neonrain.tokenharness import goldens, market, scoring, split, trials

IMPORTED = {
    "neonrain.harness.dispersion": ["Axis", "Dispersion", "axis", "averages", "dispersion"],
    "neonrain.harness.split": ["group_of", "ticker_groups"],
    "neonrain.harness.trials": ["TRIALS_COLUMNS", "HEADER", "TrialConflict", "number", "axis_text", "dispersion_text",
                                "clean", "check_file", "append_trial"],
    "neonrain.harness.goldens": ["rounded", "dumped", "sha256", "first_difference", "in_force"],
    "neonrain.harness.market": ["LayoutRefused", "StampRefused"],
}
COPIED = {"neonrain/tokenharness/trials.py": ["config_hash"],
          "neonrain/tokenharness/split.py": ["folds", "cell"],
          "neonrain/tokenharness/goldens.py": ["write", "check", "index_text", "file_problems"]}
ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(("module", "name"), [(m, n) for m, names in IMPORTED.items() for n in names])
def test_each_imported_name_resolves_in_the_equity_harness(module: str, name: str) -> None:
    assert hasattr(importlib.import_module(module), name)


def test_the_token_modules_use_the_equity_objects_not_copies() -> None:
    assert goldens.dumped is equity_goldens.dumped and goldens.sha256 is equity_goldens.sha256
    assert goldens.in_force is equity_goldens.in_force and goldens.first_difference is equity_goldens.first_difference
    assert split.ticker_groups.__module__ == "neonrain.harness.split"
    assert trials.append_trial.__module__ == "neonrain.harness.trials"
    assert trials.TrialConflict.__module__ == "neonrain.harness.trials"
    assert scoring.dispersion.__module__ == "neonrain.harness.dispersion"
    assert market.LayoutRefused.__module__ == "neonrain.harness.market"


@pytest.mark.parametrize(("path", "name"), [(p, n) for p, names in COPIED.items() for n in names])
def test_each_copy_carries_a_line_naming_its_original(path: str, name: str) -> None:
    lines = (ROOT / path).read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"def {name}("))
    above = "\n".join(lines[max(0, start - 6):start])
    assert "Copied from neonrain.harness" in above, f"{path}: {name}"


@pytest.mark.slow  # runs the whole equity harness on HAR-14's market (6 s)
def test_the_equity_goldens_stay_identical() -> None:
    found = equity_goldens.check(ROOT / "harness" / "goldens", equity_goldens.compute(),
                                 (ROOT / "theGhost.md").read_text())
    assert found == []
