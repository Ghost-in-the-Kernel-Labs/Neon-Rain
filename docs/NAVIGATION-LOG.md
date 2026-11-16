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
