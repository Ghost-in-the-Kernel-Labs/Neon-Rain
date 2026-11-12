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

Last review: d1d4d63 (2026-10-30, tithe pass 3, J-084: twelve debriefs and phase 3's routing, entries wiped)

## Entries

### 2026-11-01 R-038 adopted in its PyPI form (Claude Sonnet)
- **Task:** adopt R-038 (the dependency posture): rules in docs/rules/dependencies.md, reasons in docs/SUPPLY-CHAIN.md, the wheel scan and a fetch helper as code, the pinned read-only reviewer, the reviewed-versions record, what the box can reach
- **Opened:** CLAUDE.md, docs/rules/dependencies.md, docs/rules/done.md, docs/SUPPLY-CHAIN.md, theGhost.md (R-038), the posture file in the scratchpad, scripts/checks/supply_chain.py, test/test_supply_chain.py, scripts/checks/tables.py, scripts/checks/readability.py, scripts/precommit.sh, pyproject.toml, requirements.lock, requirements.in
- **Complaints:** the "supply chain" row names no check file; `scripts/checks/supply_chain.py` was found by grepping the test's import. Nothing says a new `scripts/*.py` CLI that no test runs needs no `also_copy` entry in pyproject.toml, nor that a new check module under scripts/checks is mutated at once (so every string in a rule table needs its own test). `docs/MUTATION.md` is long for the one question "how do I keep a rule table's strings from surviving". The lock holds sdist hashes beside wheel hashes, which the old SUPPLY-CHAIN.md did not say. The box's network allow-list is documented only through `read_documentation`; nothing in the repository says OSV is blocked.
- **Suggestions:** add `scripts/checks/supply_chain.py` and `docs/REVIEWED-VERSIONS.md` to the supply-chain row (CLAUDE.md is at its word limit, so Ghost or Opus decides which words go); a line in done.md that a table of regex strings is tested with one hit and one miss per alternative; a line in dependencies.md on which hosts the environment allows (written in SUPPLY-CHAIN.md now).

### 2026-11-05 R-039 built: the scoring script, the tier map, the brief, the coordinator's rules (strong tier)
- **Task:** HANDOFF step 2: score each TODO item by script, one file maps tiers to models, a worker-brief template, the coordinator's rules where agents read them; Ghost's 2026-11-05 amendment to R-039.
- **Opened:** CLAUDE.md, docs/HANDOFF.md, theGhost.md (R-022, R-030, R-038 to R-040), docs/rules/escalation.md, docs/rules/done.md, docs/rules/tithe.md, docs/JOURNAL.md, TODO.md, scripts/checks/tables.py, scripts/checks/metrics.py, scripts/checks/todo.py, scripts/checks/pointers.py, scripts/checks/readability.py, scripts/next_id.py, test/test_next_id.py, scripts/precommit.sh, pyproject.toml, docs/ESCALATIONS.md, docs/NAVIGATION-LOG.md, Suite Builder's docs/TOKEN-POSTURE.md and scripts/score-items.mjs (read only, for the points)
- **Complaints:** the "script that is not a document check" row was the right one and its model (`tables.py`) is a helper, not a script's logic; `metrics.py`'s `opened` was the nearer model for a working set. Nothing in the repository holds R-039's posture text: its points and limits were found in Suite Builder's TOKEN-POSTURE.md. theGhost.md's header (only Ghost rewords a Decision) is the one rule that stopped part of the handoff's scope (R-022 and R-030), and the handoff did not mention it.
- **Suggestions:** the handoff's scope for a change to a decision's text names theGhost.md's header rule beside it; `docs/rules/tiers.md` now holds the points, so the next scoring change starts there.

### 2026-11-12 HANDOFF priority 0, step 1, and a tithe commit (strong tier)
- **Task:** evaluate `vision.md` against R-040 and ROADMAP §6 with Ghost; write the evaluation; record Ghost's answers; the tithe commit that came due.
- **Opened:** CLAUDE.md, docs/HANDOFF.md, vision.md, theGhost.md (R-040), docs/ROADMAP.md §6, docs/rules/tithe.md, docs/NAVIGATION-LOG.md, docs/JOURNAL.md, data/MANIFEST.md, test/test_artifacts.py
- **Complaints:** the local clone was two commits behind `main`, and the first HANDOFF read lacked priority 0: "Starting a session cold" says clone, not fetch an existing clone. "The data and artifact folders" took a grep of theGhost.md (R-016) to resolve into the two private repositories; no routing row names `neon-rain-artifacts`. Ghost's answers to a planning question lived only in the conversation until written into a document; a tithe may not touch theGhost.md, so they went into the evaluation's §10. The stop hook asks for Claude as author, against CLAUDE.md's "authored as Ghost" (Ghost: Ghost the author, Claude the committer).
- **Suggestions:** HANDOFF's cold start says `git fetch && git status -sb` before reading it; the dataset row names both private repositories; CLAUDE.md's "Two rules" gains the committer (R-041).

### 2026-11-12 Tithe passes 8 and 9, as one pass (Claude Sonnet)
- **Task:** TODO 8.6 and 9.8: every step of `docs/rules/tithe.md`; CLAUDE.md's rows, TODO.md and docs/HANDOFF.md rewritten to the roadmap as it stands (phase 9 on `main`, R-048's three tiers).
- **Opened:** docs/rules/tithe.md, CLAUDE.md, TODO.md, docs/HANDOFF.md, docs/ROADMAP.md (§6, phases 8 to 10 and the trials), docs/NAVIGATION-LOG.md, docs/AGENT.md, scripts/precommit.sh, docs/DONE.md (the 8.x and 9.x entries), theGhost.md (R-048), docs/TOKENHARNESS.md (headings), docs/modules.json (the tokenharness entry), scripts/fast_loop.sh, docs/FINDINGS.md (NR-F-12 to NR-F-14)
- **Complaints:** CLAUDE.md had no row for the token harness, its synthetic market, the mirror or `harness/token_goldens/`: a fresh agent on phase 9's code had no row to match (added, and the word limit forced cuts elsewhere). `scripts/precommit.sh` printed `navigation log: ? commits` because a worktree here starts shallow and the "Last review" commit is not in a shallow history; nothing in the repository says so, and the line reads like a bug in the log. TODO.md held no phase 10, so "what to work on" after 9.8 had to be taken from ROADMAP §6. HANDOFF's "next session" list still described shipping `wip-tkh`. The tithe rules still said "full check" for what is now the gate. CLAUDE.md is at 1,398 of 1,400 words: any new row costs a cut.
- **Suggestions:** the commit-count line says "(history is shallow: `git fetch --unshallow`)" when the count fails (a change to `scripts/precommit.sh`, not to a check: Ghost or the coordinator); a routing row per phase as it closes, with the equity rows folded when their phase is a frozen record, to give CLAUDE.md room.
