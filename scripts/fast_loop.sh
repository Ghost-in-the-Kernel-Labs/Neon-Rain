#!/usr/bin/env bash
# The fast loop (AGT-02, R-024 c): the one command an agent runs, and the one scripts/precommit.sh times. Prints
# pytest's output; exits nonzero if any shard failed. Run a single file with `.venv/bin/pytest <file>` instead.
set -uo pipefail
cd "$(dirname "$0")/.."
bin=.venv/bin

# R-024 (c): the fast loop is four pytest processes, side by side (the box has four cores, and each takes one polars
# thread under -m "not slow"): every test file in test/ goes to the lightest of four shards, longest first, by the seconds
# the file took when last timed (a file not named below weighs 0.3 s), so a new file is run, never left out. Each process
# gets its own temp root (J-055). pytest's 5 is "no tests collected" (a shard whose files are all slow): fine.
fast_logs=$(mktemp -d)
mapfile -t shards < <($bin/python - <<'PY'
import glob
WEIGHT = {"test_tkh_mirror": 16.1, "test_t08_rows": 11.9, "test_t08_pins": 10.8, "test_tkh_goldens": 5.3, "test_tkh_adversarial": 5.3,
          "test_baselines": 2.5, "test_harness_adversarial": 2.3, "test_tkh_split": 1.8, "test_tkh_synthetic": 1.7,
          "test_commit_script": 1.4, "test_table": 1.3, "test_tree": 1.3, "test_indicators": 1.2,
          "test_checkpoint": 1.2, "test_actors_aggregates": 1.1, "test_feature_table": 1.1, "test_next_id": 1.0}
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
rm -rf "$fast_logs"
exit "$fast_failed"
