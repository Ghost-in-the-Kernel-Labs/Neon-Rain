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
- **Save freely, gate only `main`** (R-046, from Suite Builder's advice of 2026-11-12). Work is saved to a session
  branch (`wip-<topic>`) with a plain commit and push as often as wanted; nothing there is released. The gate,
  `scripts/precommit.sh`, runs on the session branch with its tree committed and clean, in the background, its
  output in a scratch file. When it passes, `main` takes the same tree in one step and is pushed at once: `git
  checkout main && git merge --squash <branch> && scripts/commit.sh ... && git push`, the commit quoting the gate's
  `precommit:` line. `main` is never ahead of origin across a turn, and a squash keeps R-012's count to what ships.
  A new session branch starts from `main` after each ship.
- **When the end-of-turn hook asks you to commit and push, do it: that is the answer** (R-046). On a session branch
  it costs nothing; arguing with it costs a turn each time it fires.
- **Commit identity:** author Ghost, committer Claude (R-041): `git config user.name Claude`, `user.email
  noreply@anthropic.com`, every commit with `--author="Ghost <118085043+ghost-in-the-kernel@users.noreply.github.com>"`.
  A merge, cherry-pick or `--continue` writes a commit too, and takes the same.
- **Workers in parallel are gated together.** Each worker has its own git worktree (never the coordinator's
  checkout; `.claude/worktrees/` is ignored), branched from the session branch; their work is combined on the session
  branch and gated once. Their scratch output goes to the scratchpad, never into the repository. A red combined run is
  a mid-tier loop, then a decision.
- **A commit names its files.** In any checkout a worker might share, `git add` names each file; never `git add -A`
  or `git add .` (J-148: a coordinator's `-A` swept a worker's unfinished files into its commit).
- **Silence while waiting.** A long run is waited on by a background wait that wakes the coordinator; no turn to say
  it is still running. **No turn without a decision:** a log is grepped for `FAILED`, `Error`, `refused`,
  `unexplained`, not read; a file is read in the part needed.
- **Sessions end at a natural point** with `docs/HANDOFF.md` written (done, running, waiting on whom, next); the
  next session starts from it, not from the conversation.
- **Measure it:** each worker's tokens and tool calls go in its journal entry's **Cost**, beside its item's score,
  so the points can be tuned from the record (`docs/rules/tiers.md`).
- **Hooks that fire on every stop cost a full turn each.** One that complains about something done on purpose is
  Ghost's to teach; the coordinator never edits a hook.
