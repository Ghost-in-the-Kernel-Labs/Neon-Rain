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

Last review: ab28865 (2026-11-12, tithe passes 8 and 9, J-101: four debriefs given verdicts, entries wiped)

## Entries

### 2026-11-14 TODO 10.4 (a): T-08's Precision in docs/TOKENHARNESS.md (strong tier)
- **Task:** Precision 11 naming `LSS_holder_own`, `_capped`, `_all` by R-051 and RESULTS.md's "T-08"; read-only, what 10.4 (b) still needs.
- **Opened:** CLAUDE.md's token-harness row, theGhost.md R-045 to R-051, docs/RESULTS.md "T-08", docs/ROADMAP.md 10.4, docs/HANDOFF.md, docs/FINDINGS.md NR-F-13, docs/TOKENHARNESS.md TKH-16 to TKH-29, test/test_tkh_traits.py, neonrain/tokenharness/{scoring,trials}.py, neonrain/harness/{dispersion,trials}.py, scripts/checks/{historyfetch,labelpass,tokenharness_doc,glossary,navigation}.py.
- **Complaints:** the three names are spelled two ways: R-051 writes `_capped`, `_all` as suffixes, RESULTS.md writes them out (`LSS_holder_own_capped`), and this task's brief read them as `LSS_holder_capped`. No row of CLAUDE.md names the real-data side of T-08 (`scripts/checks/historyfetch.py`'s frames, the labelling pass); found by listing `scripts/chain/`.
- **Suggestions:** spell the full metric names wherever they are named (R-051 cannot change; HANDOFF step 6 and briefs can); CLAUDE.md's "universe, T-08" row could name `scripts/checks/historyfetch.py` (the `wallets` frame and its `capped` flag) and `scripts/checks/labelpass.py`.
