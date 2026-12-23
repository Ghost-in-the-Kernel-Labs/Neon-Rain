# Handoff: what to work on next, and what is waiting on whom

Read `CLAUDE.md` first, then this. `TODO.md` is the chain in order; `docs/DONE.md` is what is finished;
`docs/ROADMAP.md` (2026-11-12) is the plan. This file says what the next session should actually do, and what it
must not assume. A fresh coordinator starts here, not from the last conversation (R-039).

## Newest first: 2026-12-22

**T-08 has run, once: "weak"** (RESULTS "T-08", "The run"; J-172). It is not run again. Step 3 below is done, and so
is the histories fetch (whole 2026-12-18, index `9b6e8abf…` in R2). Next is Ghost's answer ("For Ghost" 2). No
detached run is going. **T-07 has run, once (J-179): the
top "adds nothing" at power 0 of 10, the bottom "adds something" by a hair and distrusted** (RESULTS "T-07", "The run";
NR-F-24: three cells in four are a price that does not move for a day). 10.6 has run too (NR-F-25). Neither is run again.
**T-15 has run, once (J-182): the turn top "adds something"**, a candidate only; the turn bottom nothing, without power. Next is
T-16, its confirmation on unseen launches: the rule, the cost and the code are written (R-067, TODO 10.9 (3), J-184; `scripts/t16.py`); its launches are fetched (J-185), priced and labelled, and the dry assembly refuses nothing (J-186); **it has run, once (J-187): confirmed**, S 0.048 on 1,099 new launches: an exit warning, not the peak (NR-F-27). What to build on it is Ghost's. Open and free: fast tests for
`scripts/checks/t07_probe.py` (275 unexplained mutants, J-178), and the navigation log's review, overdue. The branch
`wip-t08-run` passed `scripts/precommit.sh` on 2026-12-22; `main` has none of it yet.

## Where the project stands (2026-11-16, after the session of 2026-11-15 and 16)

The equity direction is closed (R-041): phases 0 to 3 are the frozen record. The project is the holder-behaviour
direction (`vision.md`, R-041 to R-047). Phases 8 and 9 are done (free routes, the measurement of one launch, R2
storage, the sampled universe; the token harness frozen at `harness_version` "1").

This session (Ghost busy elsewhere, as before: strong-tier workers in sequence, the ruling tier as advisor under his
delegation, every ruling overrulable by him). **On `main` since 386bb20**, each squash gated:
- **SOL/USD by Solana's public RPC** (R-050 amended, Ghost 2026-11-15: "Yes, go ahead"; 45d68b5, J-117): `quote_usd.py
  fetch --route public`, R-050's rule unchanged; on 2026-07-15 it matched Helius's checkpoint on **288 of 288 rows**.
  Helius stays the default route; its free month is spent.
- **Avalanche first, then Ethereum** (R-055, Ghost 2026-11-15; 2608b3d, J-118): the C-Chain's launchpad
  (`0x8315f1eb…`), its routes and an AVAX/USD quote measured (NR-F-18), the plan in ROADMAP §6, ACCESS-ROUTES §8.
  **R-056** (the ruling tier, J-119): the extractor built and the census fetched now, not after T-08; no trial, model or
  harness score on Avalanche frames before T-08's criterion line on Solana is written; the census universe (every
  create inside Solana's bounds, read to 7 days); the V4 pool's liquidity read, not assumed. Then the offline EVM and
  launchpad decoders (7607115), the pilot of 1,913 public requests with every R-056 check passing after two decoder
  fixes (NR-F-19, 418b973, J-120), and the bulk-fetch code: the shared limiter, the quote, the census and its frames,
  holders' histories (2c113b9, J-121).
- **10.3 done** (bb53e77, J-122): the unknown-basis share on the real universe (NR-F-20); T-08's real-data assembler and
  `scripts/t08.py real` (refuses without labels and a whole series; no run).
- **R-057** (the ruling tier, e6aa600, J-123, J-124): the address minted a launch's supply beside the curve is labelled
  **`contract`** by a structural rule (`neonrain/chain/labels.py`; it catches exactly one address, on 1,166 launches),
  its entries left out of T-08 (`labelled_address`, 290); the run's settings pinned (Precision 11); exactly five
  manifest keys under `--run` (`universe_index`, `histories_index`, `quote_usd`, `launches_labelled`,
  `address_labels`) with the window-hash checks; the uncapped median corrected from 7 to 20 by dated amendments.
- **R-057 (5)'s mutation sweep passes** (2cb7c88, fa2e191; J-125 to J-127): scope `neonrain.actors.*`,
  `scripts.checks.t08*` and `neonrain/chain/labels.py`: **3,356 mutants, 3,299 killed, 57 explained
  (`docs/MUTATION.md`), 0 open**. On the way: the histories' unstable sort fixed (a total order, `PLACE_TIES`), the
  slow test's pins unmoved; the stats run's failing case deselected in `scripts/mutation_sweep.sh`. Any later change to
  those files re-runs their mutants before `--run`.

**The data, in R2** (nothing in git; bucket `neon-rain-chain`, by SHA-256, `scripts/chain/r2.py put FILE` / `get HASH
DEST`, the proxy injects Cloudflare's token): the Solana universe, all 183 windows (index
`f7178e0d4b7bdcb1e0abe7318f80fbfb1277544173c43562f3d9e1f166caf8ab`); the holders' histories (index
`89ae06bcd2851cd802025c3a5f6a5efe515d1eaa3863fa98c2f4860ad5cee25d`); the SOL/USD checkpoint as Helius left it at
2026-08-15 (`a87c96d08a81fce0b03f7f8da057a99b9edeb17853b3392a9eb9fdb5b10bca47`, about 29,200 of 54,553 points).
Snapshots taken at about 06:40 UTC on 2026-11-16 (whole lines only; a restart resumes from them): SOL/USD checkpoint, 33,165 points (`f88db6d3339ff2c9e78ac2a23aa0ee3466df87dd5ed3fc7a02e8d349e5697701`); the AVAX/USD checkpoint, 3,253 points (`b18755c1bb76443586af8ff65a9db09e2ae3abeb47761727280ac8f4a0f5f387`); the census's `creates.jsonl`, 617 creates (`ef5b44438c65a21d8397103edc4d530b0a92e0d295218b9206d43ab1377870ba`) and `launches.jsonl`, 573 launches (`f44a68a9d01577cfb181ded520598f97040546581c59c07b1fcfc1c7b491efeb`). These are restart copies, not the manifest's objects of record. Working copies are under `/home/user/nr-data` (outside the repository, never in
git).

**Detached runs still going** (started with `setsid`, parent 1; each a shell loop that reruns its command 60 s after
a failure, and each command resumes from its own checkpoint). **The container is temporary:** what is under
`/home/user/nr-data`, the run scripts included, is lost with it, so each run's command is written out here.
- **SOL/USD, public route:** `/home/user/nr-data/quote/run-public.sh` loops `cd /home/user/neon-rain;
  .venv/bin/python scripts/chain/quote_usd.py fetch --from 1778061615 --to 1794427435 --step 300 --out
  /home/user/nr-data/quote/solusd.parquet --route public >> /home/user/nr-data/quote/public-run.log 2>&1` until it
  exits 0, then appends `DONE <date>` to the log. Checkpoint `solusd.parquet.ckpt` beside it, one line a grid point:
  33,129 of 54,553 at 2026-11-16 06:26 UTC. About 485 points an hour, about 50 hours in all, so whole around
  2026-11-18. The public RPC sometimes answers 413 "You have used your data allowance" (or -32019, "long-term
  storage"); the fetcher backs off and carries on. If the container was replaced: `r2.py get` the newest checkpoint hash above to
  `/home/user/nr-data/quote/solusd.parquet.ckpt` and rerun the loop (it re-reads the points since 2026-08-15). A
  session that finds it running can `r2.py put` a copy of the checkpoint so a restart loses less.
- **Avalanche:** `/home/user/nr-data/avax/runs/census.sh` (log `census.log` beside it) runs, each step until it exits
  0: `scripts/chain/avax_census.py fetch --out /home/user/nr-data/avax/census` (558 of 617 creates read at 06:26 UTC;
  `launches.jsonl` resumes), `CENSUS FETCH DONE`; then `avax_census.py frames --out … --store` (uploads each batch to
  R2, `batch<TAB>file<TAB>sha256` lines in `census/index.tsv`, a stored batch skipped), `FRAMES DONE`; then
  `avax_histories.py count --census …` (R-056's rule from the holders' count) and `fetch --census … --out
  /home/user/nr-data/avax/histories --rule all`, falling back to `--rule sampled` when refused over about 40,000
  requests, `HISTORIES DONE rule=…`. Beside it `quote.sh` (log `quote.log`): `scripts/chain/avax_quote.py fetch --out
  /home/user/nr-data/avax/quote/avax_usd.parquet`, `QUOTE DONE` (whole 2026-12-07 08:47 UTC, J-170). Every
  Avalanche request goes through R-056's one limiter (lock files in `/home/user/nr-data/avax`). Nothing of Avalanche is
  in R2 until `frames --store`, so a replaced container restarts the census from nothing.
- **Checking:** `ps -eo pid,etime,args | grep -E 'quote_usd|avax_'`; `wc -l` of each checkpoint; `tail` of each log for
  its DONE line. A loop alive with a checkpoint unchanged for half an hour is wedged, not slow: the same error each
  minute in the log is one window failing for good (J-137: version-1 transactions); a 413 alone passes. Restart a run only when `ps` shows it gone: `setsid nohup SCRIPT >/dev/null 2>&1 &` (two copies would
  share a checkpoint). Do not start another fetch beside them: the limits are per host.

## The next session, in order

1. **Cold start** (below); work on a branch from `main` (every `wip-*` branch is shipped).
2. **Check the detached runs** (above); keep the session open while they run, or record where they stopped. **A container
   restart or an idle session stops them** (seen twice on 2026-11-16; the disk survived both times). **SOL/USD is whole**
   (2026-11-18 04:26 UTC, `DONE` in `alchemy-run.log` and `public-run.log`): `run-public.sh` is retired, and the series'
   end was fetched by `/home/user/nr-data/quote/run-alchemy.sh` (`quote_usd.py fetch ... --route alchemy`, R-050's
   2026-11-19 amendment; J-159, J-160), which is not to be restarted. In R2, extended past the grid's
   end by R-050's amendment of 2026-11-18 (J-164): `solusd.parquet`
   `c8bd693434a81743a0c331d55a09e14ef047032e64a2a5f63862a73bbb530911` (31,071 rows, 54,555 points, 46 dropped, largest
   gap 14,100 s, last row 1794427817) and its checkpoint `f5ec944bea2383837355632c0f141b3d9be26ecb8066e2a15f78bcd3e7aa05cb`;
   the grid's own series `7b5c7a40…` and checkpoint `b5ef44a8…` are superseded.
   **AVAX/USD is still fetching** (`.../avax/runs/quote.sh`, resumes from its checkpoint; restart it only when `ps`
   shows it gone). Newest AVAX/USD R2 restart copy (2026-11-17 21:27 UTC): 29,689 of 54,722 points
   (`0c8b328f1b1fec9cfc13ce3803c84ac0e8d903ab83b928f0aa106d8dced7ee09`). The census, frames and histories are whole
   and in R2 (manifest rows).
3. **T-08 on Solana.** Done 2026-11-18 (J-163): the labelling pass (`scripts/chain/label.py ... --from-r2
   universe_index.tsv`, exit 0; outputs in R2, `launches_labelled.parquet`
   `e9393fad62366d1dcafd8acbce0b3b02f01257390a954835ed60d76ea8b8966a`); `data/MANIFEST.md`'s `solana-quote-usd` and
   `solana-labels` rows; NR-F-15 final; ACCESS-ROUTES §7's Alchemy route; 10.1 and 10.2 closed (DONE). **The dry
   assembly refused** on the series' end; the ruling tier ruled (J-164; R-050's and R-052's amendments of 2026-11-18):
   the series was extended by 2 grid points to a kept row (`solusd.parquet`
   `c8bd693434a81743a0c331d55a09e14ef047032e64a2a5f63862a73bbb530911`, checkpoint `f5ec944b…`, both in R2), the pass
   rerun into `/home/user/nr-data/sol/labels2` (4,664 priced; `launches_labelled.parquet`
   `a8f76a59c96367142fa1408a54526d08200abbc2b88bb2b70adc469f59e5e61c`), and the dry assembly exits 0 (uncapped median
   of record 20.0). Condition 2: the scoped sweep of `scripts.checks.t08*` re-run and passed (2,545 mutants, 2,500
   killed, 45 explained, J-164; the nightly `mutation_sweep.sh` needs two more deselects, TODO 10.4 step 8). Then **`t08.py real --run` once** (the coordinator), with the five manifest keys (R-057 (4); their values
   in J-164), on a commit that differs from the swept commit in documents only. A real "adds nothing" or "weak" goes to Ghost with its power beside it (R-053).
   **The run stopped 2026-11-18** before writing (TKH-04: incomplete transfers, NR-F-22); the ruling tier ruled option A
   (R-057's amendment of 2026-11-18, J-165): such a launch is left out whole, 19 launches and 52 entries, uncapped scored
   launches 228; the dry assembly builds every kept ledger with no refusal and gives the phantom bound (RESULTS "T-08").
   The scoped sweep passed on the new code (2,957 mutants, 2,908 killed, 49 explained; J-165); then `--run` once (the coordinator), on a commit that differs from 9b79eb7's code in documents only. The 45-launch count beside
   R-051's 80 floor (RESULTS' note of 2026-11-18) is for the coordinator to weigh before `--run`.
   **Widened before the run (the ruling tier, 2026-11-18; J-166, J-167; branch `wip-widen`):** every window is a holder
   window (R-045 as amended), `LSS_holder_own_moved` is Precision 14. **The fetch of the other 137 windows is blocked:**
   Helius answers 429 "max usage reached" (0 windows added). **Later (J-168, J-169):** the fetch resumed wallet by wallet (141 index lines, 397 wallets of the window in progress kept by 2026-12-07 21:45), then stopped again: from 2026-12-07 22:45 every history call is answered 429 (`getSlot` answers); the Alchemy route (`--route alchemy`) waits on Ghost's word about the key. To resume when it answers: in `/home/user/nr-data/sol/histories`
   `index.tsv` (a copy of `histories_index.tsv`, the 46 windows) must be there, then `setsid nohup
   /home/user/nr-data/sol/histories_fetch.sh >> /home/user/nr-data/sol/histories_fetch.log 2>&1 &` (it runs `cd
   /home/user/nr-widen; .venv/bin/python scripts/chain/histories.py fetch --universe /home/user/nr-data/sol/windows
   --windows holder --out /home/user/nr-data/sol/histories --store`; a rerun skips the stored windows). Then the new
   index copied to `histories_index.tsv`, its MANIFEST row, the dry assembly (TODO 10.4 step 9), the sweep, `--run`.
4. **Avalanche (filler, never ahead of 3; R-058 and its three amendments): waiting on the ruling tier.** AVAX/USD
   was whole 2026-12-07 and in R2; the labelling pass ran once (exit 0) and the scored rows were counted (J-170,
   NR-F-21's amendment of 2026-12-07, the `avalanche-quote-usd` and `avalanche-labels` manifest rows): uncapped
   launches lower 190, upper 278, both at or over 80, so by R-058's third amendment (item 5) the count is the ruling
   tier's (no fetch ordered). Nothing more to do on Avalanche until it rules. The per-group cell floor is built only
   if the ruling needs it.
5. **T-07's real run on Solana**, after the truncation test is also run on a real sample; then 10.6 (what a top looked
   like, the design slice only).
6. **The front end (Ghost's order; R-059 and its two amendments; TODO "Later: the front end"):** slices (i) to (v)
   are shipped (J-138 to J-145): `.venv/bin/python scripts/frontend.py --data /home/user/nr-data` serves
   `http://127.0.0.1:8765/` (a session that finds it gone restarts it the same way, detached). Avalanche's live fetch
   is on; Solana's is built and off. **After 3's SOL/USD is whole, in order:** run `.venv/bin/python
   scripts/frontend_check.py --solana MINT --data /home/user/nr-data --scratch DIR` once on a small universe launch
   older than 7 days (DIR outside the repository and the data folder); "identical" lets the server be restarted with
   `--live-solana`, any difference goes to the ruling tier; then Solana's names, counted first (over 10,000 requests
   goes to the ruling tier). Slice (vi), the prediction, waits for phase 15.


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
   (`mainnet.helius-rpc.com`; `getTransactionsForAddress`, 10 credits per 100 transactions, rounded up on each request; the free month is spent);
   Avalanche's public RPC and its Data API, history included, no key; Ethereum's public RPC for recent blocks only
   (history needs BigQuery or a token, NR-F-14); the Cloudflare API, its token injected (R2). `GCP_SA_KEY_JSON` was
   added as an environment variable on 2026-11-12, after this session began: test it with a free BigQuery dry run.
3. **`pip install` may be refused by the session's policy classifier** (J-004): say so and ask Ghost.
4. **Four cores.** A gate and a worker's tests at once slow both; the gate's minutes are measured on a quiet
   machine.

## For Ghost: waiting on you

None of these blocks the next session's work.

0. **The stop hook** is answered by R-046. Where it asks for Claude as author, R-041 holds.
1. **The ruling tier's rulings of 2026-11-14 and 16, under your delegation; overrule any:** R-052 (`actors`, choice 3
   overruled; T-08's build rules), R-053 and its two amendments (T-08's power finding, the shuffle control, the
   floors), R-054 and its two amendments (T-07's settings, floors and calibration rule); R-056 (Avalanche's timing, universe, liquidity
   and order of work); R-057 (the `contract` label, the corrected median, the run's settings, the manifest, the sweep).
   Earlier rulings still overrulable before the real runs: R-049, R-050 (and its amendment), R-051, R-045 (b)'s
   amendment.
2. **T-08 read "weak" on 2026-12-22 (J-172): yours to decide.** The second probe has run (power 7 of 10, NR-F-23) and the
   holder windows are all in. Open: the refetch by token-account histories, which would settle the never-movers. The rule it falls under, **any real null at low power** (R-053, R-057): a real "adds nothing" or "weak" on T-08 (power 4 of 10 on the
   synthetic market) or on T-07's top (power 0 of 10) closes nothing by itself; it comes to you with its power, and
   R-057 (2)'s second probe and widening the holder windows as the remedies on offer.
   **2a. T-07's top and what the targets measure (2026-12-22, J-179).** The top's "adds nothing" has power 0 of 10 and is
   yours. Before more is built on `y_top` and `y_bot`:
   **T-15** (R-066, RESULTS "T-15", J-180), run once (J-182): the turn top is a candidate; **its confirmation, T-16, has run once and is confirmed (J-187, NR-F-27); what to build on it waits on your word** (R-067).
3. **The nightly sweep cannot reach the repository** (J-106): attach the repository, with push access, to the
   scheduled task's environment. R-057 (5)'s scope was swept in-session instead (J-125 to J-127).
4. **Avalanche's direction** (R-056's For Ghost): the launchpad market is nearly gone (about 1.6 launches a day now,
   against about 570 a day in the 2025 boom), so the census proves the adapter but cannot carry a trial's conclusion
   alone: whether Avalanche's universe widens beyond launchpad launches, or Ethereum moves up, is your call. The 2025
   boom sample (R-056 (2) (B)) is deferred as the replication set; order it now or rule it out.
5. **The Avalanche Data API's terms of use were not found** (404): it is used unauthenticated under its documented
   limits for research; a commercial feed would need them read first (R-043 (a)).
6. **Delete branches on GitHub** (the proxy refuses deletion), all shipped or superseded: `wip-p10`, `wip-p10-ship`,
   `wip-p10-ship2`, `wip-p10b` to `wip-p10h`, `wip-p11a` to `wip-p11i`, `wip-tkh`, `wip-p9close`, `probe-plain`.
   `wip-p10` alone still differs from what shipped (its old `actors`, superseded by R-052's).
7. **A secret's fragment was printed** in an earlier session's own terminal output (a line of a private key, likely
   `GCP_SA_KEY_JSON`), while listing environment variables' names; it went nowhere else. Rotate it if you want to be sure.
8. **Small, yours:** TKH-04 could point to Precision 3 (a pinned file); `docs/rules/tithe.md`'s "commit nothing" against
   a worker's committed pass; whether a review commit landing eighth carries `tithe:` (J-111); R-022 and R-030 still name
   models (R-039 wants tiers).
9. **After T-08 (not before):** whether to pay for other launches' price paths (R-047, NR-F-13); Helius's credits are
   no longer needed for SOL/USD (the public route).
10. **The front end's three questions** (R-059's first amendment, none blocks): whether to pay for a Solana RPC so busy
   launches (10,000 to 26,000 trades) are fetched whole, not their first 2,000 requests; whether tokens outside the two
   launchpads get a decoder (the same direction question as 4); whether the page is for you alone (if not, the hosts'
   terms of use are read first, 5, and it stays bound to 127.0.0.1 until then).
11. **The interview demo and LAMBO** (R-059's third and fourth amendments, J-147 to J-150): the heatmap (slice (vii))
   runs on every launch on disk; LAMBO (`0x6f43ff77…429b`, an Arena launch of 2025-06-07) could not be counted: the
   public Avalanche RPC refused about 20% of its requests even with the AVAX/USD fetch paused (22:58 to 22:59 UTC,
   2026-11-17, the one pause the ruling allowed). A paid Avalanche RPC would fetch it (its first 7 days only); a
   second pause, or a whole-life route past 7 days, is yours.
12. **Helius's credits for T-08's widened fetch (J-167):** closed; the fetch ended 2026-12-18 on the free plan (J-171).

## Trials: questions settled by running something

T-01 and T-02 are answered (phases 1 and 3); T-03 to T-05 closed unrun with the equity direction (R-041). The token
trials are T-06 to T-14 (`docs/ROADMAP.md` §6). T-06 (no skill scores no skill over 100 seeds) holds on the synthetic
market (J-099); T-08's rehearsal recovers a planted patience trait and not a planted level trait from own-trade
information (NR-F-13, R-047).

## What to distrust

A number that looks like success. If a result surprises you by being good, distrust the harness before reporting
it, say so, and stop (`docs/GHOST-IN-THE-KERNEL.md`).
