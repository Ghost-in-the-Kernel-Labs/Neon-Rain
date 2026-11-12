#!/usr/bin/env bash
# The check before a push: there is no CI (R-003, AGT-07), so this is the gate. Quote its last line in the commit.
# In order: the fast loop, ruff (R-015b), mutation testing with every survivor explained (R-015a), the metrics.
set -uo pipefail
cd "$(dirname "$0")/.."
bin=.venv/bin
started=$(date +%s)

stop() { echo "precommit: refused at $1"; exit 1; }

# R-024 (c): the fast loop is four pytest processes, side by side (the box has four cores, and each takes one polars
# thread under -m "not slow"): every test file in test/ goes to the lightest of four shards, longest first, by the seconds
# the file took when last timed (a file not named below weighs 0.3 s), so a new file is run, never left out. Each process
# gets its own temp root (J-055). pytest's 5 is "no tests collected" (a shard whose files are all slow): fine.
loop_started=$(date +%s.%N)
fast_logs=$(mktemp -d)
mapfile -t shards < <($bin/python - <<'PY'
import glob
WEIGHT = {"test_tkh_mirror": 18.8, "test_tkh_adversarial": 5.6, "test_baselines": 3.0, "test_harness_adversarial": 2.6,
          "test_tkh_synthetic": 1.9, "test_tkh_split": 1.7, "test_commit_script": 1.6, "test_table": 1.6,
          "test_indicators": 1.5, "test_next_id": 1.4, "test_tree": 1.3, "test_feature_table": 1.1,
          "test_checkpoint": 1.1, "test_artifacts": 0.9}
shards: list[tuple[float, list[str]]] = [(0.0, []) for _ in range(4)]
for f in sorted(glob.glob("test/test_*.py"), key=lambda f: (-WEIGHT.get(f[5:-3], 0.3), f)):
    i = min(range(4), key=lambda k: shards[k][0])
    shards[i] = (shards[i][0] + WEIGHT.get(f[5:-3], 0.3), [*shards[i][1], f])
for _, files in shards:
    print(" ".join(sorted(files)))
PY
)
fast_pids=()
for n in 0 1 2 3; do
  mkdir -p "$fast_logs/tmp$n"
  # shellcheck disable=SC2086
  PYTEST_DEBUG_TEMPROOT="$fast_logs/tmp$n" $bin/pytest ${shards[$n]} > "$fast_logs/$n" 2>&1 & fast_pids+=($!)
done
fast_failed=0
for n in 0 1 2 3; do
  wait "${fast_pids[$n]}"; code=$?
  [ "$code" = 5 ] && code=0
  [ "$code" = 0 ] || fast_failed=1
done
cat "$fast_logs"/[0-9]
[ "$fast_failed" = 0 ] || stop "the fast loop"
fast_loop=$(python3 -c "print(round($(date +%s.%N) - $loop_started, 2))")

# The slow tests (R-024 c): independent files, so one pytest process each, side by side (the box has cores to spare);
# the last process takes every slow test in a file not named above, so a new slow file is run, never left out. The one
# slow test that takes two minutes alone (the no-skill forecaster, 119 s) has a process of its own and is deselected
# from the last, so no process carries more than it: the stage is as long as that test, not as long as its file.
slow_started=$(date +%s)
slow_logs=$(mktemp -d)
named=(test/test_harness_adversarial.py test/test_noise_band.py test/test_the_freeze.py test/test_survivorship_probe.py)
long_slow=test/test_tkh_adversarial.py::test_a_no_skill_forecaster_shows_no_skill_against_climatology_and_skill_against_a_constant
# Each process gets its own temp root: side by side, they raced on pytest's shared `pytest-current` link (J-055).
for n in 1 2 3 4 5; do mkdir -p "$slow_logs/tmp$n"; done
PYTEST_DEBUG_TEMPROOT="$slow_logs/tmp1" $bin/pytest -m slow test/test_harness_adversarial.py > "$slow_logs/1" 2>&1 & slow_pids=($!)
PYTEST_DEBUG_TEMPROOT="$slow_logs/tmp2" $bin/pytest -m slow test/test_noise_band.py > "$slow_logs/2" 2>&1 & slow_pids+=($!)
PYTEST_DEBUG_TEMPROOT="$slow_logs/tmp3" $bin/pytest -m slow test/test_the_freeze.py test/test_survivorship_probe.py > "$slow_logs/3" 2>&1 & slow_pids+=($!)
PYTEST_DEBUG_TEMPROOT="$slow_logs/tmp4" $bin/pytest -m slow "$long_slow" > "$slow_logs/4" 2>&1 & slow_pids+=($!)
PYTEST_DEBUG_TEMPROOT="$slow_logs/tmp5" $bin/pytest -m slow "${named[@]/#/--ignore=}" "--deselect=$long_slow" > "$slow_logs/5" 2>&1 & slow_pids+=($!)
slow_failed=0
for n in 0 1 2 3 4; do
  wait "${slow_pids[$n]}"; code=$?
  [ "$n" = 4 ] && [ "$code" = 5 ] && code=0  # pytest's 5 is "no tests collected": no other slow file, fine
  [ "$code" = 0 ] || slow_failed=1
done
cat "$slow_logs"/[0-9]
[ "$slow_failed" = 0 ] || stop "the slow tests (the harness on the synthetic market)"
slow=$(( $(date +%s) - slow_started ))

$bin/ruff check . || stop "ruff (R-015b)"

rm -rf mutants
$bin/mutmut run > /dev/null 2>&1 || stop "mutmut run (rerun it by hand to see why)"
results=$($bin/mutmut results --all true 2>/dev/null || $bin/mutmut results)
total=$(grep -c ': ' <<< "$results")
killed=$(grep -c ': killed$' <<< "$results")
$bin/python scripts/survivors.py <<< "$results" || stop "an unexplained survivor (R-015a, docs/MUTATION.md)"

full_check=$(python3 -c "print(round(($(date +%s) - $started) / 60, 2))")
$bin/python scripts/metrics.py --fast-loop "$fast_loop" --full-check "$full_check" || stop "a metric that regressed"

reviewed=$(sed -n 's/^Last review: \([0-9a-f]*\) .*/\1/p' docs/NAVIGATION-LOG.md)
since=$(git rev-list --count "$reviewed..HEAD" 2>/dev/null || echo "?")
echo "navigation log: $since commits since its last review$( [ "$since" != "?" ] && [ "$since" -ge 10 ] && echo ': review due (docs/NAVIGATION-LOG.md)')"

echo "precommit: passed; fast loop ${fast_loop}s, slow ${slow}s, mutants ${killed}/${total} killed, the rest explained, ${full_check} min"
