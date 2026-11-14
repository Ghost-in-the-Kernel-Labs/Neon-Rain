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

### 2026-11-14 TODO 10.4: R-053's second amendment, the seeds 3 to 12 probe, NR-F-16 (strong tier)
- **Task:** record the ruling tier's fourth round as R-053's second amendment, make the probe print what it asks, run the probe once, write NR-F-16 and RESULTS.md's power statement.
- **Opened:** theGhost.md R-053, scripts/checks/t08_probe.py, scripts/t08.py, test/test_t08_probe.py, docs/RESULTS.md "T-08", pyproject.toml (`[tool.mutmut]`), docs/JOURNAL.md, docs/journal/J-101-110.md, docs/FINDINGS.md, docs/rules/done.md, docs/rules/tithe.md, this file.
- **Complaints:** the brief asked for the probe to "print" the new numbers while `scripts/t08.py` (which prints) was outside the working set; the probe's `--out` JSON carries them, so the CLI was left alone. The brief asked for an amendment commit, a code commit, a finding commit and a separate review commit; with five commits since the last tithe that is nine, and R-012 makes the eighth a tithe, so the amendment and its code went in one commit and the review is the eighth; neither the brief nor this header says whether a navigation review may be that tithe.
- **Suggestions:** briefs that ask for a review commit could say how it sits against R-012's count; this header could say whether a review commit outside a tithe pass carries `tithe:`.

### 2026-11-14 TODO 10.4 (b), third part: R-053's amendment, T-08's CLI and tests (strong tier)
- **Task:** record the ruling tier's third round as an amendment to R-053; `scripts/t08.py` (synthetic, probe) with the probe's rule in `scripts/checks/t08_probe.py`; `test/test_t08*.py`.
- **Opened:** the rulings file, theGhost.md R-053 and R-039/R-045 (the amendment form), docs/RESULTS.md "T-08", docs/TOKENHARNESS.md Precision 12, docs/JOURNAL.md, scripts/checks/t08*.py, neonrain/harness/{dispersion,trials}.py, neonrain/tokenharness/{split,trials}.py, scripts/precommit.sh, pyproject.toml, mutmut's own copy order, this file's header.
- **Complaints:** CLAUDE.md's "script" row says scripts/checks is mutated and only the thin CLI goes to `also_copy`, while R-053 (6) and the brief said each t08 module goes in `also_copy`; mutmut copies `also_copy` after the sources, so listing a mutated file there risks the unmutated copy. R-051's "fewer than 80 launches: undecided" was set for the real universe; the synthetic one has 120 launches and a seed's scored rows sit near 80 (seed 0: 81), which the probe's counts (item 6) do not say how to treat. A second write of the same run's lines appends a new trial (HAR-09), which a reader of "a clash leaves the file byte-identical" may not expect.
- **Suggestions:** R-053 (6)'s "each in also_copy" read as "the CLI in also_copy, the modules in source_paths"; the ruling tier to say whether the 80-launch floor applies to the synthetic probe (both counts are written).

### 2026-11-14 TODO 10.4 (a): T-08's Precision in docs/TOKENHARNESS.md (strong tier)
- **Task:** Precision 11 naming `LSS_holder_own`, `_capped`, `_all` by R-051 and RESULTS.md's "T-08"; read-only, what 10.4 (b) still needs.
- **Opened:** CLAUDE.md's token-harness row, theGhost.md R-045 to R-051, docs/RESULTS.md "T-08", docs/ROADMAP.md 10.4, docs/HANDOFF.md, docs/FINDINGS.md NR-F-13, docs/TOKENHARNESS.md TKH-16 to TKH-29, test/test_tkh_traits.py, neonrain/tokenharness/{scoring,trials}.py, neonrain/harness/{dispersion,trials}.py, scripts/checks/{historyfetch,labelpass,tokenharness_doc,glossary,navigation}.py.
- **Complaints:** the three names are spelled two ways: R-051 writes `_capped`, `_all` as suffixes, RESULTS.md writes them out (`LSS_holder_own_capped`), and this task's brief read them as `LSS_holder_capped`. No row of CLAUDE.md names the real-data side of T-08 (`scripts/checks/historyfetch.py`'s frames, the labelling pass); found by listing `scripts/chain/`.
- **Suggestions:** spell the full metric names wherever they are named (R-051 cannot change; HANDOFF step 6 and briefs can); CLAUDE.md's "universe, T-08" row could name `scripts/checks/historyfetch.py` (the `wallets` frame and its `capped` flag) and `scripts/checks/labelpass.py`.

### 2026-11-14 TODO 10.3: the actors module, R-052's fixes (strong tier)
- **Task:** bring `neonrain/actors` from wip-p10, fix the four ruled defects and choice 3, write R-052.
- **Opened:** the rulings file, neonrain/actors/, test/test_actors_costbasis.py, docs/modules.json, theGhost.md R-049 to R-051, docs/TOKENHARNESS.md (grep for "strictly earlier" and Precision 3), docs/JOURNAL.md, docs/journal/J-101-110.md, this file's header.
- **Complaints:** the defect-3 ruling said "same key" and the code's key had no time; the test fixtures reuse (height, index) across seconds, so the rule only held while the pool condition masked it. TKH-04 Precision 3 is found by grep only: TKH-04's own paragraph does not point to it.
- **Suggestions:** say "place (time, height, index)" rather than "key" in rulings and docstrings; TKH-04 could end with "see Precision 3" (a pinned file: Ghost's call).
