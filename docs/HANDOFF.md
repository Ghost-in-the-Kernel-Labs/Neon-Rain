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

- **Phase 8 is done:** free routes (R-043), the measurement of one launch (NR-F-12: about 45,000 pump.fun launches a
  day), storage in the R2 bucket `neon-rain-chain` (R-044), the sampled universe (R-045: daily creation windows,
  about 6,000 launches; a hashed subsample of holders; a fixed age of 7 days).
- **Phase 9 is done and on `main`** (`ab28865`): `docs/TOKENHARNESS.md` (TKH-01 to TKH-29 and its Precisions),
  `neonrain/tokenharness/`, its tests, the blind mirror (`test/mirror_tkh.py`, `mirror_tkh_scores.py`, never edited),
  and the freeze: `harness/token_goldens/`, `harness_version` "1" (TKH-28). From here a harness change needs every
  golden identical or a decision (R-002). One strict xfail stays by design: TKH-26 item 7b (NR-F-13).
- **The tests are three tiers (R-048).** The gate, `scripts/precommit.sh`, is the fast loop (`scripts/fast_loop.sh`),
  the slow tests, ruff and the metrics, in about two minutes; the medium set at each tithe is empty. Mutation is
  `scripts/mutation_sweep.sh`, a nightly sweep started by a scheduled task at 08:31 UTC: a survivor it finds is
  ordinary work, fixed there and shipped through the gate; a worker never runs the sweep to prove a change.
- **Tithe passes 8 and 9** were done as one pass (`docs/rules/tithe.md`); the coordinator reviews it.

## The next session, in order

1. **Cold start:** `git fetch origin && git status -sb`, then `CLAUDE.md`'s venv, then branch from `main`
   (R-046: save freely on a `wip-` branch, gate only `main`). A fresh clone fetches only `main`: add
   `remote.origin.fetch '+refs/heads/wip-*:refs/remotes/origin/wip-*'` for a session branch. Commit identity: `git
   config user.name Claude`, `user.email noreply@anthropic.com`, every commit with
   `--author="Ghost <118085043+ghost-in-the-kernel@users.noreply.github.com>"`.
2. **Read what the last nightly sweep left** (R-048 (c)) before starting new work; fix its survivors first.
3. **Phase 10** (`docs/ROADMAP.md` §6; TODO 10.1 on), on Solana, by R-045's design and R-047: **patience first.**
   10.1 the universe (dead and rugged included; counts by month in `docs/FINDINGS.md`), 10.2 swaps and holdings
   (`scripts/probe/` grows from the NR-F-12 probe; extracts to the R2 bucket, never to git), 10.3 cost basis, then
   **10.4, T-08:** write its kill criterion before the run, with the expectation in `docs/RESULTS.md`; NR-F-13 says
   a null closes time-expressed traits only, and a level trait needs past launches' price paths (a fetch-budget
   question for Ghost, below). Then 10.5 to 10.7 (aggregate features, T-07; what a top looked like; the tithe pass).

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
4. **Four cores.** A gate and a worker's tests at once slow both; the gate's minutes are measured on a quiet
   machine.

## For Ghost: waiting on you

0. **The stop hook** is answered by R-046 (save and push on a session branch). Where it asks for Claude as author, R-041
   holds: Ghost is the author, Claude the committer, so the commits reach his velocity tracker; the hook is his to change.
1. **Delete the branches `wip-tkh` (shipped) and `probe-plain`** on GitHub (the proxy refuses deletion); also
   `wip-p9close` once the tithe pass is merged.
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
