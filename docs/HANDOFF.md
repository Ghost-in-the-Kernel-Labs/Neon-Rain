# Handoff: what to work on next, and what is waiting on whom

Read `CLAUDE.md` first, then this. `TODO.md` is the chain in order; `docs/DONE.md` is what is finished;
`docs/ROADMAP.md` (2026-11-12) is the plan. This file says what the next session should actually do, and what it
must not assume. A fresh coordinator starts here, not from the last conversation (R-039).

## Where the project stands (2026-11-15, after the session of 2026-11-14 evening)

The equity direction is closed (R-041): phases 0 to 3 are the frozen record. The project is the holder-behaviour
direction (`vision.md`, R-041 to R-047). Phases 8 and 9 are done (free routes, the measurement of one launch, R2
storage, the sampled universe; the token harness frozen at `harness_version` "1").

This session (Ghost busy elsewhere; he asked in chat for strong-tier workers in sequence and the ruling tier as advisor for questions,
so the ruling tier ruled under his delegation, every ruling overrulable by him):
- **On `main`, each squash gated:** `wip-p10` shipped without `actors` (131cfd8); 10.3's `neonrain/actors` with
  the advisor's four fixes and choice 3 overruled (R-052, 5428297); T-08's Precisions 11 and 12, `scripts/checks/t08*.py`
  and `scripts/t08.py` (R-053 and two amendments, 4c7d4ef); T-08's synthetic probe, seeds 3 to 12 run once under a rule
  fixed before it: passes at **power 4 of 10** (NR-F-16, 76e7307); 10.5's aggregate features in
  `neonrain/actors/aggregates.py`, T-07's expectation written first, R-054, Precision 13, `scripts/checks/t07*.py` and
  `scripts/t07.py` (bbcca7e); tithe pass 10 (7ab43ca, the count reset); T-07's calibration and synthetic probe (R-054's two
  amendments; passes its rule at **power 0 of 10 on the top, 5 of 10 on the bottom**, NR-F-17), with this handoff.
- **What the two probes mean before any real run:** on the synthetic market the real-frame path barely sees a planted
  trait, so a real "adds nothing" on T-08, or on T-07's top, goes to Ghost with its power beside it and closes nothing by
  itself (R-053, R-054 as amended). The real cells hold about 120 launches against the synthetic's 2, so these are the
  synthetic market's powers, not the real run's.
- **The data, in R2** (nothing in git): the universe whole, all 183 windows (index sha256
  `f7178e0d4b7bdcb1e0abe7318f80fbfb1277544173c43562f3d9e1f166caf8ab`); the holders' histories done (index
  `89ae06bcd2851cd802025c3a5f6a5efe515d1eaa3863fa98c2f4860ad5cee25d`); **SOL/USD stopped at 2026-08-15**
  (checkpoint `a87c96d08a81fce0b03f7f8da057a99b9edeb17853b3392a9eb9fdb5b10bca47`, about 29,200 of 54,553 points):
  **Helius answers "max usage reached"**, the free month's credits spent.

## The next session, in order

1. **Cold start** (below); work on a branch from `main` (the old `wip-p10*` branches are all shipped).
2. **The SOL/USD series**, once Ghost has credits (a reset or a paid month; `getTransactionsForAddress` is Helius's
   only): get the checkpoint above as `FILE.ckpt` beside `FILE`, then `scripts/chain/quote_usd.py fetch --from
   1778061615 --to 1794427435 --step 300 --out FILE` resumes; on 429 wait and rerun; then `r2.py put FILE`.
3. **Close 10.1:** the labelling pass (`scripts/chain/label.py --windows DIR --quote FILE --out DIR --from-r2
   INDEX.tsv`, the universe index above); NR-F-15 to final; `data/MANIFEST.md` rows (universe index, quote series,
   holders' index); the ACCESS-ROUTES section R-050 names; 10.1 and 10.2 to DONE.
4. **10.3's Check:** `unknown_basis_share` measured on the real data and stated.
5. **T-08's real run** (10.4 (b) to (d)): the real-data assembler (`real_inputs(...) -> scripts.checks.t08.Inputs`:
   a TokenMarket from the windows, the end labels and the quote series; the entries; the holders' trades strictly before
   each first buy here), then the run once by R-051 as R-053 amended it, every R-052 (C) check, the real trials file
   written once. Before believing a positive: the mutation sweep on `neonrain/actors` and `scripts/checks/t08*.py`.
6. **T-07's real run**, after the truncation test (it passes on synthetic seed 99) is also run on a real sample;
   then 10.6 (what a top looked like, the design slice only).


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

0. **The stop hook** is answered by R-046. Where it asks for Claude as author, R-041 holds.
1. **Helius credits** (cost, yours): the free month is spent ("max usage reached"). The SOL/USD series needs about
   25,000 more points (about 12,500 credits); everything from 10.1's close to T-08's and T-07's real runs waits on it.
   A reset date, or a paid month (R-047's later question, about 4 to 5 million credits for other launches' price paths,
   is still after T-08).
2. **The ruling tier's rulings of 2026-11-14, under your delegation; overrule any:** R-052 (`actors` approved, its
   five choices, choice 3 overruled; T-08's build rules), R-053 and its two amendments (T-08's power finding; the
   `LSD_holder_own` shuffle control; a null at low power is yours to close; the 80-launch floor dropped on the synthetic
   market), R-054 and its two amendments (the aggregates' home in `actors`; T-07's settings: ridge logistic on quintile
   indicators, momentum over one hour, theta 0.02, floors; the synthetic floor of 2; the calibration rule).
3. **Earlier rulings still overrulable before the real runs:** R-049, R-050, R-051 and R-045 (b)'s amendment.
4. **The nightly sweep cannot reach the repository** (J-106): attach the repository, with push access, to the
   scheduled task's environment. Phase 10's code (actors, t07, t08) is unswept; R-052 (C) 5 needs a sweep before a positive.
5. **Delete branches on GitHub** (the proxy refuses deletion): `wip-p10`, `wip-p10-ship`, `wip-p10-ship2`, `wip-p10b`
   to `wip-p10g`, `wip-tkh`, `wip-p9close`, `probe-plain`. `wip-p10` alone still differs from what shipped (its old
   `actors`, superseded by R-052's).
6. **A secret's fragment was printed** in this session's own terminal output (a line of a private key, likely
   `GCP_SA_KEY_JSON`), while listing environment variables' names; it went nowhere else. Rotate it if you want to be sure.
7. **Small, yours:** TKH-04 could point to Precision 3 (a pinned file); `docs/rules/tithe.md`'s "commit nothing" against
   a worker's committed pass; whether a review commit landing eighth carries `tithe:` (J-111); R-022 and R-030 still name
   models (R-039 wants tiers).
8. **After T-08 (not before):** whether to pay for other launches' price paths (R-047, NR-F-13).


## Trials: questions settled by running something

T-01 and T-02 are answered (phases 1 and 3); T-03 to T-05 closed unrun with the equity direction (R-041). The token
trials are T-06 to T-14 (`docs/ROADMAP.md` §6). T-06 (no skill scores no skill over 100 seeds) holds on the synthetic
market (J-099); T-08's rehearsal recovers a planted patience trait and not a planted level trait from own-trade
information (NR-F-13, R-047).

## What to distrust

A number that looks like success. If a result surprises you by being good, distrust the harness before reporting
it, say so, and stop (`docs/GHOST-IN-THE-KERNEL.md`).
