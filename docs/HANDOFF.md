# Handoff: what to work on next, and what is waiting on whom

Read `CLAUDE.md` first, then this. `TODO.md` is the chain in order; `docs/DONE.md` is what is finished;
`docs/ROADMAP.md` (2026-11-12) is the plan. This file says what the next session should actually do, and what it
must not assume. A fresh coordinator starts here, not from the last conversation (R-039).

## Where the project stands (2026-11-14, after the overnight session)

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
  ordinary work, fixed there and shipped through the gate; a worker never runs the sweep to prove a change. **The
  sweep has never run:** its first firing (2026-11-13) could not reach the repository (its routine's environment has
  no access; J-106), so phase 10's code has had no mutation run.
- **Tithe passes 8 and 9** were done as one pass (`docs/rules/tithe.md`); the coordinator reviews it.
- **Phase 10 begun overnight, 2026-11-13** (J-102; Ghost asleep, the ruling tier ruled under his delegation):
  `main` has `neonrain/chain/` (the sample's windows, R-045; the pump.fun extractor; the end labels and the rugs
  extract, R-049), `scripts/chain/` (the R2 store, the SOL/USD fetcher of R-050, the window fetcher, the labelling
  pass, the holders' histories) with their logic in `scripts/checks/`, and T-08's kill criterion in
  `docs/RESULTS.md` (R-051), written before any run. `wip-p10` is `main` plus 32 commits: the streaming extractor,
  the retries, R-045 (b)'s amendment (every fourth holder window), NR-F-15 (provisional), J-103 to J-106, and
  `neonrain/actors/` (cost basis by raw address, 10.3), which waits on Ghost (a new module).
- **The data, in R2** (nothing in git): the universe 146 of 183 windows; the holders' histories done (232 launches
  hold a scored uncapped wallet, T-08 can decide); SOL/USD 23,623 of 54,553 points (to 2026-07-27). About 330,000
  Helius credits used of the free month's 1 million.


## The next session, in order

Take these in order and one at a time: each is a step with its own check, not one push (Ghost's way of working).

1. **Cold start** as below, then `git fetch origin wip-p10` (a fresh clone fetches only `main`: add
   `remote.origin.fetch '+refs/heads/wip-*:refs/remotes/origin/wip-*'`) and work on a branch from `wip-p10`.
2. **Ship `wip-p10` to `main`** without `neonrain/actors/` (unless Ghost has approved it): as the first ship did, a
   `wip-p10-ship` branch that removes `neonrain/actors/`, `test/test_actors_costbasis.py` and the `actors` entry of
   `docs/modules.json`, then `scripts/metrics.py --write`, the gate on its committed tree, and a squash onto `main`
   through `scripts/commit.sh` quoting the `precommit:` line (`main` is at 1 of 7 since the last tithe). Nothing else
   writes `main`: the sweep has never run.
3. **Finish the fetches** (each file in R2 by hash, `scripts/chain/r2.py get HASH DEST`; outputs outside the
   repository; a scratchpad does not outlive its session; a background run stops at two hours: rerun it, it resumes):
   - **Universe**: get the index (sha256 `cd62a2d0615c352ad8c3289a6e1cae939e44117853dbca56d600c8c9404404b1`) as
     `DIR/index.tsv`, then `scripts/chain/launches.py fetch --windows odd --out DIR --store` fetches the 37 missing
     odd windows (109 to 181), about an hour and 20,000 credits. The labelling pass needs every window's files local:
     `scripts/chain/label.py --from-r2 DIR/index.tsv` gets them.
   - **SOL/USD**: get the checkpoint (sha256 `98664bc204a16657f5aafb083948271904fbfd2b4d3710381382219c5c5ef42f`) as
     `FILE.ckpt` beside `FILE`, then `scripts/chain/quote_usd.py fetch --from 1778061615 --to 1794427435 --step 300
     --out FILE` resumes the other 30,930 points (about 15,000 credits; faster alone than beside another fetch);
     then `r2.py put FILE`.
   - **Holders' histories**: done (index sha256 `89ae06bcd2851cd802025c3a5f6a5efe515d1eaa3863fa98c2f4860ad5cee25d`).
4. **Close 10.1:** the labelling pass over all 183 windows with the whole quote series; NR-F-15 rewritten from
   provisional to final (the month table, the left-out launches' bias stated: they migrated in their creation second
   and are hot); `data/MANIFEST.md` rows for the universe's index, the quote series and the holders' index (seed,
   rule, hash); the `docs/ACCESS-ROUTES.md` section R-050 names; TODO 10.1 and 10.2 to `docs/DONE.md`.
5. **10.3** once Ghost approves `actors`: `unknown_basis_share` measured on the real data and stated (its Check).
6. **10.4, T-08**, as separate steps, by R-051 exactly: (a) the Precision in `docs/TOKENHARNESS.md` naming
   `LSS_holder_own`, `_capped`, `_all` (no golden moves); (b) the two models, `pooled_hazard` and `own_history`, as
   the rehearsal's (`test/test_tkh_traits.py`), on the real frames; (c) the run, its trials lines; (d) the criterion
   read on the line whose `trials_so_far` is 0, the expectation set against it in `docs/RESULTS.md`. A good result is
   distrusted first.
7. Then 10.5 (aggregate features, T-07), 10.6 (what a top looked like), 10.7 (the tithe pass).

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
1. **The nightly sweep cannot reach the repository**: attach Ghost-in-the-Kernel-Labs/Neon-Rain, with push access, to
   the environment of the scheduled task "Neon Rain nightly mutation sweep" (08:31 UTC). Until then it fails in 25
   seconds every night and phase 10's code goes unswept (J-106).
2. **Approve the `actors` module** (`docs/modules.json`'s entry on `wip-p10`, ROADMAP §3.6's line): it holds 10.3's
   cost basis, and five choices that are the coordinator's, not yours (`neonrain/actors/costbasis.py`'s docstring:
   pro-rata removal from known and unknown cost, oversold counted not refused, no proceeds on the oversold part,
   a transfer to a labelled address leaves the position, a swap before its transfer). It costs nothing to run. The
   ruling tier has not reviewed it; say if you want it to before T-08.
3. **R-049, R-050, R-051 and R-045 (b)'s amendment** were ruled by the ruling tier overnight under your delegation:
   the end labels and rugs (the insider set excludes wallets linked only by SOL funding, until phase 12), SOL's USD
   on chain (Binance's licence refused), T-08's kill criterion, the holder sample widened to every fourth window.
   Overrule any before T-08 runs.
4. **Delete the branches** `wip-p10-ship`, `wip-tkh`, `wip-p9close` and `probe-plain` on GitHub (the proxy refuses
   deletion).
5. **Credits:** about 330,000 of the free month's 1 million used (J-105), above R-045's 0.3 million estimate for the
   whole design (the widened holder run cost about 146,000, not 40,000). The rest is about 35,000. Nothing paid.
6. **Approve `pip install` if the classifier blocks it.**
7. **R-022 and R-030 still name models in their Decision text** (R-039 wants tiers): say "reword them by tier".
8. **After T-08 (not before):** whether to pay for other launches' price paths, about 4 to 5 million Helius credits
   (one $49 month), if the patience trait shows something (R-047, NR-F-13).

## Trials: questions settled by running something

T-01 and T-02 are answered (phases 1 and 3); T-03 to T-05 closed unrun with the equity direction (R-041). The token
trials are T-06 to T-14 (`docs/ROADMAP.md` §6). T-06 (no skill scores no skill over 100 seeds) holds on the synthetic
market (J-099); T-08's rehearsal recovers a planted patience trait and not a planted level trait from own-trade
information (NR-F-13, R-047).

## What to distrust

A number that looks like success. If a result surprises you by being good, distrust the harness before reporting
it, say so, and stop (`docs/GHOST-IN-THE-KERNEL.md`).
