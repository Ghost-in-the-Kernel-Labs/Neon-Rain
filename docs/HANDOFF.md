# Handoff: what to work on next, and what is waiting on whom

Read `CLAUDE.md` first, then this. `TODO.md` is the chain in order; `docs/DONE.md` is what is finished;
`docs/ROADMAP.md` (2026-11-12) is the plan. This file says what the next session should actually do, and what it
must not assume. A fresh coordinator starts here, not from the last conversation (R-039).

## Where the project stands (2026-11-13, the overnight session)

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
- **Phase 10 begun overnight, 2026-11-13** (J-102; Ghost asleep, the ruling tier ruled under his delegation):
  `main` has `neonrain/chain/` (the sample's windows, R-045; the pump.fun extractor; the end labels and the rugs
  extract, R-049), `scripts/chain/` (the R2 store, the SOL/USD fetcher of R-050, the window fetcher, the labelling
  pass, the holders' histories) with their logic in `scripts/checks/`, and T-08's kill criterion in
  `docs/RESULTS.md` (R-051), written before any run. `wip-p10` also holds `neonrain/actors/` (cost basis by raw
  address, 10.3), which waits on Ghost (a new module).


## The next session, in order

1. **Cold start** as below; then `git fetch origin wip-p10` and branch from it (it is `main` plus the `actors` module
   and whatever the overnight session saved after its ship).
2. **Read what the nightly sweep left** (R-048 (c)); the sweep's first run was 2026-11-13 08:31 UTC.
3. **Finish the fetches** (outputs outside the repository, each file in R2 by hash, `scripts/chain/r2.py get HASH
   DEST`; J-103 and J-105 have the night's state). A scratchpad does not outlive its session, so each resume starts
   from its index in R2:
   - **Universe**: 146 of 183 windows stored (every even; odd through 107). Get the index (sha256
     `cd62a2d0615c352ad8c3289a6e1cae939e44117853dbca56d600c8c9404404b1`) as `DIR/index.tsv`, then
     `scripts/chain/launches.py fetch --windows odd --out DIR --store` fetches only the missing 37. A run longer than a
     tool's two-hour limit stops; rerun it.
   - **SOL/USD**: 23,623 of 54,553 points (to 2026-07-27). Get the checkpoint (sha256
     `98664bc204a16657f5aafb083948271904fbfd2b4d3710381382219c5c5ef42f`) as `FILE.ckpt`, then
     `scripts/chain/quote_usd.py fetch --from 1778061615 --to 1794427435 --step 300 --out FILE` resumes; then `r2.py
     put FILE`, a `data/MANIFEST.md` row (pool, grid, rule, rows, dropped, largest gap; R-050) and the
     `docs/ACCESS-ROUTES.md` section R-050 names.
   - **Holders' histories**: done, all 46 windows of R-045 (b) as amended (index sha256
     `89ae06bcd2851cd802025c3a5f6a5efe515d1eaa3863fa98c2f4860ad5cee25d`); 232 launches hold a scored uncapped wallet.
4. **10.1's Check:** the labelling pass (`scripts/chain/label.py`) over every window, its month table written as a
   finding in `docs/FINDINGS.md` (launched, kept, left out, dead, alive, rugged 0 by construction, rugs by kind, no
   price), with the bias of the left-out launches stated (they migrated in their creation second, and are hot), and
   `data/MANIFEST.md`'s rows (the universe's index, the quote series) with their hashes.
5. **The nightly sweep's work** (it fired 2026-11-13 08:31 on `main`, which then held phase 10's first ship): merge
   `main` into `wip-p10` before the next ship; `wip-p10` holds the night's later commits (the streaming extractor,
   the retries, J-103 to J-105, NR-F-15, R-045 (b)'s amendment), gated together at the next ship.
6. **10.3's Check** (unknown basis measured on real data) once Ghost approves `actors`; then **10.4, T-08**, by
   R-051 exactly, and the Precision in `docs/TOKENHARNESS.md` that names its three metrics, before the run.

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
5. **Approve the `actors` module** (`docs/modules.json`'s entry on `wip-p10`, ROADMAP §3.6's line): it holds 10.3's
   cost basis and its five choices (in J-102's branch, `neonrain/actors/costbasis.py`'s docstring).
6. **R-049 to R-051** were ruled by the ruling tier overnight under your delegation: the end labels and rugs, SOL's
   USD on chain (Binance's licence refused), T-08's kill criterion. Overrule any of them before T-08 runs.
7. **Delete `wip-p10-ship`** on GitHub (shipped as `71f7773`).
8. **Credits:** the night used about 330,000 Helius credits of the free month's 1 million (J-105), above R-045's
   0.3 million estimate for the whole design: the widened holder run cost about 146,000, not the 40,000 estimated.
   The rest (37 universe windows, the quote series) is about 30,000 more. Nothing paid was used.


## Trials: questions settled by running something

T-01 and T-02 are answered (phases 1 and 3); T-03 to T-05 closed unrun with the equity direction (R-041). The token
trials are T-06 to T-14 (`docs/ROADMAP.md` §6). T-06 (no skill scores no skill over 100 seeds) holds on the synthetic
market (J-099); T-08's rehearsal recovers a planted patience trait and not a planted level trait from own-trade
information (NR-F-13, R-047).

## What to distrust

A number that looks like success. If a result surprises you by being good, distrust the harness before reporting
it, say so, and stop (`docs/GHOST-IN-THE-KERNEL.md`).
