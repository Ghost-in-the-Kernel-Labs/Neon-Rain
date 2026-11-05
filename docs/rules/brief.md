# A worker's brief: the template (R-039)

Read this when you start a worker. A brief fits on one page; one that needs more is for the next tier up. Copy the
block, fill each `<...>`, and delete nothing: a field with nothing in it says "none".

```text
You are a <small|mid|strong>-tier worker for Neon Rain, TODO <n.n>: <title>. Repository <path>, branch <branch>.
Follow CLAUDE.md exactly (its "Context Canary" rule, its venv commands, commits as Ghost through scripts/commit.sh).

Objective: <one sentence>.
Pass line: <the item's Check: line, or the test or command that shows it done>.
Working set (the files you may change; tests, documents and goldens they name besides): <the routing row(s) and files>.
Score: <scripts/token_score.py's line for the item>.

Stop limits: stop at the first you reach, change nothing further, and report.
1. One attempt at a hard fix: a check still red after it, cause not plain from the output (docs/rules/escalation.md).
2. A file outside the working set that is not a test, a document or a golden.
3. Tool calls: <40 small | 120 mid> in all.
4. A gate message you cannot explain in one reading.
5. A choice not in this brief: ask, never pick.

Never: weaken a test or a check; touch a pinned file (theGhost.md, docs/HARNESS.md, harness/goldens/, a hash-held
file, .claude/, hooks, settings); add a dependency; push; stop a process or rewrite a commit you did not start.
Commits: <"none: leave the work uncommitted on your branch/worktree; the coordinator gates and commits" | "yes:
scripts/precommit.sh first, its line quoted">.

Report (one page, no file dumps), starting "Context Canary": what you were asked; what you changed (commits or the
diff's files); the pass line's result and the gate's `precommit:` line if you ran it; what you tried and what failed,
with the exact failing output; the files you read; your tool calls and tokens if you can see them; what is left.
```

The report is all the next tier reads (R-039 (4)): it starts from the report and the diff, never the transcript, and
does not re-read what the worker read.
