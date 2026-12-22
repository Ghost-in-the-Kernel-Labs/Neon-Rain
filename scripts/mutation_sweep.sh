#!/usr/bin/env bash
# The mutation stage of the old gate (R-015a, R-024 c), run nightly: every line the tests are trusted to hold, every
# survivor explained in docs/MUTATION.md or refused, a stale explanation reported (not refused). Last line starts "mutation:".
set -uo pipefail
cd "$(dirname "$0")/.."
bin=.venv/bin
started=$(date +%s)

stop() { echo "mutation: refused at $1"; exit 1; }

rm -rf mutants
# J-125: test_tkh_imports' index_text case reads the source text, and in mutants/ mutmut's trampolines push its
# "Copied from" line out of the six lines it reads, so mutmut's stats run failed ("failed to collect stats") and no
# mutant ran. It holds a line of text, which no mutant changes; it still runs in the fast loop. J-177: the four viewer
# tests read which packages the sources import, and mutmut's trampolines import mutmut in every one of them.
export PYTEST_ADDOPTS='--deselect=test/test_tkh_imports.py::test_each_copy_carries_a_line_naming_its_original[neonrain/tokenharness/goldens.py-index_text]
 --deselect=test/test_portable.py::test_the_viewer_lock_must_be_a_part_of_the_main_lock
 --deselect=test/test_portable.py::test_the_viewer_lock_holds_the_four_platform_wheels_and_no_more
 --deselect=test/test_portable.py::test_the_viewer_path_holds_nothing_windows_lacks
 --deselect=test/test_pull.py::test_the_pull_runs_on_the_viewer_lock_and_on_windows'
$bin/mutmut run > /dev/null 2>&1 || stop "mutmut run (rerun it by hand to see why)"
results=$($bin/mutmut results --all true 2>/dev/null || $bin/mutmut results)
total=$(grep -c ': ' <<< "$results")
killed=$(grep -c ': killed$' <<< "$results")
$bin/python scripts/survivors.py <<< "$results" || stop "an unexplained survivor (R-015a, docs/MUTATION.md)"

mutation_min=$(python3 -c "print(round(($(date +%s) - $started) / 60, 2))")
echo "mutation: passed; mutants ${killed}/${total} killed, the rest explained, ${mutation_min} min"
