#!/usr/bin/env bash
# The mutation stage of the old gate (R-015a, R-024 c), run nightly: every line the tests are trusted to hold, every
# survivor explained in docs/MUTATION.md or refused, a stale explanation reported (not refused). Last line starts "mutation:".
set -uo pipefail
cd "$(dirname "$0")/.."
bin=.venv/bin
started=$(date +%s)

stop() { echo "mutation: refused at $1"; exit 1; }

rm -rf mutants
$bin/mutmut run > /dev/null 2>&1 || stop "mutmut run (rerun it by hand to see why)"
results=$($bin/mutmut results --all true 2>/dev/null || $bin/mutmut results)
total=$(grep -c ': ' <<< "$results")
killed=$(grep -c ': killed$' <<< "$results")
$bin/python scripts/survivors.py <<< "$results" || stop "an unexplained survivor (R-015a, docs/MUTATION.md)"

mutation_min=$(python3 -c "print(round(($(date +%s) - $started) / 60, 2))")
echo "mutation: passed; mutants ${killed}/${total} killed, the rest explained, ${mutation_min} min"
