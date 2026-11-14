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

Last review: a7abac5 (2026-11-14, after the T-08 probe, J-111: four debriefs given verdicts, entries wiped)

## Entries

### 2026-11-14 TODO 10.5: T-07's expectation and the aggregate features (strong tier)
- **Task:** T-07's expectation in docs/RESULTS.md before any feature; supply in profit, cost distance, holder concentration and new money, stamped by TKH-05, each a glossary term, with tests; no run.
- **Opened:** CLAUDE.md's feature-family row, TODO.md 10.5, docs/ROADMAP.md §3.6 and §6 (phase 10, phase 11, trials), theGhost.md R-040, R-041, R-050 to R-052, docs/modules.json, docs/RESULTS.md "T-08", docs/TOKENHARNESS.md TKH-01 to TKH-08, TKH-15, TKH-18, TKH-21 and Precisions 1 to 4 and 11, neonrain/features/{returns,common}.py, neonrain/actors/costbasis.py, neonrain/tokenharness/{price,market}.py, scripts/checks/t08.py, test/test_actors_costbasis.py, docs/GLOSSARY.md, docs/rules/done.md, docs/JOURNAL.md.
- **Complaints:** the feature-family row points at `neonrain/features`, the equity family (per ticker per day, may import `universe` and `ledger`), which cannot import `actors`; ROADMAP §3.6 puts supply in profit in `tokenbaselines`, which may import `tokenharness` and `chain` but not `actors`. No row or module says where a token feature lives, so the home is a choice (J-112). The readability rule against `*args` met only by running the loop (done.md says it; the row does not).
- **Suggestions:** a CLAUDE.md row "A token feature (phase 10 on)" naming its module once Ghost places it; ROADMAP §3.6's `tokenbaselines` (or a `tokenfeatures` module) to list `actors` among its imports.

### 2026-11-14 TODO 10.5 / T-07: R-054 recorded, T-07's code built (strong tier)
- **Task:** record the ruling tier's fifth round; fill T-07's placeholders and Precision 13; new money over min(W, t − created); T-07's models, lines and power probe with tests; no probe, no calibration.
- **Opened:** the round's rulings (scratch), docs/RESULTS.md "T-07" and "T-08", theGhost.md R-051 to R-053, docs/TOKENHARNESS.md TKH-16 to TKH-23 and Precisions 7, 11, 12, scripts/checks/t08*.py, scripts/t08.py, neonrain/actors/aggregates.py and its tests, neonrain/tokenharness/{price,scoring,split,trials,targets}.py, test/test_t08*.py, test/test_readability.py, docs/modules.json, pyproject.toml, docs/JOURNAL.md, docs/GLOSSARY.md.
- **Complaints:** T-08's code was the model and was enough; nothing said that TKH-21's 10-launch per-cell floor leaves every cell of T-08's synthetic setup undefined (about 2 launches a test cell), found only by a smoke run on a non-probe seed. The function-length limit (39 lines) is in test_readability, not named by the brief's row.
- **Suggestions:** a ruling that fixes a floor for the real run could say whether the synthetic probe keeps it, as R-053's fourth round did for the 80 launches.
