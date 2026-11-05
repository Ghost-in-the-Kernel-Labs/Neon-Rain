# Tiers: the one place a model is named (R-039)

Read this when you start a worker, take an item from TODO.md, or need to know which tier you are (your system prompt
names your model; find it below). Everywhere else the project names the tier, never the model:
`scripts/checks/token_score.py` reads this table for its edges and fails the fast loop when an instruction file
(`docs/rules/`, `CLAUDE.md`, `docs/HANDOFF.md`, the headers of `docs/ESCALATIONS.md` and `docs/NAVIGATION-LOG.md`)
names a model (`test/test_token_score.py`). The news scorer's pinned model is the product's, not a tier (R-008).

| Tier | Model | Most points | Tool calls | Gets |
| --- | --- | --- | --- | --- |
| Small | Claude Haiku | 3 | 40 | Mechanical work with a mechanical pass line inside one routing row's working set: a test for a named mutant, a document regenerated, a rename, a lint fix, the reputation search of `docs/rules/dependencies.md`. |
| Mid | Claude Sonnet | 7 | 120 | A feature across a few files and one or two layers; the small tier's escalations (`docs/rules/escalation.md`); the gate's mechanical loops; scoring an item the script leaves unplaced. |
| Strong | Claude Opus | - | - | The coordinator (`docs/rules/coordinator.md`); design, Ghost's questions, security posture, a failure whose cause is unknown, the mid tier's escalations. |

**The ruling tier: Claude Fable.** R-030's ladder sends a question no worker and no coordinator can settle here first;
it rules, and passes to Ghost only a question that is genuinely uncertain. It is not given items.

**Points** (`.venv/bin/python scripts/token_score.py`): one per 10,000 tokens of the working set (the files of the
routing rows the item's named paths fall under, and those paths); two per code layer beyond the first; three for a
contract id or a pinned file; minus two for a `Check:` line that names a test or a script. An item that waits on
Ghost goes to the strong tier, never scored down; one that names no file is unplaced, and a mid-tier agent scores it
and writes the facts it used into the item, so the script can place the next. The edges above and the points are
thresholds: changed with Ghost's word, from the measured record (R-039 (6): each worker's tokens and tool calls kept
with its item's score, in its journal entry's **Cost**).

An agent started with the Agent tool takes its tier's model as `model`, the name above in lower case (`haiku`,
`sonnet`, `opus`). When a model changes, this file is the only edit: the column above.
