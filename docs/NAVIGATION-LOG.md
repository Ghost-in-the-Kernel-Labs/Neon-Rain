# Navigation log: what agents found hard to find

Each new task goes to a fresh worker at its scored tier (no context carried from an earlier task), and the
coordinator reviewing it pushes it (`docs/rules/tiers.md`, R-039). At the end of its task the agent debriefs here: one entry,
its complaints and suggestions about finding its way (routing rows, documents, names, rules that were
unclear), not about the task's code. Ghost's rule, 2026-10-23 (J-027).

**The review, at every tithe pass and every ten commits or so** (`docs/rules/tithe.md` step 4) (`scripts/precommit.sh` prints how many since the last):
read the entries for what agents converge on. With nothing actionable, wipe the entries and go on.
With something actionable, wipe the entries too, and review each item for validity first; act on the
valid ones (a routing row, a document, a name), and take any open question to the ruling
tier (`docs/rules/tiers.md`). Record the review in the journal, then set the line below to the review's commit.

Last review: 5d9a380 (2026-11-16, the review of eleven debriefs, J-124: verdicts in the journal, entries wiped)

## Entries

### 2026-11-16 R-057 (5)'s scoped mutation sweep (Claude Opus, strong tier)
- **Task:** run the scope's mutants (neonrain.actors, scripts.checks.t08*, neonrain.chain.labels), kill or explain each survivor.
- **Opened:** CLAUDE.md, theGhost.md R-057, docs/MUTATION.md, pyproject.toml [tool.mutmut], scripts/mutation_sweep.sh, scripts/survivors.py, scripts/checks/mutation.py, mutmut's `__main__.py` (filtering, stats), the scope's seven source files and their tests, test/test_tkh_imports.py, test/conftest.py, neonrain/tokenharness/market.py (`strictly_earlier`, `check_swaps`), docs/JOURNAL.md, this file.
- **Complaints:** every `mutmut run` (scoped or full) stops at "failed to collect stats. runner returned 1" with no reason shown: `test_tkh_imports.py`'s index_text case reads source text, and mutmut's trampolines push its "Copied from" line out of the six lines it reads, so the stats run fails; the scoped glob was blamed first. MUTATION.md says how to explain a survivor but not that the code a slow test alone reaches is "no tests" under mutmut (slow tests are deselected), which is half of this scope. J-080's "drop a no-op argument, do not explain it" collides with a worker brief that forbids touching the scope's source.
- **Suggestions:** MUTATION.md: a line that a stats-run failure is a failing test in `mutants/` (run pytest there to see it), and the `PYTEST_ADDOPTS=--deselect` workaround until the test is fixed; a line on "no tests" mutants and what to do with code only a slow test reaches.
