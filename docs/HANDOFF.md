# Handoff: what to work on next, and what is waiting on whom

Read `CLAUDE.md` first, then this. `TODO.md` is the chain in order; `docs/DONE.md` is what is finished;
`docs/ROADMAP.md` (2026-11-12) is the plan. This file says what the next session should actually do, and what it
must not assume. A fresh coordinator starts here, not from the last conversation (R-039).

## Where the project stands (2026-11-12, end of session)

The equity direction is closed (R-041): phases 0 to 3 are the frozen record, phase 4 closed unfinished, phases 5
to 7 dropped. The project is the holder-behaviour direction: from public chain data (Solana first, then Ethereum
and Avalanche through one EVM adapter), each holder's sell point, breakpoint and patience, learned from comparable
launches, feed a non-LLM network giving the probability that the price is now the top or the bottom, and where they
will come (`vision.md`, `docs/VISION-EVALUATION.md` §10 for Ghost's answers, R-041 to R-047).

- **Phase 8 is done but its tithe pass (8.6):** free routes (R-043), the measurement of one launch (NR-F-12: about
  45,000 pump.fun launches a day), storage in the R2 bucket `neon-rain-chain` (R-044), the sampled universe
  (R-045: daily creation windows, about 6,000 launches; a hashed subsample of holders; a fixed age of 7 days).
- **Phase 9 is built and not yet shipped.** `docs/TOKENHARNESS.md` (TKH-01 to TKH-29 and its Precisions) and
  `neonrain/tokenharness/` (market, price, targets, split, scoring, trials, synthetic) with 13 test files and the
  blind mirror (`test/mirror_tkh.py`, `mirror_tkh_scores.py`, written blind, never edited) are on the session branch
  **`wip-tkh`**, pushed. The mirror agrees with the harness within 1e-12 on two synthetic markets. `main` stops at
  `4a85ce5`: nothing of the harness's code is on it.
- **Why it is not on `main`:** the last gate on `wip-tkh` (2026-11-12) left about 123 unexplained mutants: about
  117 in `synthetic.py` (new), 5 in `scoring.py` (the exact-sum reshape), and one segfault
  (`synthetic.x_stamped__mutmut_5`). Earlier runs of the full check took 11.5 and 12.9 minutes against its target of
  10, each beside a worker's tests on four cores; a quiet run has not finished the metric stage yet.

## The next session, in order

1. **Set up the clone for the session branch.** A fresh clone fetches only `main`. Run
   `git config --add remote.origin.fetch '+refs/heads/wip-*:refs/remotes/origin/wip-*' && git fetch origin &&
   git switch wip-tkh`. Then CLAUDE.md's venv. Commit identity: `git config user.name Claude`, `user.email
   noreply@anthropic.com`, every commit with `--author="Ghost <118085043+ghost-in-the-kernel@users.noreply.github.com>"`.
2. **Ship phase 9's code** (R-046: save freely on `wip-tkh`, gate only `main`). Run `scripts/precommit.sh` in the
   background into a scratch file. Hand the survivors to mid-tier workers by module, each in its own worktree
   branched from `wip-tkh` (the brief of `docs/rules/brief.md`; explanations written to the scratchpad and merged into
   `docs/MUTATION.md` by the coordinator; four workers cleared 190 survivors this way in J-099). Then gate again with
   nothing else running. If the full check is still over 10 minutes on a quiet machine, a mid-tier worker speeds it
   (`docs/MUTATION.md`'s knobs; note that `mutmut run "<module>.*"` was not honoured in a worktree, J-099); the
   target moves only by Ghost's word. When the gate passes: `git checkout main && git merge --squash wip-tkh &&
   scripts/commit.sh ...` quoting the `precommit:` line, push at once, and start the next session branch from `main`.
3. **Close phase 9:** 9.4 and 9.5 (their checks are met by the mirror comparison and the trials code: move them to
   DONE with the evidence), 9.6 (met but 7b, a strict xfail by design, NR-F-13), 9.7 the freeze (goldens from the
   synthetic market, `harness/token_goldens/`), 9.8 the tithe pass, and 8.6's.
4. **Then phase 10** (the universe, the falsifying test T-08, the aggregate probe), on Solana, by R-045's design and
   R-047: patience first.

## Starting a session cold

**Who does a task (J-027, R-039):** each task is scored (`scripts/token_score.py`) and goes to a fresh worker at
the cheapest tier its score allows, briefed from `docs/rules/brief.md`; the coordinator (the strong tier,
`docs/rules/coordinator.md`) reviews, gates, writes the journal entry and ships. Questions go to the ruling tier
first (Ghost, 2026-11-12); only cost, accounts and his own decisions go to Ghost. Workers debrief in
`docs/NAVIGATION-LOG.md`. **When the end-of-turn hook asks for a commit and a push, do it** (R-046).

What this environment is, each measured (NR-F-01, NR-F-12, NR-F-14):

1. **No CI and no local machine** (R-003). `scripts/precommit.sh` in the session is the only gate. A
   `.github/workflows/` file appearing is an intrusion: change nothing and report it.
2. **What answers from a session:** Solana's public RPC, and Helius with its key injected by the proxy as a header
   (`mainnet.helius-rpc.com`; `getTransactionsForAddress` works on the free tier, 0.1 credit a transaction);
   Avalanche's public RPC and its Data API, history included, no key; Ethereum's public RPC for recent blocks only
   (history needs BigQuery or a token, NR-F-14); the Cloudflare API, its token injected (R2). `GCP_SA_KEY_JSON` was
   added as an environment variable on 2026-11-12, after this session began: test it with a free BigQuery dry run.
3. **`pip install` may be refused by the session's policy classifier** (J-004): say so and ask Ghost.
4. **Four cores.** A gate and a worker's tests at once slow both; the full-check metric is measured on a quiet
   machine.

## For Ghost: waiting on you

0. **The stop hook** is answered by R-046 (save and push on a session branch); nothing left to teach it.
1. **Delete the branches `probe-plain` and, once shipped, `wip-tkh`** on GitHub (the proxy refuses deletion).
2. **Approve `pip install` if the classifier blocks it.**
3. **R-022 and R-030 still name models in their Decision text** (R-039 wants tiers): say "reword them by tier".
4. **After T-08 (not before):** whether to pay for other launches' price paths, about 4 to 5 million Helius credits
   (one $49 month), if the patience trait shows something (R-047, NR-F-13).

## Trials: questions settled by running something

T-01 and T-02 are answered (phases 1 and 3); T-03 to T-05 closed unrun with the equity direction (R-041). The token
trials are T-06 to T-14 (`docs/ROADMAP.md` §6). T-06 (no skill scores no skill over 100 seeds) holds on the synthetic
market (J-099); T-08's rehearsal recovers a planted patience trait and not a planted level trait from own-trade
information (NR-F-13, R-047).

## What to distrust

A number that looks like success. If a result surprises you by being good, distrust the harness before reporting
it, say so, and stop (`docs/GHOST-IN-THE-KERNEL.md`).
