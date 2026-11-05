# The coordinator: starting workers, the gate, the commit (R-039)

Read this when you coordinate: you take items from TODO.md, start workers, review their work, run the gate and
commit. The coordinator is the most expensive context in the project; these rules keep it small.

- **The coordinator is the strong tier** (`docs/rules/tiers.md`), not the mid or small (Ghost, 2026-11-05): its
  judgement is worth the higher price per token. The price is held down by what it does not read.
- **Reading goes to workers.** A question that needs many files read, or a long output, goes to a worker that
  answers in a paragraph; the coordinator receives one-page reports (`docs/rules/brief.md`), never transcripts,
  and re-reads no file a worker has read.
- **Each item is scored first** (`.venv/bin/python scripts/token_score.py`) and goes to the cheapest tier its score
  allows, briefed with `docs/rules/brief.md`'s template and its tier's stop limits. Mechanical loops (run the gate,
  read the failure, fix, run again) go to the mid tier; the coordinator returns for the decision a loop cannot make.
- **The gate runs before a commit, never after** (Ghost, 2026-11-05): `scripts/precommit.sh` on the working tree,
  then the commit, its `precommit:` line quoted. Nothing re-runs the gate on a commit already made: a hook that
  re-prompts the coordinator after each commit leaks tokens with every commit (other projects met it).
- **Workers in parallel are gated together.** Workers on different areas at once each keep their work uncommitted
  on their own branch or worktree; their work is combined, and only when one gate run on the combined code passes
  is it committed and pushed. A red combined run is a mid-tier loop, then a decision.
- **Silence while waiting.** A long run is waited on by a background wait that wakes the coordinator; no turn to say
  it is still running. **No turn without a decision:** a log is grepped for `FAILED`, `Error`, `refused`,
  `unexplained`, not read; a file is read in the part needed.
- **Sessions end at a natural point** with `docs/HANDOFF.md` written (done, running, waiting on whom, next); the
  next session starts from it, not from the conversation.
- **Measure it:** each worker's tokens and tool calls go in its journal entry's **Cost**, beside its item's score,
  so the points can be tuned from the record (`docs/rules/tiers.md`).
- **Hooks that fire on every stop cost a full turn each.** One that complains about something done on purpose is
  Ghost's to teach; the coordinator never edits a hook.
