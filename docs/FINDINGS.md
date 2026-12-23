# Findings: what the data carries, what the harness caught, what did not work

Numbered NR-F-01 onward; a number is never reused. (The `F-01` to `F-08` of `docs/ROADMAP.md` §1 are another series: facts the plan stands on, from the literature or measured before the build; these NR-F entries are what this project's own data and harness showed.) Each is written **before** any result that
depends on it is reported (P-03), and every row of `docs/RESULTS.md` cites the findings it carries.

| Id | Finding | Evidence | Qualifies |
| --- | --- | --- | --- |
| NR-F-01 | Reachability from the workspace (ROADMAP 0.3), measured 2026-10-22: see the table below. Every market-data and news host is refused from the shell; only GitHub (git and read-only REST) and PyPI are open. GitHub Releases, Git LFS uploads and REST writes are refused for this session type. Plain git blobs push. Changed 2026-10-24: Ghost allowed `data.nasdaq.com` and its S3 download host (J-042). | `scripts/probe/reachability.py`, J-004 | every fetch script; R-010 |
| NR-F-02 | HAR-02 drops a cell whose ticker has no price at *t+h*, and a ticker delisted inside the window has none: the windows in which names fall to delisting, the worst returns there are, are dropped from every label. The labels carry survivorship bias even on an honest universe, and the bias grows with the horizon (more windows cross a delisting at 63 days than at 3). The usual remedy takes the delisting price as the value at *t+h* (a delisting return). **Resolved 2026-10-23 by Ghost (J-024): the delisting price is the end value; `targets.py` builds it and counts `delisting_ends`.** Before that: the contract's author was to decide (J-014); until then `dropped_missing` at each horizon is reported beside every number, and 1.6's survivorship test must be read with it. The same hole would have leaked into the portfolio: scored on labelled rows only, it never held a name that delists in its hold (J-018); HAR-07 now scores the portfolio on every universe row, and `test/test_mirror.py` shows both. | `neonrain/targets.py`, `test/test_targets.py` (the delisted market), J-014 | HAR-02, 1.6, every result |
| NR-F-03 | WIKI has survivorship bias before 2014-04: not one of its 3,196 sample tickers has a last date before 2014-04-01, so for 1998 to 2013 every name that left the market before then is missing, and the share leaving is 0% a year against the few percent the market loses. From 2014-04 the loss is 3.2% (2014, nine months), 6.4%, 7.5% and 8.4% a year; 739 tickers (23%) have their last row inside the sample, all of them after 2014-03 (37 of them have rows again after 2017-12-29, so 702 are gone from the whole export). A universe built from it is the 2014 survivors looked at backwards, and a result for 1998 to 2013 carries that. | `scripts/probe/wiki_findings.py`, NR-F-03 below | NR-F-02 (no delisting end exists before 2014), every result on the sample |
| NR-F-04 | The feed stops adding names: first rows (tickers whose first date is in the year) run from 49 to 160 a year in 1999 to 2013, then 80, 12, 11 and 10 in 2014 to 2017. From 2014 the universe can only shrink, 2,872 tickers trading in 2016-01 to 2,473 in 2017-12, and a recent IPO is never in it. | `scripts/probe/wiki_findings.py`, NR-F-04 below | 2.1 membership, every result on 2014 onward |
| NR-F-05 | Ticker reuse is rare and cannot be told from a crash by price alone. A gap of 180 days or more inside one ticker's dates: 15 tickers (9 of them 365 days or more; the adjusted close moved 2x or more across the gap for 7). A one-row adjusted-close jump of 4x or more with no gap: 168 events in 90 tickers, which is mostly crashes and unrecorded splits. Candidates for inspection, either test: 98 of 3,196 tickers (3%). None is merged or split here, and none is dropped: the 2.2 loader keeps every row of every ticker as the export gives it, a reused ticker one ticker, so a return across a gap is still a return (and a candidate); the unit test shows a gapped ticker kept whole. | `scripts/probe/wiki_findings.py`, NR-F-05 below | 2.1 membership; 2.2 returns across a gap |
| NR-F-06 | WIKI does not mark a delisting. The fourteen columns hold no flag, and no row exists after a ticker's last date. The last row of a ticker that leaves is only a little unusual: zero volume 2.6% (all rows 1.3%), the close equal to the day before 17.6% (4.3%), a close under 1 dollar 10.4% (1.6%). A last row says neither why a name left (merger, bankruptcy, a move) nor whether the feed merely stopped covering it. | `scripts/probe/wiki_findings.py`, NR-F-06 below | NR-F-02: the delisting price is the last close, which may not be a price anyone could trade at |
| NR-F-07 | The feed decays at its end, but not in the ticker count. Corporate actions stop first: the first session with no rows at all is 2017-11-08, dividends are missing on 8 of the 14 sessions of 2017-11-10 to 2017-11-30 and then end after 2017-12-05, splits end after 2017-11-28, and nothing is recorded in 2018-01 or 2018-02 (a burst of 59 dividend rows and 2 splits on 2018-03-01 to 07 follows). The adjusted columns after about 2017-11-07 do not carry the actions of those weeks. The ticker count falls steadily, 2,872 (2016-01) to 2,473 (2017-12), 2,444 (2018-02), with no cliff. 2017-12-29 is not the right last date; 2017-11-07 was proposed (below). **Resolved 2026-10-24 by Ghost (R-026): the sample ends 2017-11-07, the proposed date.** | `scripts/probe/wiki_findings.py`, NR-F-07 below | TODO phase 2 (the sample's end), 2.2 |
| NR-F-08 | WIKI and the calendar disagree in two ways inside the sample: 120 WIKI dates are no session of the calendar (all weekdays, none a weekend; 165 rows on them, at most 9 rows on one date, usually 1), and 1 session has no rows at all (2017-11-08). **Decided in 2.2:** the frame holds only session dates, because `check_market` refuses a price row off the calendar; the 165 rows on the 120 dates (24 tickers, none a weekend) are left out of it and handed back in `Loaded.off_calendar`, counted by `scripts/probe/wiki_prices.py`. On the sample ending 2017-11-07 no session has no rows (2017-11-08 is outside it), and `Loaded.empty_sessions` reports any that would be. | `scripts/probe/wiki_findings.py`, NR-F-08 below | 2.2 |
| NR-F-09 | A survivor-only sample flatters a price-pattern strategy by a small amount that has a sign: on the synthetic market (160 tickers, 1,200 sessions, 21% of names delisted, no reversal or momentum planted) taking the delisted names out makes **short-term reversal** look better (long-short Sharpe at 10 bps +0.12 to +0.22, DSR +0.01 to +0.04, IC +0.001 to +0.007), **momentum** look worse (Sharpe -0.11 to -0.14, DSR -0.02 to -0.03, IC -0.004 to -0.023) and a **random** score look the same (every difference inside its seed spread). No scorer here has an edge, so every such difference is bias. It is a fraction of one annualized Sharpe unit, smaller than the cost drag at 3 and 5 days, and measured on synthetic delistings only. Table and reading below. | `scripts/probe/survivorship.py`, `test/test_survivorship_probe.py`, NR-F-09 below | R-026 (b) and (c); NR-F-02, NR-F-03; every result on WIKI before 2014-04-01 |
| NR-F-10 | The zero baseline's portfolio is the tie-break's book, not a null. A constant score ties at every cell, HAR-07 breaks ties by ticker, so the portfolio trades an alphabetical book; its 0 bps Sharpe (about -0.07) is noise, and its after-cost Sharpe is the harness's turnover floor, about 1/h in scale (10 bps, survivor-only / from 2014: h3 -3.32 / -3.71, h5 -2.02 / -2.09, h21 -0.53 / -0.59, h63 -0.20 / -0.36). Reported as the harness computes it (Fable, 2026-10-28). Possible harness v2, not done now, for Ghost: a date whose scores are all equal opens no sleeve. | `harness/trials.tsv` (the zero baseline's lines), `neonrain/baselines/zero.py`, NR-F-10 below | 3.1 (a); the cost floor every later baseline and the network is read against |
| NR-F-11 | The baselines' edge is not concentrated at short horizons, against ROADMAP 3.3's expectation (written before any run: near chance at three months, a small edge at short horizons). The tree's accuracy (0.504 to 0.510) and IC (+0.014 to +0.032) are positive at every horizon in both periods, and its IC at 63 days (+0.022 survivor-only / +0.027 from 2014, not marked *fits names*) is no smaller than at 3 days (+0.032 / +0.025). The signals' edge depends on the period instead: reversal's IC is +0.009 to +0.013 survivor-only and -0.009 to -0.025 from 2014; momentum's +0.014 to -0.002 and -0.019 to +0.009. The costs half held: at 3 and 5 days every baseline's mean Sharpe at 10 bps is negative in both periods. The means that stay positive at 10 bps are at 21 and 63 days, the end where near-chance was expected, and all but one carry *fits names*; the largest DSR mean is 0.122 (tree, 5 days, survivor-only) against 0.95. Read no baseline as evidence of an edge, and read the network against the tree, whose 3-month IC is not zero. The two periods also differ in years, not only in survivorship, so their gap is not NR-F-09's bias alone. | `docs/RESULTS.md` (baselines), `harness/goldens/baseline_tree.json`, `baseline_momentum.json`, `baseline_reversal.json`, `harness/trials.tsv`, ROADMAP 3.3 | 3.3's expectation; phase 4 (the network's bar is the tree); every reading of a baseline |
| NR-F-12 | One Solana launch's history, measured 2026-11-12 (TODO 8.2): both routes answer from a session (Helius with its key injected by the proxy; the public RPC). pump.fun launches about 45,000 tokens a day (43,000 to 55,000) and about 3% migrate to a pool. A dead launch fetched whole (`GXDjkqEe…pump`, 28 days old): 1,910 transactions, 74% of them failed on chain (sniper bots), 52 buys and 56 sells by 49 wallets, 14.2 kB a transaction as parsed JSON (1.06 kB gzipped), 421 s at 4.5 requests a second. Twelve random launches: median 504 signatures, mean 860, max 4,105; migrated ones 2,600 to over 40,000. `blockTime` was present on every transaction. A transaction of version 1 needs `maxSupportedTransactionVersion` 1. So the universe cannot be fetched whole on a free tier (six months is about 8 million launches and 11 billion transactions): it is sampled by creation window, the dead included; failed transactions are skipped from their signature rows; and only extracts (swaps, transfers) are stored, never parsed JSON. | the probe's RESULT.md (scratchpad; its scripts become `scripts/probe/` with 10.2), J-096 | 8.3, 10.1, 10.2, every token result |
| NR-F-13 | T-08 as designed can miss a real stable trait (the synthetic market's rehearsal, 2026-11-12, before any real run). A trait of *where* an actor sells (its sell point, an exit multiple) barely shows in an unconditional "sells within *H*" event: on the first synthetic market even an oracle given each actor's planted sell point improved the holder log score by 0.00 to 0.03, inside its group dispersion. It shows only through path conditioning, and R-045(b) weakens that: past exits are known at the wallet's own trade prices only, so the multiple a past position reached without selling is unknown (the censoring TKH-26 item 5 shows biases the estimate). Holder rows in a launch's dead phase, where the pooled rate is near 0, dilute an average log score. So: a null T-08 closes time-expressed traits (patience) only, unless the rehearsal recovers a planted level trait under R-045(b)'s own-trade-only information (TKH-26 item 7b); and T-08's kill criterion scores the stratum where the pooled probability is not degenerate. If 7b fails, R-045(b) needs past launches' price paths: a fetch-budget question for Ghost. | the ruling tier's measurement of the generator (J-099); `test/test_tkh_adversarial.py` items 7 and 7b | T-08, 10.4, R-045 |
| NR-F-14 | The EVM chains from a session, measured 2026-11-12: Avalanche's public RPC (`api.avax.network`) answers `eth_getLogs` for transfers about four months back with no key, and its Data API (`glacier-api.avax.network`) answers per-address transaction history on its unauthenticated tier; Ethereum's public RPC (`ethereum-rpc.publicnode.com`) answers recent blocks only ("Archive requests require a personal token"), and two other public endpoints refused. So Avalanche can be read free and directly; Ethereum's history needs BigQuery (`GCP_SA_KEY_JSON`, from the next session) or a free token. | curl from the session, J-100 | the EVM adapter, after T-08 |
| NR-F-15 | The sampled universe's first half, measured 2026-11-13 (TODO 10.1; provisional: the even-day windows only, priced to 2026-07-27 where the SOL/USD series then stopped, R-050). 92 windows: 2,279 launches found (about 25 a 64 s window, rising from 227 in May to 562 in October), 2,267 kept; 12 (0.5%) left out because they migrated to a pool in their creation second (TKH-03 wants the pool after the curve), and they are hot launches: one of them alone made 18,867 of May's 19,465 skipped pool events, so the exclusion leans against the fastest tops and is stated with every result. Of the 663 priced launches (May, June, most of July), 659 are dead at age 7 days and 4 alive (0.6%); rugged 0 by construction (R-049 (a)); rugs (R-049 (c)): 22 collapses and 23 insider dumps (5.5%), 15 of the 45 with the insider flag. On the design slice (the first 30 days) collapse fires on 2.4% and insider dump on 3.2% of priced launches, inside R-049 (e)'s 1% to 50%: the thresholds stand. No launch was quoted in another pump coin. The fetch cost about 15,100 requests and 810,000 transactions (about 81,000 credits) in 94 minutes. **Final, 2026-11-18 (all 183 windows, the whole SOL/USD series; J-163; table in the section below):** 4,691 launches found, 4,664 kept, 27 (0.58%) left out for a pool in their creation second; **4,608 priced, 4,587 dead and 21 alive (0.46%) at age 7 days**; rugged 0 by construction (R-049 (a)); rugs (R-049 (c)) 137 collapses and 254 insider dumps, 391 (8.5% of priced), 71 with the insider flag. **What the route could not return (F-17):** every create the launch route found was read (no window's `counts.json` records a failed launch); 27 launches (0.58% of found) are left out by TKH-03's rule, 0 are quoted in another coin (`no_sol_venue`), and **56 (1.2% of kept) have no USD price**: all of window day_182 (created 2026-11-04), whose seven days end 455 to 518 s past the series' last row plus the pass's 600 s slack, because the quote route priced no swap in the series' last three grid points; 83 of 4,691 (1.8%) are not in the priced set. On the design slice collapse fires on 3.03% and insider dump on 6.22% of 595 priced launches, inside R-049 (e)'s 1% to 50%: the thresholds stand. The fetcher's skipped events: 681,928, 526,734 of them pool events with no venue. **Amended 2026-11-18 (R-050's amendment of that date, J-164):** the series was extended by 2 grid points to a kept row at 1794427817, and the pass rerun: November's 56 (window day_182) are now priced, **56 dead, 0 alive**, 5 rugs (2 collapses, 3 insider dumps, none with the insider flag). Totals of record: 4,664 priced, 0 without a USD price, 4,643 dead, 21 alive (0.45%), 396 rugs (139 collapses, 257 insider dumps; 71 with the insider flag; 8.5%); what the route could not return is the 27 left out (0.58% of found); the 4,608 earlier labels, their 391 rugs and the design slice unchanged. | the labelling pass (`scripts/chain/label.py`) over the stored windows (index sha256 ae540b068e216394cabf30e5490d7ebc40d7339ed83b2db0245c59c16c8f747e), J-103; final: the same pass over the 183 windows (index `f7178e0d…`) and the series `7b5c7a40…`, its outputs in R2 (`data/MANIFEST.md`'s solana-labels; `month_counts.json` `ac99ebf8…`), J-163; amended: series `c8bd6934…`, `month_counts.json` `8b7e0aa7…`, J-164 | 10.1's Check (met, J-163), T-08, every token result |
| NR-F-16 | T-08's reproduction probe (R-053 as amended twice; seeds 3 to 12, planted π = 0.5 and absent, run once 2026-11-14, before any real run) **passes its rule**: P1 holds (L̄ > 0 on 10 of 10 planted seeds), P2 (planted mean of S̄ +0.020 over 10 seeds), A1 (0 of 10 absent seeds with S̄ > its sd), A2 (absent mean −0.026 over 10 seeds, below the planted), G (1 absent seed with L̄ > 0 and > its sd: the guard stands); no seed undefined. **Its power is low:** without R-051's 80-launch floor (the count item 7 reads, R-053's second amendment) the planted arm reads 1 "adds something", 3 "weak", 6 "adds nothing", so 4 of 10 planted seeds, under item 7's 5; with the floor 9 of 10 are "undecided" (power 1). The absent arm reads 0, 1, 9 without the floor (8 undecided with it). 4 planted seeds have L̄ > its sd. So a real "adds nothing" does not close patience by itself: it is reported with this power and goes to Ghost. A seed scores 63 to 87 launches against the real 232, and the synthetic median of past positions is 5 against the real uncapped 7 (R-053 amended, item 3): the real sample is larger and its histories longer, so this power is the synthetic market's, not the real run's. Table below. **Corrected 2026-11-16 (R-057 (2)):** the real uncapped 7 was a scratch count of 2026-11-13 with no command behind it; the rule as built gives 20 (quartiles 9 and 27), so the gap is synthetic 5 against real 20; the warm-up (24 days) and this power (4 of 10) stand, and the probe is not rerun. | `scripts/t08.py probe` (scratch trials path and JSON, not committed), `scripts/checks/t08_probe.py`, J-110 | T-08's reading (RESULTS.md "T-08", its power), R-051, R-053, NR-F-13 |
| NR-F-17 | T-07's power probe (R-054 as amended twice; seeds 3 to 12, run once 2026-11-14, before any real run) **passes its rule on both targets**: no absent seed has S̄ > its sd on either (0 of 10, at most 2), and the planted mean of S̄ is above the absent (top +0.005 against −0.027, bottom +0.034 against −0.019, each over 10 seeds); no seed undefined. **Its power differs by target.** Without the 80-launch floor the planted top arm reads 0 "adds something", 0 "weak", 10 "adds nothing" (power 0 of 10), the planted bottom arm 5, 0, 5 (power 5 of 10); absent 0, 0, 10 on both. So a real "adds nothing" on the top closes nothing by itself and goes to Ghost with power 0; on the bottom the bar of 5 is met. The power is the synthetic market's at a per-cell floor of 2 launches (R-054 amended, 1), against about 120 launches a cell on the real universe: not the real run's. The null sits below 0 on this setup (absent S̄ −0.027 top, −0.019 bottom; the calibration's large-sd rungs −0.01 to −0.015), so θ = 0.02 is read against a null slightly below 0. The real-synthetic-features arm (S̄ +0.12 to +0.24 top, +0.30 to +0.50 bottom) is **by the synthetic market's construction** (after the planted top, new money is 0 on about 0.97 of cells and y_top 1 on about 0.97), never evidence that aggregates work: the synthetic market answers T-07's power only. Table below. | `scripts/t07.py probe` (scratch trials path and JSON, not committed), `scripts/checks/t07_probe.py` (sds frozen at b5d476b), J-115, J-116 | T-07's reading (RESULTS.md "T-07", its power), R-054, NR-F-16 |
| NR-F-18 | Avalanche's C-Chain from a session, measured 2026-11-15/16 with no key (R-055): pump.fun's analogue is one bonding-curve launchpad, `0x8315f1eb449dd4b779495c3a0b05e5d194446c6e` (a proxy, deployed 2025-05-05; its shape matches Arena Launch's published description, its name is not read from chain), and it is small now: by its sequential token ids about 570 launches a day in 2025-05 to 2025-10, 10 a day from then to 2026-05, then 5.1, 3.7 and 1.6 a day; about 600 in R-045's six months (2026-05-06 to 2026-11-04) against pump.fun's 45,000 a day, and about 1.4% migrate (4 in 2026-07-12 to 2026-11-15). Two chain-wide censuses of new Ownable tokens (6 h each, 2026-05 and 2026-08) found no other launchpad (the busiest owner was an account cloning spam tokens), and Token Mill's `0x501ee2d4…` had 100 transactions in 16 months. The curve mints the token on a buy and burns it on a sell (no curve balance); at about 503 AVAX it migrates to a Uniswap V4 WAVAX pool (fee 0.3%) and renounces the token. Both free routes serve full history (the RPC to 2021, the Data API to 2020-12) and agree exactly; the RPC's `eth_getLogs` is capped at 100 blocks (about 106 s) and answered 8% of requests at 2 a second with Cloudflare's 429. AVAX's USD price is read directly from Uniswap v3's WAVAX/USDC 0.05% pool's Swap events (9.29 on 2026-05-05, 7.30 on 2026-11-15). So Avalanche's universe is a census, not a sample (R-045's one window a day would take almost none), and its whole six months is about 150,000 requests (about 21 hours at 2 a second). Tables below. **Amended 2026-11-16 (R-056 (4) step 7; the estimate above is replaced, not rewritten):** measured, the census read 617 launches with about 17,300 public-RPC requests (13,324 receipts and 55 pool reads held in its checkpoint, and headers, 102 for the last 16 launches) and about 900 Data API requests (at least 791 transfer pages, and the launchpad's transaction pages), not 85,000 receipts; holders' histories 5,998 Data API requests in 3,262 s, every one 200; the quote still running. NR-F-21. | curl-equivalent Python from the session (scratch scripts; raw responses in `/home/user/nr-data/avax/`, outside git), J-118 | R-055, ROADMAP §6 "Avalanche's C-Chain", ACCESS-ROUTES §8, the EVM adapter |
| NR-F-19 | Avalanche's pilot (R-056 (4) step 3; 2026-11-16; 1,913 public requests, no key): launch ids 113,366 (dead), 113,417 (migrated) and 113,411 to 113,428. **No check failed once the decoders' two errors were fixed.** The fee side holds on 732 trades (a buy's word 3 is the value paid, fees 1/81 of it; a sell's word 3 the AVAX out before its 1/80 fee; word 8 the AVAX sent to `0x0ab4def8…`), except that a buy in its create's transaction carries a 0.25 AVAX creation fee in word 3 (to `0x160b4d8f…`), never the curve's: with it left out, LIKE's curve sums to 503.1417887873938 AVAX, the migration's own word to the wei. Ids are contiguous, one token each; both create methods log the same event and name no quote token (`dropped_no_quote` 0). Every mint and burn matched its event; no balance went negative; the supply word follows on sells too. Trades per launch over 7 days: median 4, mean 33 (18 consecutive ids), 33% direct. The V4 hook (flags 13, 6, 2 confirmed) cuts 0.45% of each swap's output currency, paid by the PoolManager to the launch's creator (0.20%) and `0x2cf3ea4e…` (0.25%, or 0.225% and 0.025% to a referrer); with the cut taken out, 590 of LIKE's 608 pool swaps settle one holder (18 withheld: routers paying their own fee from the tokens bought); no transaction held two swaps of the pool. Liquidity: one add (the migration's), no removal in 7 days, the position's liquidity unchanged to 2026-11-16: **rugged 0 observed (LIKE's pool over its 7 days; four positions read; removal not excluded by construction)**: the position NFT's owner is a Safe (threshold 1; owners the launchpad's owner and the Safe's deployer), idle since 2026-01-16, when it approved an operator contract for all its positions, which has only ever added liquidity (65 adds, 24 pools). The launchpad was last upgraded 2025-12-12, none in the census window. Both routes agree exactly (3,837 transfers in the same receipts; 7,053 in 128 `eth_getLogs` windows; total supply 19 of 19); (block, logIndex) orders every event. The quote has a qualifying swap within 100 blocks at 17 of 20 grid points (8 of 10 quiet). The census restated: about 27,000 requests (receipts, not pool `eth_getLogs`), holders' histories about 23,000 (every holder, under 40,000), the quote about 110,000. Tables below. | scratch scripts from the session (raw responses in `/home/user/nr-data/avax/pilot/`, outside git); `neonrain/chain/arena.py` and `arena_pool.py` run on them; J-120 | R-056, NR-F-18, ROADMAP §6 "Avalanche's C-Chain", TODO 10.8 |
| NR-F-20 | The unknown-basis share on the real Solana universe (TODO 10.3's Check; measured 2026-11-16 with `neonrain.actors.costbasis`, basis in SOL, no USD series; all 183 windows, 4,664 launches, 4,132 with an event, 173,565 holder addresses ever): of the tokens held by unlabelled addresses, the share of unknown basis (`unknown_basis_share` pooled over launches, `position_at` the launch's created + 1 h, + 24 h and its `observed_until`) is **0.819, 0.845 and 0.518**. The first two are carried by **one unlabelled address, `BwWK17cbHxwWBKZkUYvzxLcNQ1YVya…`**, which receives the whole 1e9 mint of **1,166 launches (25%)**, holds 93% and 96% of the held tokens at + 1 h and + 24 h, and sends 141% of what it was minted on (37,452 of its 38,628 transfers to labelled addresses), so it is a program's vault, not a holder, and holds nothing at `observed_until`. **Without it the share is 0.183, 0.379 and 0.518.** Per launch (all addresses), quartiles of the share at + 1 h 0, 0.17, 0.97 (2,625 launches with holders; 1,095 at 0, 1,213 above 0.5); at + 24 h 0, 0.56, 0.98 (2,409); at the end 0, 0, 0.65 (1,819; 1,127 at 0, 481 above 0.5). Holders with any unknown basis: 6,924 of 23,558 at + 1 h, 10,334 of 24,922 at + 24 h, 7,482 of 20,991 at the end. Oversold (the route's incompleteness, F-17) in 24 launches. Whether the address is labelled (and its class, TKH-04) is not decided here. **Amended 2026-11-16 (R-057 (1)):** the address is labelled `contract` by a structural rule (an address minted a launch's tokens other than its curve, `neonrain.chain.labels`; over the 183 windows it catches this one address only, on 1,166 launches), so TKH-04 leaves it out of the holders and of Q: **the shares of record are 0.183, 0.379 and 0.518**, its tokens reported as `share_contract` (TKH-04: its balance over every positive balance, the curves and pools included; pooled over all 4,664 launches 0.188, 0.187 and 0 at created + 1 h, + 24 h and `observed_until`; over its 1,166 launches 0.470, 0.467 and 0; a scratch count of the stored transfers, 2026-11-16). It is a trader, not a program's vault: each of its launches' create transaction mints 1e9 to the curve and 1e9 to it; it buys from and sells to the curve (the holder of 71,539 of 698,642 swaps, 0.102, the latest at age 69,263 s; its swaps stay in `swaps` as real prints) and burns the rest; possibly pump.fun's "Mayhem mode" agent, unverified. | scratch scripts of J-122 over the windows of the universe index `f7178e0d…` (R2) | 10.3, T-07, T-08, TKH-04 |
| NR-F-21 | Avalanche's census, descriptive counts (R-056 (1): counts, not a trial; TODO 10.8 step 7; 2026-11-16; no model, harness score, T-07 or T-08 on its frames): **617 launches**, token ids 112,884 to 113,500, none missing, none repeated (F-17), created 2026-05-06 to 2026-11-04 (by month 177, 122, 126, 84, 79, 25, 4); **5 migrated (0.8%)** (2 in July, 1 in August, 2 in September), each to a V4 WAVAX pool; **liquidity removals 0** in the 5 pools over their 7 days (2 adds besides the migrations', in one pool; every position's liquidity at `observed_until` at or above the migration's): **rugged 0 observed (5 pools, removal not excluded by construction)**. 12,337 swaps (9,288 on the curve, 3,049 in pools), 35 launches with none, median 6 a launch; 24,547 transfers. **Dead, alive and the end kinds are not counted:** R-049 (b)'s rule needs the AVAX/USD series (still running) and the labelling pass has no Avalanche path (below). **R-051's floors, counted on launches only:** 617 launches (at least 80), 11 folds (at least 4), and `min_launches` 10 reached in 34 of the 55 (fold, group) cells by launches alive in the test span (none in folds 6, 9 and 10); these are upper bounds, since the scored rows cannot be counted (the histories are not decoded into trades, and there is no quote and no labels), so **Avalanche carries no trial now: undecided, not a null (R-056 (2))**. **Amended 2026-12-07 (J-170):** the labelling pass once, 613 dead, 4 alive, 17 rugs (insider set by create block), the mint rule's 10 exempted (5 migrations x 2); scored rows at the floor, lower 190 and upper 278 uncapped launches, both at or over 80: returned to the ruling tier. | `census/summary.json`, the frames of index `16df54be…` and `wallets.parquet` (R2), read by a scratch count; `neonrain.tokenharness.split.folds` for the folds | R-056, NR-F-18, NR-F-19, TODO 10.8, any Avalanche trial |
| NR-F-22 | **19 of the 4,664 priced Solana launches have incomplete transfers** (T-08's real run, 2026-11-18, stopped before writing anything: TKH-04 refused a balance below −1e−9 × minted; R-057's amendment of 2026-11-18). The cause: plain SPL transfers and token-account owner changes that do not name the mint, which the mint's `getTransactionsForAddress` never returns, so an address sells or sends more than the stored transfers gave it (R-045 (c)'s incompleteness, met in the harness). Deficits run up to 4.3e8 of a launch's 1e9 tokens; the refusal comes at the first cell the run builds (created + 60 s) on 14 of them, + 300 s on 2, and at + 4 h, + 7 h and + 53 h on the other three. **17 of the 19 are dead, 2 alive** (the two hold 144,244 of their 148,804 swaps; the 19 hold 148,804 of the universe's 698,642 swaps and 197,637 of its 919,086 transfers). Their wallet-entries: **52 (20 uncapped, 32 capped) on 4 launches**; uncapped scored launches 232 → 228. **The bias:** bundle-and-dump launches are under-represented in what T-08 reads (coordinated wallets moving tokens by plain transfers are what breaks the ledger), and the selection is made on the launch's whole window, before any score existed. **19 is a lower bound:** a missing transfer that never drives a balance below the tolerance at a cell the run builds is not caught; its holder looks like one who never sold (the phantom-holder bound, RESULTS "T-08"). The 19: `2ZcDVJRwur2sGrcQ3WVvwoWMzKtmtqwS3EVYYkeepump`, `2qb1s5D8BJTKeBTa5gEuvasXCNAArd4GUgkXUuQLpump`, `3bfxiKp6y8gBjqxQSMdwCtGdVj7W7QWUiynSiPCgpump`, `4rU3Cx27XHCWsMv9gLdv4gpJX34MwNH6vFjRqa1Bpump`, `5bBZu9t49i1V35at9rnBha9RRgU7NcuRJFS8zyBLpump`, `7LLy69psYme2UvGUAU7nRg1RtGBrmVHhb7QBLDJLrpcC`, `7gQxzro4q9MrcQmpkPC6sJkjYHctFCm11coCPzJnpump`, `7smPHvibmZqF9TBVNY5rx8x4HRnhXSCtAQvroEzWpump`, `7uWnj4XeLcG88rj2pzHm8W3TxhSmKp2aoBDMMppaTxci`, `9hvEqDFmuVaHMZQDyQjDGGkCT813h3jAqgSSA9rmpump`, `BcC4beDFo32VjiZQcDR8ofUjfpPpxJKpQAdT5h27R81S`, `CREz1LcDBean6YcWpfnGSFctuwadEHpJwvc7pys7pump`, `CpR19PgHdog9yVkQ7Uq8jCjRstu9n7TiPKaGE9bGpump`, `Doqpv6jVic3odZS1y73GYA6STrd6Vg5AUMurmchHpump`, `E1jJTDw6ZcPZ7KSvYUSTk7nGP2DPy6xu82porgPNpump`, `FcUACdSsokvknHekQiWY5MRQbbLUhMcnrJy5gyDspump`, `GkcwfCMwwK2yKL1HnJh57zH7sfHSoBrTYJY86ksPpump`, `H3GtwGSrYRVqp7dtjkaDfjE2inydLkHwFkFJSPzrpump`, `xHvcFrYCuQAb5jHbgqGxH6DBD7ekVguDSrJVZ8upump`. | `scripts/t08.py real` (dry, no `--run`): `left_out.incomplete_transfers` and `incomplete_transfers_entries` (`scripts/checks/t08_incomplete.py`, the harness's own `Ledger` at every kept cell); the investigation's scratch scripts (not committed); J-165 | T-08 (R-057 as amended 2026-11-18), 10.4, TKH-04, R-045 (c); any later refetch by token-account histories (waits for Ghost) |
| NR-F-23 | T-08's second probe (R-057 (2) 3; seeds 13 to 22, a 96-day warm-up, run once 2026-12-22, **after** the real run read "weak") passes its rule and gives a **power of 7 of 10**, against 4 of 10 at the short histories of NR-F-16: of the planted seeds 4 read "adds something", 3 "weak", 3 "adds nothing"; of the absent, all 10 "adds nothing". So on the synthetic market a "weak" came only where a trait was planted. It informs Ghost and does not change J-172's reading | `scripts/t08.py probe --second` on 8d8212c; the section below; J-173, J-174 | T-08's "weak" (RESULTS "T-08", "The run"), NR-F-16 |
| NR-F-24 | **Most "tops" and "bottoms" are a price that does not move.** On the design slice (4,554 cells, 336 launches) `y_top` is 1 on 0.875 of cells, `y_bot` on 0.807, both on 0.754: the price stays within 5% both ways for a day. 0.722 of cells had no trade in the hour before and momentum 0. A feature that tells a dead token from a live one scores on both targets without calling a turn | counts after T-07's run, no fit; the section below; J-179 | T-07's readings (RESULTS "T-07", "The run"), any later model scored on `y_top` and `y_bot` over all cells |
| NR-F-25 | **What a top looked like (roadmap 10.6), design slice:** 575 launches, 140 with 20 prints or more in their first day. The median top comes 23 s after creation, and its holders have sold half of what they held 13 s later. But at an ordinary print of the same launches it is 14.5 s: the amount sold afterwards does not mark a top. Less selling and no more buying before it does differ, partly by the definition of a top | `scripts/probe/tops.py`; the section below; J-179 | roadmap 10.6, answer 12's "overwhelming" |
| NR-F-26 | **T-15's "turn top" is mostly the start of another fall, not the peak, and its rate rests on age.** On the design slice's 188 turn-top cells (84 launches) the price stands at 0.54 of its earlier high at the median; 0.30 of them are within 20% of that high. Turn tops are 0.332 of the cells in the oldest age bin and 0.060 to 0.146 in the others, and that one bin holds every launch older than about three hours | counts after T-15's run, no fit; the section below; J-182 | T-15's reading (RESULTS "T-15", "The run"), its confirmation's rule (TODO 10.9), any chart that would call these tops |
| NR-F-27 | **The confirmed exit warning is right a little under half the time at its strongest, and on tokens that barely trade.** In T-16's new sample the tenth of the live cells the holder model rates highest are turn tops 0.445 of the time (0.344 for the activity model's highest tenth, 0.155 of all cells); 0.285 of them rise over 5% within the day instead. The median live cell has no qualifying print in the next day, a flagged one 4 | T-16's frozen models, described after its run, no fit; the section below; J-187 | T-16's reading (RESULTS "T-16", "The run"), the exit warning's wording in the viewer, any trading rule built on it |

## NR-F-03 to NR-F-08: WIKI membership, 2026-10-24 (TODO 2.1 b)

Measured on the sample as first planned (R-026 later ended it at 2017-11-07; these counts are of the earlier sample) (1998-01-02 to 2017-12-29: 12,051,622 rows, 3,196 tickers, 5,151 dates) and, for the end of the
feed, on the whole export (15,389,314 rows, 3,199 tickers, 1962-01-02 to 2018-03-27). Only counts, shares and dates are
written here (R-006). `python scripts/probe/wiki_findings.py <data clone>/wiki/prices <export CSV>` prints every table.
A ticker "leaves" when its last row is before 2017-12-29; a year's share is the leavers whose last row is in the year over
the tickers with a row in it.

**NR-F-03 and NR-F-04, by year.** Tickers trading, leaving, share leaving, first rows:

| Year | Trading | Left | % left | First rows | Year | Trading | Left | % left | First rows |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1998 | 1,673 | 0 | 0.00 | 1,673 (the start) | 2008 | 2,544 | 0 | 0.00 | 55 |
| 1999 | 1,803 | 0 | 0.00 | 130 | 2009 | 2,596 | 0 | 0.00 | 52 |
| 2000 | 1,892 | 0 | 0.00 | 89 | 2010 | 2,709 | 0 | 0.00 | 113 |
| 2001 | 1,941 | 0 | 0.00 | 49 | 2011 | 2,804 | 0 | 0.00 | 95 |
| 2002 | 1,995 | 0 | 0.00 | 54 | 2012 | 2,923 | 0 | 0.00 | 119 |
| 2003 | 2,055 | 0 | 0.00 | 60 | 2013 | 3,083 | 0 | 0.00 | 160 |
| 2004 | 2,153 | 0 | 0.00 | 98 | 2014 | 3,163 | 102 | 3.22 | 80 |
| 2005 | 2,268 | 0 | 0.00 | 115 | 2015 | 3,073 | 196 | 6.38 | 12 |
| 2006 | 2,362 | 0 | 0.00 | 94 | 2016 | 2,883 | 217 | 7.53 | 11 |
| 2007 | 2,489 | 0 | 0.00 | 127 | 2017 | 2,681 | 224 | 8.36 | 10 |

The earliest last date of any ticker is 2014-04-01 (13 tickers in 2014-04, 7 in 2014-05, 10 in 2014-06), in the sample and in
the whole export alike. Over the sample the pooled share is 1.5% a year, and 0% in 16 of its 20 years. Of the 3,196
tickers 2,457 have a row on 2017-12-29; 37 of the other 739 return after it, and for most of them (the median and both quartiles) the last in-sample row is
248 days before the sample's end: one batch, not 37 stories. In all 2,491 tickers of the sample have a row after 2017-12-29. Of the 2,259 names that ever enter the
universe (below) 493 leave, none of them before 2014-04. What this does to a model: for 1998 to 2013 the universe never loses
a name, so no label sees a delisting, and the survivors' returns are the ones taught. Whether to start the sample in 2014-04
instead, or to carry the bias as a finding beside every number, is Ghost's.

**The universe, by `neonrain/universe/membership.py`.** On the sample with the calendar's sessions, 1,000 names a day from
1998-04-02 (63 sessions after the first row) to 2017-12-29: 4,969 dates, 4,969,000 rows, 2,259 distinct names. The one session with no prices
(2017-11-08) has no universe row. The rule that a name needs all 63 sessions of the window is not sensitive: asking 60 of 63
keeps 99.88% of the rows (the new set is 99.82% the old); asking 42 of 63 keeps 99.70%.

**NR-F-05, how the reuse is looked for.** From each ticker's own consecutive rows: the calendar days between them, and the
ratio of adjusted closes. A gap of 180 days or more is a ticker that went away and came back; 15 events in 15 tickers,
largest gap 952 days, 9 of 365 days or more, 7 with the adjusted close moved 2x or more across it. A 4x move
in one row (up, or down to a quarter) with no gap: 168 events in 90 tickers; at 3x, 290 events in 149 tickers; at 10x, 43
events in 29. Raw closes with no split recorded give the same count (166 events at 4x), so the jumps are mostly real crashes and
splits the feed did not record, not new companies. Reuse proper (a different company under an old symbol) is the gap
cases at most, 15 tickers, 0.5% of the sample; the 98 candidates are not read one by one here.

**NR-F-06.** Compared the last row of the 739 leavers with all rows (table in the finding). Splits recorded on the
last row: none; dividends 0.14% against 0.78%. The median last close of a leaver is 20 dollars (10th percentile 0.92, 90th 79)
so most leave at a real price, a merger or a move more than a failure.

**NR-F-07, tickers trading per month and the corporate actions** (whole export; dividends = rows with a non-zero
`ex-dividend`, splits = rows with `split_ratio` not 1):

| Month | Tickers | Dividends | Splits | Month | Tickers | Dividends | Splits |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2016-01 | 2,872 | 246 | 2 | 2017-03 | 2,633 | 667 | 7 |
| 2016-02 | 2,844 | 573 | 5 | 2017-04 | 2,615 | 237 | 8 |
| 2016-03 | 2,827 | 695 | 3 | 2017-05 | 2,575 | 615 | 6 |
| 2016-04 | 2,816 | 256 | 1 | 2017-06 | 2,559 | 576 | 9 |
| 2016-05 | 2,796 | 620 | 10 | 2017-07 | 2,546 | 230 | 2 |
| 2016-06 | 2,782 | 628 | 9 | 2017-08 | 2,535 | 616 | 3 |
| 2016-07 | 2,760 | 254 | 6 | 2017-09 | 2,519 | 515 | 4 |
| 2016-08 | 2,746 | 665 | 6 | 2017-10 | 2,500 | 245 | 5 |
| 2016-09 | 2,729 | 542 | 8 | 2017-11 | 2,486 | 258 | 8 |
| 2016-10 | 2,708 | 261 | 10 | 2017-12 | 2,473 | 21 | 0 |
| 2016-11 | 2,696 | 674 | 8 | 2018-01 | 2,454 | 0 | 0 |
| 2016-12 | 2,676 | 572 | 7 | 2018-02 | 2,444 | 0 | 0 |
| 2017-01 | 2,660 | 228 | 7 | 2018-03 (to 03-27) | 2,471 | 59 | 2 |
| 2017-02 | 2,650 | 547 | 3 | | | | |

Dividends run in a three-month cycle (about 230 to 260 in January, April, July, October; 515 to 695 in the other months).
2017-10 (245) is whole; 2017-11 (258 against 674 a year before) is not; 2017-12 (21 against 572) and 2018-01, 2018-02 (0) are
not. By day: 2017-11-08 has no rows at all; from 2017-11-10 to 2017-11-30 dividends are zero on 8 of 14 sessions (11-10, 13, 14,
16, 22, 24, 29, 30); the last dividend day before 2018 is 2017-12-05 (21 rows), and the last split day is 2017-11-28. Share of rows whose adjusted close equals the raw close, 0.84 in mid-October 2017 to
1.00 from 2017-12-05, as it must when no later action is recorded. The ticker count, in contrast, has no cliff: it
falls 10 to 20 a month the whole time (NR-F-04). The proposal: end the sample at **2017-11-07**, the last session before the
first hole (the plan's 2017-12-29 stood until Ghost moved it, R-026); 2017-10-31, the last whole month, is the cautious
alternative. Cost of either: about 36 sessions of the sample's 5,031 (2017-11-07), or 41 (2017-10-31). Unrecorded
splits in the last weeks would be returns of -50% or worse that no ticker had; raw closes show 2 to 4 drops of 45% or
more with no split recorded in each of 2017-12 to 2018-02, inside the 0 to 12 a month before, so no burst is seen, but the
adjusted history before a missed action is wrong by its factor.

**NR-F-08.** The 120 dates are weekdays of the calendar's closures (holidays whose rule holds, 2001-09-11 to 09-14 among them):
WIKI carries a stray row on a day the exchange was shut, mostly one ticker, never a market-wide set. Dates with prices 5,151,
sessions 5,032 to 2017-12-29, so 5,151 - 120 = 5,031 sessions with prices and one with none.

**NR-F-08, in 2.2 (the sample to 2017-11-07, through `neonrain/universe/prices.py`).** 11,965,174 rows, 3,194 tickers, 5,116 dates; 165 rows
on 120 dates are no session (24 tickers, every one also a ticker with rows on sessions), so the frame has 11,965,009 rows on 4,996 sessions of 1998-01-02
to 2017-11-07; 0 sessions in that span have no row; the 36 sessions of the calendar after 2017-11-07 (to 2017-12-29) lie outside the sample. A row is left out only
because the harness would refuse it, and it is returned, never lost; the loader cannot tell a stray row from a mis-dated one, and does not try.

## NR-F-09: how much a survivor-only sample flatters a result, 2026-10-25 (R-026 c)

Measured on the synthetic market (HAR-10), through the frozen harness, before the first baseline's result. Synthetic only; no
line was appended to `harness/trials.tsv` (a measurement of the harness is not a trial, HAR-09). `python scripts/probe/survivorship.py 8 OUT.json` prints
every row below and more (the full and survivor means, the undefined cells, the seed spread); about 3.6 minutes on four cores.

**What was run.** Each seed makes one market: 160 tickers, 1,200 sessions, `rho` 0 (no planted edge), `delist_below` 0.4 (a name
leaves at its first close under 40% of its start price). On average 21% of the tickers delist, and 2,074 label cells at the 63-day
horizon end in a delisting (HAR-02, J-024). The survivor-only market is the same market with those tickers taken out of
prices, universe and features entirely, as a survivor-only source gives them: the construction of
`survivorship_market` and `mean_forward` in `test/test_harness_adversarial.py` (TODO 1.6), copied into the probe. Control: it
inflates the mean 63-day forward return by +0.0133 (the adversarial test's margin is 0.02 on its own, higher-volatility market), so the
removal does what that test shows. Both markets run through `split.folds` at its defaults (HAR-03: two folds on 1,200 sessions),
`split.ticker_groups` (five groups, seed 5), `targets.labels`, `metrics.information_coefficient`, `portfolio.daily`
(scored on every universe row of the test span, R-021) at c = 10 bps, `metrics.sharpe` and `metrics.deflated_sharpe` with **one
trial** (no trials-file line exists for these runs, so no deflation by N is applied: the DSR here is the probabilistic Sharpe
ratio). Eight seeds (0 to 7), run on four processes: one seed gave differences of the size of their own noise for the Sharpe, and
eight give a spread over seeds and a count of seeds on each side of zero.

**The scorers** (all price-only, from the market's own closes; none is a model): *random*, a hash of (ticker, date, seed), the
same value for a cell in both markets, so the control cannot differ by luck of the draw; *reversal-5* and *reversal-21*, minus
the return over the last 5 or 21 sessions (the recent losers rank high); *momentum-126*, plus the return over the last 126
sessions (about six months). Lookbacks are named choices: 5 and 21 are a week and a month, the reversal horizons the literature
uses; 126 is a medium momentum window that fits inside the 1,200 sessions and the first fold's training span. The market plants
no edge in any of them (`synthetic.py` plants only the `edge` column, a forward-looking feature not used here), which is the point:
anything they earn beyond zero, or lose below it, is the sample.

**Survivor-only minus full market** (mean of the eight seeds; each seed's value is the mean over its fold-by-group cells; "folds sd" and "groups sd" are HAR-08's
dispersion of the per-cell difference averaged over seeds; "seed sd" is the sd of the eight per-seed differences; "+ seeds" counts seeds above zero):

| Scorer | Horizon | IC diff | Sharpe full | Sharpe survivors | Sharpe diff (folds sd, groups sd, seed sd) | + seeds | DSR diff (seed sd) | + seeds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| random | 3 | +0.0000 | -1.722 | -1.683 | +0.039 (0.004, 0.066, 0.084) | 6/8 | +0.012 (0.020) | 6/8 |
| random | 5 | +0.0010 | -1.361 | -1.362 | -0.001 (0.037, 0.083, 0.084) | 4/8 | +0.005 (0.018) | 6/8 |
| random | 21 | +0.0002 | -0.273 | -0.291 | -0.018 (0.012, 0.143, 0.174) | 4/8 | -0.008 (0.035) | 3/8 |
| random | 63 | -0.0007 | -0.377 | -0.353 | +0.024 (0.053, 0.066, 0.205) | 5/8 | +0.008 (0.041) | 5/8 |
| reversal-5 | 3 | +0.0007 | -1.295 | -1.169 | +0.126 (0.161, 0.083, 0.165) | 6/8 | +0.017 (0.030) | 6/8 |
| reversal-5 | 5 | +0.0020 | -0.977 | -0.814 | +0.163 (0.153, 0.069, 0.189) | 7/8 | +0.030 (0.035) | 7/8 |
| reversal-5 | 21 | +0.0023 | -0.338 | -0.115 | +0.223 (0.102, 0.123, 0.231) | 7/8 | +0.044 (0.041) | 8/8 |
| reversal-5 | 63 | +0.0048 | -0.092 | +0.072 | +0.164 (0.097, 0.098, 0.131) | 8/8 | +0.032 (0.021) | 8/8 |
| reversal-21 | 3 | +0.0015 | -1.036 | -0.856 | +0.180 (0.180, 0.136, 0.285) | 7/8 | +0.014 (0.028) | 5/8 |
| reversal-21 | 5 | +0.0021 | -0.597 | -0.435 | +0.162 (0.157, 0.160, 0.236) | 6/8 | +0.022 (0.029) | 6/8 |
| reversal-21 | 21 | +0.0005 | +0.057 | +0.208 | +0.151 (0.024, 0.141, 0.131) | 7/8 | +0.036 (0.029) | 7/8 |
| reversal-21 | 63 | +0.0074 | +0.023 | +0.144 | +0.121 (0.058, 0.135, 0.086) | 8/8 | +0.028 (0.019) | 8/8 |
| momentum-126 | 3 | -0.0040 | -1.124 | -1.230 | -0.106 (0.051, 0.203, 0.181) | 2/8 | -0.019 (0.033) | 2/8 |
| momentum-126 | 5 | -0.0057 | -0.637 | -0.766 | -0.129 (0.104, 0.180, 0.119) | 1/8 | -0.027 (0.028) | 1/8 |
| momentum-126 | 21 | -0.0109 | -0.054 | -0.193 | -0.139 (0.113, 0.126, 0.119) | 1/8 | -0.034 (0.027) | 2/8 |
| momentum-126 | 63 | -0.0225 | +0.037 | -0.106 | -0.143 (0.063, 0.073, 0.167) | 2/8 | -0.029 (0.037) | 2/8 |

The IC differences' seed sds are 0.0008 to 0.003 (random), 0.004 to 0.012 (reversal), 0.007 to 0.026 (momentum); the IC is
undefined in 10 of 80 cells on the full market and 16 of 80 on the survivors (a ticker group under the 20 tickers a date needs, HAR-07),
so the IC rows average over slightly different cells.

**Reading.**

- **The mechanism has the sign it should.** A name that falls under 40% leaves the survivor-only sample, so among survivors a
  recent loser is one that fell and did not die, and its next return runs higher than the same loser's would with the dead ones
  counted; a recent winner is not hurt the same way. The control (random) shows no difference beyond its spread, so the harness does not
  invent one; reversal gains in 6 to 8 seeds of 8 at the horizons from 5 days up, momentum loses in 6 to 7 of 8 at every horizon.
- **It is not large.** The best case is about +0.2 of an annualized long-short Sharpe (reversal-5 at 21 days) and +0.04 of DSR; at 3 and 5
  days the cost drag (Sharpe -1 or worse here) swamps it. The spread over seeds is as big as the difference for most rows
  (a single seed is not enough), and the spread over groups is as large again: the difference is a tilt, not a
  number to subtract.
- **Momentum is understated, not overstated.** On a survivor-only sample a momentum result is, if anything, pessimistic; a reversal-like
  or mean-reverting result is optimistic. The direction depends on the strategy, so no single correction applies.
- The IC differences grow with the horizon (reversal-21 +0.0074, momentum -0.0225 at 63 days; the Sharpe differences do not
  grow steadily): more of a longer window's names reach the barrier, as in NR-F-02.

**For WIKI's survivor-only period (R-026 b).** Read 1998 to 2013 as an upper bound for a strategy that buys what fell and as a
lower bound for one that buys what rose; a rank or direction model that learns either pattern carries the same tilt without saying
so. This probe puts a size on the synthetic case only: well under half a Sharpe unit and a few hundredths of DSR for a no-edge
strategy. Read with R-026's two periods apart, a number from before 2014-04-01 that beats the one from 2014 on by about this much
is what survivorship alone produces; a gap much larger than the seed and group spread here is not explained by it.

**Limits.** (1) Synthetic delistings are a random walk crossing a barrier at 40% of the start price, 21% of the names over 4.8 years
(about 4.5% a year). Real ones are mergers (a buyout at a premium, which flatters nothing), bankruptcies (a collapse with a
gap and no recovery), and moves between exchanges; the real loss of names is 3 to 8% a year, with a heavier tail of ruin than a
barrier at 60% down. (2) The market has no momentum or reversal planted and no link between a name's quality and its fate beyond its path, no
sectors, no fat tails, no volatility clustering, and one idiosyncratic volatility for every ticker; real delistings are
concentrated in the names that already look bad on every feature. (3) The scorers are three price rules, not a trained
network; a model that learns *who* delists would be flattered more or differently. (4) Two folds and five groups of about 25 to 32 tickers (fewer
on the survivors) give the dispersions few degrees of freedom. (5) One trial per DSR; a real result deflates by its N (HAR-09), which this
probe does not. (6) The survivor-only sample here lacks every delisted name; WIKI's 1998 to 2013 lacks the real ones, which are not a random 21%. (7) Delisting ends use the last close
(J-024); the survivor-only market has none, which is the inflation of +0.0133 in the 63-day mean forward return.


## NR-F-01: reachability, 2026-10-22

Measured from the cloud workspace's shell with one small GET per host (`scripts/probe/reachability.py`,
run with `python3 -I`). "Refused" is the proxy's `403 Forbidden` on the tunnel: the host is on no
allowlist, and no client or retry changes that.

| Host | Purpose | Result |
| --- | --- | --- |
| PyPI | packages | reachable |
| GitHub (git clone, fetch, push) | the repository | reachable |
| GitHub REST API, reads | repository metadata | reachable |
| GitHub REST API, writes (branch delete, releases) | artifact store | **refused** for this session type |
| GitHub Releases (`gh release create`) | artifact store candidate | **refused** (HTTP 403, "not permitted for this session type") |
| Git LFS upload (`github-cloud.s3.amazonaws.com`) | artifact store candidate | **refused** (Forbidden on the object PUT; the pointer commit went through) |
| Plain git blob, 1 MB, scratch branch | artifact store candidate | **pushed** (branch `probe-plain`, left for Ghost to delete: the proxy refuses branch deletion) |
| Stooq daily CSV | prices | refused |
| Yahoo Finance chart API | prices | refused |
| Tiingo | prices | refused |
| Polygon | prices | refused |
| Alpha Vantage | prices | refused |
| FRED | rates | refused |
| SEC EDGAR | filings | refused |
| GDELT doc API | news | refused |
| Hugging Face Hub (FNSPID dataset) | news, artifact store candidate | refused; **reachable** from a later session the same day (below) |
| Kaggle | datasets | refused |
| Claude's web-fetch tool (outside the shell) | small text pages | needs Ghost to paste each URL into the chat; not a route for bulk data |
| Ghost's own computer, through the desktop-app bridge | staging files into the workspace | available when his machine is on and the app open; his machine is unstable (R-003) |

What this means for the plan (decided as R-016):

- **Data arrives by hand, not by script.** Ghost downloads a dataset on his machine and either
  pushes it to a separate data repository on GitHub (plain git, under 100 MB per file, chunked
  parquet if larger) or stages it through the desktop-app bridge when his machine is up. The
  "fetch script" of R-006 becomes a *verify* script: it checks the manifest hash of what Ghost
  supplied. The manifest still records source and license.
- **The artifact store is a second GitHub repository holding plain git blobs** (R-010): weights,
  ledger snapshots and feature caches, each under 100 MB, chunked and content-addressed, with the
  main repository recording hashes. A GitHub Release would have been cleaner and is refused.
- **The scorer's news feed is the one piece that must be fetched live**, and it cannot be fetched
  from here. Phase 5 depends on a news dataset with publish timestamps that Ghost obtains (FNSPID
  on Hugging Face is the leading candidate) and supplies as above, or on a scheduled task that runs
  somewhere with network access. Until that is settled, phase 5 is blocked and phases 1–4 are not.

### Re-measured, 2026-10-22, a later session (J-008)

The same probe, unchanged in what it fetches, from a different cloud session: the price, rates,
filings and news hosts and Kaggle are still refused, and **the Hugging Face Hub is reachable** (the
dataset API, and `resolve/main/README.md` from the FNSPID repository). Reachability is a property of
the session's network policy, not of the project: two sessions on one day disagreed. What was read,
and nothing more: FNSPID's card says CC BY-NC 4.0 (non-commercial; see R-011), and its news files
are `Stock_news/All_external.csv` (5.7 GB) and `Stock_news/nasdaq_exteral_data.csv` (23 GB), with
prices in `Stock_price/full_history.zip`. Each is far past this session's disk and R-016's 100 MB
per git file, so nothing was downloaded and R-016's route is unchanged until Ghost decides
otherwise.

## NR-F-10: the zero baseline is an alphabetical book, 2026-10-28 (TODO 3.1 a)

The zero baseline scores every cell 0.5. HAR-07's IC is then undefined (every date is in `dropped_flat`), but the portfolio
is not: with every score tied, HAR-07 breaks ties by ticker, so each date's long and short legs are the alphabetically first
and last names, and the portfolio trades that book. Its 0 bps Sharpe (about -0.07) is noise. Its after-cost Sharpe is the
harness's turnover floor, about 1/h in scale. 10 bps, survivor-only / from 2014:

| Horizon | Sharpe at 10 bps, survivor-only | from 2014 |
| --- | --- | --- |
| 3 | -3.32 | -3.71 |
| 5 | -2.02 | -2.09 |
| 21 | -0.53 | -0.59 |
| 63 | -0.20 | -0.36 |

Decided (Fable, 2026-10-28): zero is reported as the harness computes it. A later baseline is read against these floors, not
against zero. Possible harness v2, not done now and for Ghost to decide (it would move a golden, HAR-14): a date whose scores
are all equal opens no sleeve.

## NR-F-15: the Solana universe by creation month, final, 2026-11-18 (TODO 10.1)

`scripts/chain/label.py` over the 183 windows of the universe index `f7178e0d…` and the whole SOL/USD series
(`7b5c7a40…`, 31,070 rows to 1794426315), its table as printed (`month_counts.json` `ac99ebf8…`); a window's skipped
events go to the month of its start. Dead and alive count only priced launches (`ok`); rugged is 0 by construction
(R-049 (a)); the rugs are R-049 (c)'s, with the insider flag.

| Month (UTC) | Found | Kept | Left out | No USD price | Dead | Alive | Rugged | Collapse | Insider dump | Rugs insider / not | Skipped events |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-05 (from the 6th) | 496 | 495 | 1 | 0 | 492 | 3 | 0 | 17 | 29 | 7 / 39 | 20,339 |
| 2026-06 | 645 | 643 | 2 | 0 | 640 | 3 | 0 | 11 | 40 | 18 / 33 | 6,368 |
| 2026-07 | 587 | 582 | 5 | 0 | 578 | 4 | 0 | 26 | 35 | 12 / 49 | 95,891 |
| 2026-08 | 956 | 953 | 3 | 0 | 949 | 4 | 0 | 24 | 62 | 13 / 73 | 190,978 |
| 2026-09 | 782 | 775 | 7 | 0 | 770 | 5 | 0 | 23 | 41 | 12 / 52 | 125,013 |
| 2026-10 | 1,014 | 1,007 | 7 | 0 | 1,005 | 2 | 0 | 33 | 39 | 9 / 63 | 222,152 |
| 2026-11 (to the 4th) | 211 | 209 | 2 | 56 | 153 | 0 | 0 | 3 | 8 | 0 / 11 | 21,187 |
| All | 4,691 | 4,664 | 27 | 56 | 4,587 | 21 | 0 | 137 | 254 | 71 / 320 | 681,928 |

- **Left out:** all 27 for `migration_not_after_create` (a pool in the creation second; TKH-03). No launch is quoted in
  another coin (`no_sol_venue` 0 in every month).
- **No USD price:** the 56 are window day_182's whole (created 2026-11-04 20:02 to 20:03 UTC, observed to 1794427370
  to 1794427433). The series' grid ran to 1794427435, but its last three points (1794426615, 1794426915, 1794427215)
  each read 5 candidate transactions and priced none, so the last row is 1794426315. day_182 is not a holder window
  (`day_index % 4` is 2), so no T-08 entry is among them; but T-08's assembly checks the series against every launch,
  priced or not, and refuses it (J-163; a question for the ruling tier).
- **Amended 2026-11-18 (J-164):** the series extended to 1794427817 (R-050's amendment of that date) and the pass
  rerun: November's row now reads 211 found, 209 kept, 2 left out, 0 without a USD price, **209 dead, 0 alive**, 0
  rugged, 5 collapses, 11 insider dumps, 0 / 16; the 56 of day_182 are 56 dead, 0 alive, 2 collapses, 3 insider dumps
  (none with the insider flag). All months: 4,664 priced, 4,643 dead, 21 alive, 139 collapses, 257 insider dumps,
  71 / 325. The other months, the design slice and the skipped events are unchanged.
- **Skipped events by kind (all months):** `pool_event_no_venue` 526,734, `foreign_pool_event` 89,194,
  `curve_extra_lamports` 28,820, `non_positive_quote` 18,853, `zero_amount` 10,478, `pool_balance_mismatch` 5,078,
  `venue_transfer_without_trade` 1,411, `self_transfer` 581, `buy_and_burn_trade` 512, `curve_lamport_mismatch` 225,
  `migration_not_after_create` 27, `owner_change` 9, `trade_event_unmatched` 6.
- **R-049 (e) on the design slice** (the first 30 days, 595 priced launches): collapse 18 (3.03%), insider dump 37
  (6.22%); neither outside 1% to 50%.
- **The launch fetch's cost** (the 183 windows' `counts.json`): 53,102 requests, 3,945,193 transactions, 15,595 s.

## NR-F-16: T-08's reproduction probe, seeds 3 to 12, 2026-11-14 (TODO 10.4; R-053 as amended twice)

Run once, before any real run: `PYTHONPATH=. .venv/bin/python scripts/t08.py probe --trials <scratch> --out <scratch>
--day 2026-11-14 --workers 3` on 628f7ff; exit 0; 920 trials lines to the scratch path. Setup (R-053 amended, item 5):
warm-up 24 days, design slice 8 days, five groups, 8 folds, 20 curve shuffles. Per seed, S̄ and its sd are the
group-axis mean and sd of `LSS_holder_own`, L̄ and its sd those of `LSD_holder_own`; "beyond" is mean > sd. The reading
is R-051's as amended, without the 80-launch floor (the one item 7 reads), then with it.

| Seed | Planted S̄ (sd) | L̄ (sd) | Launches | Reading (with floor) | Absent S̄ (sd) | L̄ (sd) | Launches | Reading (with floor) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3 | −0.010 (0.023) | +0.019 (0.026) | 71 | adds nothing (undecided) | −0.022 (0.029) | +0.017 (0.030) | 85 | adds nothing (adds nothing) |
| 4 | +0.010 (0.064) | +0.044 (0.064) | 79 | adds nothing (undecided) | −0.045 (0.023) | −0.011 (0.020) | 68 | adds nothing (undecided) |
| 5 | −0.027 (0.029) | +0.001 (0.022) | 75 | adds nothing (undecided) | −0.029 (0.035) | +0.004 (0.034) | 73 | adds nothing (undecided) |
| 6 | +0.002 (0.015) | +0.023 (0.017) | 79 | weak (undecided) | −0.015 (0.010) | +0.010 (0.005) | 64 | weak (undecided) |
| 7 | +0.087 (0.102) | +0.123 (0.102) | 67 | weak (undecided) | −0.018 (0.040) | +0.014 (0.046) | 85 | adds nothing (adds nothing) |
| 8 | −0.003 (0.080) | +0.033 (0.066) | 70 | adds nothing (undecided) | −0.020 (0.027) | +0.013 (0.039) | 68 | adds nothing (undecided) |
| 9 | +0.028 (0.049) | +0.036 (0.052) | 67 | adds nothing (undecided) | −0.051 (0.027) | −0.018 (0.032) | 63 | adds nothing (undecided) |
| 10 | +0.040 (0.080) | +0.061 (0.086) | 72 | adds nothing (undecided) | −0.021 (0.026) | +0.010 (0.022) | 79 | adds nothing (undecided) |
| 11 | +0.055 (0.048) | +0.091 (0.054) | 87 | adds something (adds something) | −0.020 (0.021) | +0.002 (0.025) | 66 | adds nothing (undecided) |
| 12 | +0.023 (0.042) | +0.055 (0.043) | 64 | weak (undecided) | −0.023 (0.038) | +0.010 (0.033) | 78 | adds nothing (undecided) |
| Mean | +0.020 (10 seeds) | +0.049 | | | −0.026 (10 seeds) | +0.005 | | |

The rule: P1 10 of 10 (at least 8), P2 +0.020 > 0, A1 0 (at most 2), A2 −0.026 < +0.020, G 1 (absent seed 6, L̄
+0.010 against sd 0.005; at most 1). Undefined seeds: 0 and 0. Every seed has 5 groups and 8 folds; S's fold-axis mean
is above 0 on 8 planted seeds and on no absent one.

Item 6's counts. Without the floor (item 7 reads these): planted 1 adds something, 3 weak, 6 adds nothing; absent 0,
1, 9. With the floor: planted 1 adds something, 9 undecided; absent 2 adds nothing, 8 undecided. Planted seeds with L̄
> its sd: 4 (6, 7, 11, 12). Power for item 7: 4 of 10 (with the floor: 1), below 5, so a real "adds nothing" is
reported with this power and goes to Ghost.

Reading. The paired control separates the arms on every seed's sign (planted L̄ above 0 on 10 of 10, mean +0.049;
absent mean +0.005), where R-051's raw criterion sees the planted trait on 1 seed in 10 and 6 planted seeds read as a
null: the criterion's sd over five groups (0.015 to 0.10) is as large as the effect. The absent arm's L̄ sits a little
above 0 (8 of 10 seeds, mean +0.005), so L̄ > 0 alone is a weak sign; L̄ > its sd held on 1 absent seed and 4 planted.
The synthetic seeds score 63 to 87 launches against the real 232, and their wallets' median past positions is 5
against the real uncapped 7; nothing here says the real run's power, only that the synthetic market's is under item
7's bar.

**Corrected 2026-11-16 (R-057 (2)):** the real uncapped 7 was a scratch count of 2026-11-13 with no command behind it; the rule as built gives 20 (quartiles 9 and 27), so the gap is synthetic 5 against real 20; the warm-up (24 days) and this power (4 of 10) stand, and the probe is not rerun.

## NR-F-17: T-07's power probe, seeds 3 to 12, 2026-11-14 (ROADMAP 10.5's trial; R-054 as amended twice)

Run once, before any real run: `PYTHONPATH=. .venv/bin/python scripts/t07.py probe --trials <scratch> --out <scratch>
--day 2026-11-14 --workers 3` on b5d476b; exit 0; 1,760 trials lines to the scratch path; it printed floor 2. Setup
(R-054 (2) and its amendments): warm-up 24 days, design slice 8 days, five groups, 8 folds, the per-cell floor 2
launches; arms absent, planted_top and planted_bot (each read on its own target only), real (reported only). Per seed
and target, S̄ and its sd are the group-axis mean and sd of `BSS_top_agg` or `BSS_bot_agg`; "beyond" is mean > sd. The
reading is "T-07"'s, without the 80-launch floor (the one the power reads), then with it.

**The calibration** (seeds 0 to 2, floor 2, frozen at b5d476b before any of seeds 3 to 12 ran): mean planted S̄ by sd

| sd | 0.5 | 1 | 1.25 | 1.5 | 1.75 | 2 | 4 | 8 | 16 | 32 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| top | 0.297 | 0.069 | 0.040 | 0.020 | 0.012 | 0.009 | −0.005 | −0.009 | −0.010 | −0.011 |
| bottom | 0.384 | 0.098 | 0.060 | 0.037 | 0.023 | 0.013 | −0.007 | −0.013 | −0.015 | −0.014 |

The first ladder (no 1.25 to 1.75) put no top rung in 0.01 to 0.06 and the worker stopped (J-115); on the second
amendment's ladder both targets take sd 1.5 (top 0.0195, nearer 0.03 than 1.25's 0.0405 by 3e−5; bottom 0.0368); no
midpoint was needed. The large-sd rungs give the null's offset, about −0.01 to −0.015.

**The probe**, S̄ (sd) per seed; the reading without the floor; real is top / bottom S̄; launches are the scored rows'
(the same in every arm):

| Seed | Planted top | Absent top | Planted bottom | Absent bottom | Real (top / bottom) | Launches |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | −0.056 (0.139) adds nothing | −0.038 (0.030) | +0.057 (0.022) adds something | −0.028 (0.019) | +0.193 / +0.459 | 85 |
| 4 | +0.011 (0.086) adds nothing | −0.006 (0.010) | +0.025 (0.039) adds nothing | −0.019 (0.010) | +0.118 / +0.377 | 94 |
| 5 | +0.017 (0.027) adds nothing | −0.011 (0.015) | +0.046 (0.007) adds something | −0.016 (0.013) | +0.217 / +0.408 | 89 |
| 6 | +0.027 (0.031) adds nothing | −0.010 (0.018) | +0.014 (0.076) adds nothing | −0.013 (0.018) | +0.179 / +0.495 | 85 |
| 7 | −0.033 (0.088) adds nothing | −0.026 (0.016) | +0.063 (0.019) adds something | −0.016 (0.013) | +0.243 / +0.461 | 75 |
| 8 | +0.040 (0.041) adds nothing | −0.022 (0.013) | +0.009 (0.053) adds nothing | −0.022 (0.014) | +0.240 / +0.399 | 79 |
| 9 | +0.013 (0.023) adds nothing | −0.019 (0.022) | +0.057 (0.061) adds nothing | −0.022 (0.017) | +0.134 / +0.300 | 85 |
| 10 | +0.032 (0.046) adds nothing | −0.048 (0.023) | +0.046 (0.038) adds something | −0.012 (0.016) | +0.167 / +0.380 | 84 |
| 11 | +0.026 (0.078) adds nothing | −0.050 (0.066) | +0.038 (0.016) adds something | −0.021 (0.030) | +0.155 / +0.453 | 97 |
| 12 | −0.028 (0.079) adds nothing | −0.036 (0.039) | −0.014 (0.118) adds nothing | −0.021 (0.033) | +0.213 / +0.331 | 78 |
| Mean | +0.005 (10 seeds) | −0.027 (10) | +0.034 (10) | −0.019 (10) | +0.190 / +0.406 | |

The rule, per target: A (absent seeds with S̄ > its sd, at most 2): top 0, bottom 0; P (the planted mean above the
absent): top +0.005 > −0.027, bottom +0.034 > −0.019. Both hold on both targets: **the probe passes**. Undefined seeds:
0 in every arm; every seed has 5 groups and 8 folds. No (fold, group) cell had training labels all equal (no
`equal_labels` in any line).

Counts without the floor (the power reads these): planted top 0 adds something, 0 weak, 10 adds nothing; planted bottom
5, 0, 5; absent 0, 0, 10 on each target. With the floor (seeds of 75 to 79 launches are "undecided"): planted top 0, 0,
7, 3 undecided; planted bottom 4, 0, 3, 3 undecided; absent 0, 0, 7, 3 undecided on each. **Power:** top 0 of 10, under
5, so a real "adds nothing" on the top is reported with this power and goes to Ghost; bottom 5 of 10, so a real "adds
nothing" on the bottom stands by its reading. The real arm reads top 9 adds something and 1 adds nothing (seed 11, S̄
0.155 under its sd 0.180), bottom 10 adds something (with the floor 6, 1, 3 undecided and 7, 0, 3 undecided).

**The real arm is the synthetic market's construction** (R-054 amended, 2): TKH-25 stops buying at a planted top time,
after which only selling arrives. Measured on seeds 0 to 2 (never 3 to 12): among cells after the planted top, new money
is 0 on 0.976, 0.972, 0.977 and `y_top` is 1 on 0.967, 0.968, 0.974 (before it: 0.18, 0.16, 0.20 and 0.18, 0.16, 0.15);
`y_bot` is 1 on about 0.80 after against 0.09 before. (b) with one aggregate beside momentum (the other four noise),
S̄ top / bottom on seeds 0, 1, 2: new money +0.056 / +0.002, +0.105 / +0.041, +0.130 / +0.079; cost distance +0.091 /
+0.080, +0.089 / +0.113, +0.103 / +0.114; holder concentration +0.016 / +0.390, +0.065 / +0.399, +0.032 / +0.381;
supply in profit and the unknown-basis share −0.03 to −0.005 on both. The top is carried by new money and cost distance,
the bottom by holder concentration. The features rebuilt from the market cut at t are identical at the sampled cells of
seed 99 (the truncation test), so this is the market's mechanism, not a leak; it says nothing of whether aggregates
carry anything on a real market.

Reading. The probe says the rule separates a known planted trait from noise on both targets, but at this setup the top's
planted trait (mean S̄ 0.0195 on calibration, 0.005 here) never clears its group sd (0.02 to 0.14): the criterion's sd
over five 2-launch-floor groups is larger than a 0.02 effect, as T-08's was (NR-F-16). The bottom, calibrated nearer the
aim, reads at 5 of 10. The power is the synthetic market's, at 75 to 97 scored launches and 2-launch cells, against
about 120 launches a cell on the real universe; it is not the real run's, and nothing was tuned on seeds 3 to 12.

## NR-F-18: Avalanche's C-Chain, its launchpad, one launch and the routes, 2026-11-15/16 (R-055)

Read from the session with no key, at most 2 requests a second: Avalanche's public RPC
(`https://api.avax.network/ext/bc/C/rpc`, chain id 43114) and the Avalanche Data API
(`https://glacier-api.avax.network`, unauthenticated), 862 requests from 2026-11-15 23:53 to 2026-11-16 00:08 UTC
(head block 100,430,779). Raw responses are in `/home/user/nr-data/avax/raw/`, outside git; every address and
number below is from one of them.

**Finding the launchpad.** Candidates were taken from chain data, then checked: (1) the new tokens of two 6-hour
windows (20,000 blocks each from blocks 86,480,000 (2026-05-27) and 92,410,779 (2026-08-09)), by the address each
new token's `OwnershipTransferred(0, owner)` names: 74 and 20 new tokens; the busiest owner, `0x7ae58cd5…` (64 in
May), is an account with no code calling `createClone` and `airdrop` (spam clones, no curve); the others own 1 to
3 each; `0x8315f1eb…` owns 1 in May. (2) The most active contracts of the last 1,000 blocks: DEX pairs, no
launchpad. (3) Two named from the web, checked on chain: `0x8315f1eb449dd4b779495c3a0b05e5d194446c6e` (from memory
as Arena's launch contract) is a bonding-curve launchpad (below); `0x501ee2d4aa611c906f785e10cc868e145183fce4`
(LFJ's Token Mill, per a third-party dashboard) had 100 transactions from 2025-06-13 to 2026-10-12. So the C-Chain
has one live pump.fun analogue, `0x8315f1eb…`, an EIP-1967 proxy (implementation `0x820d685ed07eb8651c56d9da69641626c8cdad83`)
deployed 2025-05-05 09:18 UTC (block 61,473,123) by `0x74917a7960a010862335d92b3ced199d779acfed`. Its shape (a
bonding curve, then an AMM pool against AVAX) matches Arena Launch's published description; that name is not read
from chain. A launchpad that writes no `OwnershipTransferred` would be missed by (1); none showed in (2).

**Launches a day.** Each launch has a token id in the create event, read at six creates:

| Create (UTC) | Token id | Launches a day since the row before |
| --- | --- | --- |
| 2025-05-22 08:34 | 26,327 | (about 1,550 a day from the deployment, if ids started at 0) |
| 2025-10-16 22:43 | 110,794 | 572 |
| 2026-05-05 18:03 | 112,883 | 10.4 |
| 2026-07-12 05:03 | 113,227 | 5.1 |
| 2026-08-18 21:36 | 113,366 | 3.7 |
| 2026-11-15 17:00 | 113,505 | 1.6 |

So R-045's six months (2026-05-06 to 2026-11-04) hold about 600 launches (ids 112,884 to about 113,488), if every id
is one launch (the three ids read in the 2026 rows are consistent with it; gaps were not checked). The launchpad's
own transactions (Data API, 6,000 rows, 2026-07-12 to 2026-11-15): 1,528 in July (from the 12th), 1,793, 1,883, 594
and 202 (November to the 15th); 4 of them move WAVAX out, the migrations, so about 4 of about 280 launches (1.4%).

**How a launch shows in logs.** The create (methods `0xa9b3f3e5` and `0x30f51a46`) deploys the token, whose first
log is `OwnershipTransferred(0, 0x8315…)`, and the launchpad logs `0x9d75ceea…` (12 words: the token id, two curve
parameters 232,210,432,401 and 901 the same in every create read, the creator, the token, and 10^28, a cap of 10
billion tokens of 18 decimals). No token exists at the create: a **buy** (`0x9fce6295`, AVAX sent as value) mints the
tokens to the buyer (`Transfer` from 0x0) and the launchpad logs `0xeb68657f…` (8 words: the caller, the token id,
the tokens in whole units, the AVAX in wei, then four words not read); a **sell** (`sell(uint256,uint256)`) burns them
(`Transfer` to 0x0) and logs `0x7c4bd1ad…`. The curve never holds the token and its AVAX is the launchpad's native
balance, so the curve's price is in the launchpad's events only; the event's caller may be a router or a smart
account, so the holder is the token transfer's own party. A fee goes to `0x0ab4def8…` through `0x98ddcaec…`
(`0x3d0ce9bf…`). Every token transfer is logged twice, as `Transfer` and as a second event `0xb8b26cb1…` with the
same topics and value. **Migration** comes in the buy that fills the curve: the launchpad mints 2.45 billion tokens
to itself and 250 million to `0x568289b3f3ba28042c5fc527b31cd37fa138e131`, wraps 503.14 AVAX, initializes a Uniswap V4
pool on the PoolManager `0x06380c0e0912312b5150364b9dc4542ba0dbbc85` (WAVAX and the token, fee 3000, tick spacing 200,
hook `0xe32a5d788c568fc5a671255d17b618e70552e044`), adds the liquidity through the PositionManager
`0xb74b1f14d2754acfcbbe1a221023a5cf50ab8acd` (its NFT minted to `0xf04b01e471cd32fdec2a638f89d9d29d9ac84542`),
renounces the token's ownership, and logs `0xdcc4fdba…` (token id, tokens, AVAX). Pool trades are the PoolManager's
`Swap` (`0x40e9cecb…`), filterable by the pool id (topic 1); its amounts are the swapper's and give the price directly.

**One launch measured as NR-F-12 measured one.** Two launches, each over its first 7 days (R-045 (c)'s *A*), through
the Data API's token transfers:

| | Migrated: LIKE, id 113,417, `0x614ed0c4ad48d3c38d0e401c728eafa20ac3ee31` | Dead: id 113,366, `0x5655f7c64c490ee6a946a991a7781cc4fd6afb1a` |
| --- | --- | --- |
| Created | first trade 2026-09-20 20:15:31 | 2026-08-18 21:36:43, first trade 13 s later |
| Migration | 2026-09-20 20:53:13 (block 95,778,714), 2,262 s after the first trade; pool id `0x196e1f84…a743160` | none |
| Transfers, transactions (7 days) | 2,858, 782 (2,944 to 2026-11-13) | 138, 138 (the last 2026-08-24 01:13) |
| Curve buys (mints), buyers | 132, 22 (plus the reserve's mint at migration) | 111, 13 |
| Curve sells (burns), sellers | 24, 9 | 25, 11 |
| Pool | 1,312 transfers to or from the PoolManager; 642 token transfers and 48 swaps in the 100 blocks after migration | none |
| Holders at 7 days (positive balance) | 556 of 751 addresses | 6 of 14 |
| Supply at 7 days | 10 billion (2.45 billion pooled, 250 million reserved) | 196 million |

No balance went negative in either (the transfers are complete). One pool swap read: 9.9 AVAX for 49,229,767 tokens,
2.01e-7 AVAX a token, against the swap's post-trade sqrtPrice of 2.045e-7. Failed transactions are not in either
route's transfers (NR-F-12's 74% failed on Solana is not counted here).

**The routes, as served.**

| | Public RPC | Data API (unauthenticated) |
| --- | --- | --- |
| History | `eth_getLogs` answered at every depth tried: block 1,000,000 (2021-04-07), and 4, 8, 16, 30 and 60 million blocks back (to 2024-01) | WAVAX's first transaction (2020-12-11, block 820); the launchpad's transactions to 2025-05; `startBlock`/`endBlock` filters work |
| Range | 100 blocks a `eth_getLogs` (about 106 s; 10,000 blocks took 10,587 s): "block range too large: total block range in this request exceeds the maximum of 100 blocks" (JSON-RPC -32602), at every depth, with or without an address | pages of 100 (address transactions, token transfers) |
| Rate | 61 of 756 requests (8%) HTTP 429 at about 1.8 a second, Cloudflare "error code: 1015", `Retry-After: 60`; every one served on a retry 1 to 2 s later; 39 of the 61 in one 200-request `eth_getLogs` loop | 106 of 106 HTTP 200 at about 1.8 a second; each response carries `x-execution-weight: 20` and no rate-limit header; no limit reached (documented: 6,000 units a minute, 1,200,000 a day, so 300 and 60,000 requests at weight 20, not tested) |
| Agreement | the token's `Transfer` logs in four 100-block windows: 3, 642, 136, 80 | the same four windows: 3, 642, 136, 80 |

**AVAX's USD price.** Uniswap v3's WAVAX/USDC pool `0xfae3f424a0a47706811521e3ee268f00cfb5c45e` (token0 WAVAX, token1
USDC `0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e` with 6 decimals, fee 500): 7 swaps in the 100 blocks from 2026-05-05
06:19 UTC at |ΔUSDC| / |ΔWAVAX| 9.2826 to 9.2869, and 17 from 2026-11-15 23:49 at 7.2987 to 7.3009; the swap's own
sqrtPrice gives the same price within 0.05% (it is the price after the trade). So the Swap event gives the price
directly, as amounts, with no transaction read (R-050 needed the pool's token balances); the Data API showed WAVAX at
7.29 USD the same evening.

**Reading.** Avalanche is free to read whole: every launch of the six months is a few hundred, so the universe is a
census, and R-045 (a)'s one 64 s window a day (about 0.0001 of a day's launches here) cannot be mirrored as written; a
rule for it is the ruling tier's (ROADMAP §6, "Avalanche's C-Chain"). The C-Chain's launches are about 1/30,000 of
pump.fun's and migrate about half as often (1.4% against 3%); the 2025 boom (about 570 a day) is outside R-043's
six months. The pool's LP NFT went to `0xf04b01e4…`, not to a burn address; whether liquidity can be pulled, which
decides R-049 (a)'s "rugged 0 by construction" here, is not read.

**Amended 2026-11-16: the cost measured (R-056 (4) step 7; it replaces the estimates above and NR-F-19's
restatement, which stand as written).** From `census.log` and the census's own checkpoint (`launches.jsonl`, whose lines
hold every response a launch was built from):

| | Estimated (NR-F-18; NR-F-19; the smoke run) | Measured |
| --- | --- | --- |
| The census's receipts (public RPC) | 85,000; 25,000 | **13,324** (held in the checkpoint: median 7 a launch, the three busiest 1,632, 782 and 738) |
| The census's pool reads (public RPC) | 8,000 `eth_getLogs`; 0 (in the receipts) | **55**: 5 migrated pools, each one `eth_call` of its position and 10 seeded `eth_getLogs` windows |
| The census's headers (public RPC) | a few a launch | not held; the one fetch invocation in `census.log` made 252 RPC requests for its 16 launches, 150 of them receipts, so 102 headers, 6.4 a launch, about 3,900 for 617 |
| The census's transfer pages (Data API) | 1,000; 1,100 | **at least 791** (one page a launch and one per 100 rows: 24,547 rows); 16 of 16 in the logged invocation |
| The census's create pages (Data API) | 100; 90 | not held (617 creates read once into `creates.jsonl`) |
| The census in all | 27,000; 30,000 | **about 17,300 RPC and about 900 Data API**; its seconds are not measured: `census.log` holds only the last invocation (16 launches, 268 s; frames 78 s); the invocations that read the other 601 left no line in it |
| Holders' histories (Data API) | 23,000; 1.55 an entry | **5,998** in **3,262 s** (1.84 a second), every status 200; 3,355 entries (1,096 wallets), 1.79 an entry; `count`'s bound at 2 pages an entry 6,710, under R-056's 40,000 |
| The quote (public RPC) | 55,000; 110,000; 300,000 | still running (2026-11-16) |

So the census and the histories took about 24,000 requests where about 50,000 were restated: a launch's transactions
are fewer than the pilot's 19 suggested (median 7 receipts, not 32), and its holders fewer (3,355 entries, not 11,500).

## NR-F-19: Avalanche's pilot, 2026-11-16 (R-056 (4) step 3; TODO 10.8)

Read from the session with no key through R-056's limiter (one lock per host, 2 a second, back-off doubling from
1 s): 1,913 requests, 1,851 to the public RPC (20 answered HTTP 429, about 1%, each served after its back-off) and 62
to the Data API (all 200). Raw responses are in `/home/user/nr-data/avax/pilot/raw/`, outside git; NR-F-18's
earlier responses (the launchpad's 6,000 transactions, the two launches' transfers) were reused. Launches: ids
113,366 (dead) and 113,411 to 113,428 (18 consecutive, created 2026-09-20 11:55 to 09-21 02:51 UTC, 113,417 the
migrated LIKE among them), each read to 7 days: the create's receipt and transaction, the token's Data API
transfers, and the receipt of every transaction holding one of them (1,361).

**The checks.**

| Check (ROADMAP §6, step 3) | Result |
| --- | --- |
| Fee side | Holds on all 732 trade events (504 buys, 228 sells). A buy's word 3 is 81 times its fees (words 6 + 8) within 10^6 wei on 499 of 499 buys outside a create; a sell's is 80 times its fees on 228 of 228. Against the Data API's internal transactions: a direct buy's value less its refund is word 3 (185 of 185); a direct seller receives word 3 less both fees (60 of 60); the AVAX sent to `0x0ab4def8d532fcf0302764d6a9bb2f4299550d66` is word 8 on 732 of 732, direct or routed. **Not as the decoder had it:** the 5 buys made in their launch's create transaction carry a creation fee of 0.25 AVAX (to 0 to 40 wei) inside word 3, paid to `0x160b4d8fe9d6fe1d10abd5e18097676948d288a5`, never the curve's. Fixed: `CREATION_FEE` left out of that buy's quote. |
| Curve total to migration | LIKE's buys less sells to the migration sum to 503.3918 AVAX by the old rule and 503.1417887873938 with the creation fee left out: the migration event's word 2 (503.1417887873938) to the wei. |
| One id one launch; the two create methods | Ids 113,411 to 113,428 contiguous, one token each (and 113,366's). Both methods log the same 12-word create event (words 1, 2 the same in all 19). `0x30f51a46` (15 of 19) takes two strings, name and symbol; `0xa9b3f3e5` (4) a third argument besides: a tuple of a list of 1 or 2 addresses (the creator among them), two equal token amounts (100 million, 50 million) and 60. Nothing is minted at either create and the launches' trades decode the same; what the third argument does (an allocation, a first-minute list) is not read. 5 of 19 creates carry a first buy (value 0.35 to 1.25 AVAX). |
| `dropped_no_quote` | 0 of 19: neither method names a quote token (the inputs' words 1 and 3 are 0 in all 19), so every launch is quoted in AVAX. |
| Matching and balances | Every one of the 732 events matched one mint or burn of its token id and amount in its transaction; no mint or burn was left without an event; no balance went negative (0 on 19 launches); the supply word (word 4) follows the trades before it on all 732, sells included. |
| Trades per launch, direct and routed | Over 7 days, the 18 consecutive ids: 0, 0, 1, 1, 1, 2, 3, 4, 4, 4, 4, 8, 8, 9, 13, 13, 156 (LIKE, to its migration) and 365: median 4, mean 33 (NR-F-18's "about 140 a launch" was one busy dead launch, 113,366's 136). 245 of 732 (33%) went to the launchpad directly, 487 through routers (`0x26a56f28…` 444). Transactions holding a transfer (each one receipt): 1,361 over the 19, of them 782 LIKE's and 366 and 138 for the two busiest dead launches; the other 16 had 75. |
| Pool swaps and the hook's cut | LIKE's pool (`0x196e1f84…a743160`, 7 days): 608 Swaps, one per transaction (no multi-swap). The hook logs `0x444083dc…` after each Swap (topics: the pool id, the swap's sender; words: the cut in currency0 and in currency1), the cut on the output currency (the token on a buy, WAVAX on a sell): 0.45% of it, paid by the PoolManager before the swapper's own take to the launch's creator (20 basis points, 315 of 316 buys) and `0x2cf3ea4e0396694877b61d8518edc81f1d40a353` (25 basis points on 244, or 22.5 with 2.5 to a referrer on 71). So the hook is a fee, not a liquidity hook. Multi-hop transactions (aggregators selling several tokens) settle by the end party. **The decoder withheld all 316 buys** (the cut's recipients are end parties too); fixed: the PoolManager's transfers after the hook's event adding up to its cut are taken out first. Now 590 of 608 kept: 18 buys withheld as ambiguous (routers `0x45a62b09…`, `0x1a1ec25d…`, `0x6131b5fa…`, `0xccc88a9d…` paying their own fee from the tokens bought); 75 kept with the holder's net not the event's (72 sells through routers taking a fee in tokens before the pool, `0xde9d7290…` 63). |
| Liquidity | LIKE's pool id over 7 days: Initialize 1, ModifyLiquidity 1 (the migration's add, 1.1177 × 10^24, salt 9,525, the position's id), Swap 608; no negative delta; 30 `eth_getLogs` windows of the pool id (any topic 0) returned the same 268 events as the receipts. Position 9,525's liquidity is still 1.1177 × 10^24 (2026-11-16). `0xf04b01e4…` is a Safe 1.4.1 proxy (171 bytes; singleton `0x29fcb43b…`; owners `0xcc70f848…`, the launchpad's owner, and `0xc169955d…`, the Safe's deployer; threshold 1; no module, no guard). Its nonce is 22 and all 22 executions are in 2025-12-11 to 2026-01-16 (the owners' whole transaction lists): token approvals, an added owner, and on 2026-01-16 `setApprovalForAll` on the PositionManager for `0x0817e1487d46ca7ed9390b369e8ec0d2b009d187` (a contract the launchpad's deployer made), still approved. That operator's whole history (73 transactions from 2025-11-20; 63 sent by the reserve `0x568289b3…`) is 65 ModifyLiquidity, all adds to the Safe's positions in 24 pools, none negative. No position NFT left the Safe (its 2,000 most recent rows, from 2026-07-24, hold the 4 mints 8,156, 8,623, 8,971, 9,525 and nothing else). So: **rugged 0 observed (LIKE's pool over its 7 days; 4 positions read; removal not excluded by construction)**: the Safe's owners or the operator can remove at any time. |
| Proxy | The launchpad is a UUPS proxy (EIP-1967 implementation `0x820d685e…`, admin slot 0; `owner()` `0xcc70f848…`). The owner's whole list holds 5 `upgradeToAndCall`: 2025-05-19, 07-02, 07-18, 09-16 and 12-12 (to the present implementation): none in the census window. |
| The hook's flags | `0x…e044`'s low 14 bits are `0x2044`: bits 13, 6 and 2, beforeInitialize, afterSwap and afterSwapReturnDelta, confirmed by the transfers above (a cut on the output after the swap, no liquidity callback). |
| The quote's coverage | 20 grid points inside the bounds (seed 56): 10 in Saturday or Sunday 02:00 to 06:00 UTC, 10 anywhere. A swap with \|ΔUSDC\| ≥ 100 in the 100 blocks from the grid second's block at 17 of 20 (quiet 8 of 10; 0 to 69 swaps a window). Finding the grid second's block by interpolation took 1 to 4 headers (4 windows started 16 to 205 s late): `eth_getLogs` rows carry no block time. The 1.5x continuity filter needs neighbours and was not tried. |
| Route agreement | The Data API's rows against the RPC's Transfer logs in the same 1,361 receipts: 3,837 and 3,837, 0 differing, 19 of 19 launches. 128 `eth_getLogs` windows of 100 blocks over 6 launches (half at random in a launch's 7 days, half at its rows): 7,053 and 7,053, 0 differing either way. Each token's `totalSupply` now equals the Data API's mints less burns, 19 of 19. The whole 7 days by `eth_getLogs` (about 5,700 windows a launch) was not read. |
| Ordering | (block, logIndex) unique on all 3,837 transfers; 5 seconds hold two or more blocks; time never falls in key order. |

**The decoders on the pilot's responses.** `arena.extract_launch` on the 19 launches, before the fixes: 732 curve
swaps (all matched, as by hand), LIKE's curve net 503.39 AVAX, 0 of 316 pool buys kept (`pool_holder_ambiguous`
316). After them: the same 732 curve swaps, LIKE's curve 503.1417887873938 AVAX, 590 pool swaps (18 withheld,
75 `pool_holder_net_differs`), and the frames of all 19 (1,322 swaps, 3,837 transfers) pass `check_token_market`.

**The census's cost, restated from these counts** (about 600 launches, about 8 migrated): the creates, about 90 Data
API pages and 600 receipts; transfers, about 1,100 pages (1.4 a dead launch, 30 the migrated one); receipts, one per
transaction holding a transfer, about 25,000 (32 a dead launch on average, 782 the migrated one). The pool's events
come in those receipts at no extra cost (the 30 windows agreed); reading them by `eth_getLogs` of the pool id instead
is about 5,700 requests a migrated launch, about 46,000 for 8, not ROADMAP's 8,000. So the census is about 27,000
requests, about 4 hours at 2 a second. **Holders' histories:** 919 receiving addresses over the 19 (828 distinct), 9.3
a dead launch and 751 the migrated one, so about 11,500 for the census and about 23,000 Data API requests at 2 pages
a wallet: under R-056's 40,000, so every holder, the count to be confirmed from the census's own transfers before the
first history request (its margin rests on the migrated launches, of which one was read). **The quote:** about 53,000
grid points at about 2 requests each (a header for the grid's block, one `eth_getLogs`, a second for the 15% with no
swap in the first), about 110,000 requests. NR-F-18's total of 150,000 becomes about 160,000, the quote most of it.

**Reading.** Nothing in the pilot stops the bulk fetch. The pool is not "rugged 0 by construction" (R-049 (a) does not
carry over): its liquidity sits with a threshold-1 Safe and an operator that can remove it, and none was removed in
what was read. The hook's cut is a 0.45% fee on the output, a fifth of it to the creator, so a creator earns from
every pool trade of its token.

## NR-F-21: Avalanche's census, descriptive counts, 2026-11-16 (R-056 (1); TODO 10.8 step 7)

Counted from the census's frames (8 batches, index `16df54beb64062e47e3b49a64d1229224435d2f49e7ed4e9d93199863a0fc73d`)
and `summary.json`, and the histories' `wallets.parquet`, by a scratch script outside git; no model, no harness score, no
T-07 or T-08 (R-051, R-056 (1)).

| Month (UTC) | Launches | Migrated | No swap in 7 days | Median swaps a launch |
| --- | --- | --- | --- | --- |
| 2026-05 (from the 6th) | 177 | 0 | 8 | 8 |
| 2026-06 | 122 | 0 | 4 | 8 |
| 2026-07 | 126 | 2 | 3 | 7 |
| 2026-08 | 84 | 1 | 12 | 5 |
| 2026-09 | 79 | 2 | 6 | 4 |
| 2026-10 | 25 | 0 | 2 | 6 |
| 2026-11 (to the 4th) | 4 | 0 | 0 | 8 |
| All | 617 | 5 | 35 | 6 (mean 20.0) |

- **Completeness (F-17):** ids 112,884 to 113,500, 617 present, 0 missing, 0 repeated; every create's receipt held one
  create; nothing left out of the frames (`left_out` empty in every batch).
- **Swaps and transfers:** 12,337 swaps (curve 9,288, pool 3,049; buys 8,065, sells 4,272); 24,547 transfers. Skipped
  events (the extract's counts): `pool_holder_net_differs` 468 (kept, the holder's net used, a note), `pool_holder_ambiguous`
  90 and `pool_multi_swap` 11 (withheld, their transfers kept), `liquidity_add` 2.
- **Migrations and liquidity (R-056 (3)):** 5 launches migrated (ids 113,208, 113,226, 113,373, 113,402, 113,417),
  each with its pool's 10 seeded `eth_getLogs` windows agreeing with the receipts (0 only in either). No negative
  ModifyLiquidity in any of the 5 pools over the launch's 7 days; 113,373's pool had 2 adds after the migration's and
  ends at 1.148 × 10^24, the other four at the migration's 1.1177 × 10^24. So `liquidity_pulls` 0 and **rugged 0
  observed (5 pools, removal not excluded by construction)**; no removal of half a pool (R-049 (e)'s mirror) to report.
- **Holders (R-056 (2), the rule `all`):** 3,355 entries (a buyer's first buy in a launch), 1,096 wallets, 713 entries
  `holder_sampled` (the Solana-matching stratum), 2,174 capped and 1,181 not.
- **Not counted:** dead and alive at 7 days and the end kinds. R-049 (b)'s rule (`neonrain.chain.ends`) needs each swap's
  USD worth (`q_min` 20 USD), so the AVAX/USD series, still being fetched; and `scripts/chain/label.py` reads only
  Solana's `day_NNN` windows and applies R-057 (1)'s pump.fun `contract` rule, which on this launchpad (the curve mints
  to each buyer) would label every curve buyer: an Avalanche labelling pass needs a ruling first.

**R-051's floors (R-056 (2)), counted before any model, on launches:** T0 1778084375, the market's `observed_until`
1794424325, S 189.1 days, so `split.folds` gives **11 folds** (at least 4). **617 launches** (at least 80); 417 created
after the design slice. By launches alive in each fold's test span (created before its end, `observed_until` at or after
its start), in TKH-14's groups (k 5, seed 0, key `avalanche:<launch_id>`), `min_launches` 10 is reached in:

| Fold | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Launches alive in the test span | 73 | 103 | 81 | 85 | 67 | 58 | 32 | 68 | 67 | 21 | 16 |
| Groups with 10 or more | 4 | 5 | 5 | 5 | 3 | 4 | 0 | 4 | 4 | 0 | 0 |

34 of 55 cells; every group has at least one. These are upper bounds: a cell's launches are those of its scored rows,
and T-08's rows (a wallet with at least 3 past positions, uncapped) and T-07's cannot be counted, since the histories'
rows are not decoded into the wallet's trades (`scripts/checks/avaxhistory.py` keeps them whole) and there is no quote
and no labels. Solana scored 561 of 4,664 launches capped (12%); at that share Avalanche would have about 74, under
80. **So Avalanche carries no trial now: undecided, not a null (R-056 (2)), not run.**

**Amended 2026-12-07 (TODO 10.8 step 7 (iii) and (v); R-058 and its three amendments; J-170; the text above stands as
written).** The AVAX/USD series is whole (`avalanche-quote-usd`: 54,722 of 54,722 points, 51,575 rows, 0 dropped,
largest gap 2,299 s), so the labelling pass ran once (`label.py --chain avalanche`, exit 0) and the scored rows were
counted. No model, harness score, T-07 or T-08 run.

- **The mint rule (R-058 (1), the amendment's item 1), recorded with the pass:** on the same 8 batches (index
  `16df54be…`), 6,392 mints, 6,382 paired with a curve swap, 10 exempted (5 migrations x 2, two in each migrated
  launch's pool second), 0 unpaired: the builder's count repeated exactly; nothing caught, no label added.
- **Dead and alive (R-049 (b)), 617 launches, all priced (0 `no_usd_price`):**

| Month (UTC) | Kept | Dead | Alive | Rugs: collapse | Rugs: insider dump | Rugs insider / not |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-05 | 177 | 177 | 0 | 0 | 2 | 2 / 0 |
| 2026-06 | 122 | 120 | 2 | 0 | 1 | 1 / 0 |
| 2026-07 | 126 | 125 | 1 | 1 | 5 | 6 / 0 |
| 2026-08 | 84 | 83 | 1 | 0 | 2 | 2 / 0 |
| 2026-09 | 79 | 79 | 0 | 2 | 2 | 1 / 3 |
| 2026-10 | 25 | 25 | 0 | 0 | 2 | 2 / 0 |
| 2026-11 | 4 | 4 | 0 | 0 | 0 | 0 / 0 |
| All | 617 | 613 | 4 | 3 | 14 | 14 / 3 |

- **Migrations:** 5, as counted above; the end kind `rugged` is 0 by construction, as on Solana. **Rugs on Avalanche
  are stated "insider set by create block"** (the amendment's item 2): 90 launches have a create-block buy, 0 have more
  than one create-block buyer, so on these batches the block reading's superset adds no buyer to any launch's set.
- **R-049 (e) on the design slice** (the first 30 days, 199 priced launches): collapse 0 (0.00%, outside 1% to 50%),
  insider dump 2 (1.01%, inside).
- **The scored-row count (step (v)),** `scripts/t08.py real --chain avalanche ... --reading lower|middle|upper`, once
  each, the floor `market.uncapped.launches`:

| Reading | Uncapped launches | Uncapped scored rows | Capped launches | Capped scored rows |
| --- | --- | --- | --- | --- |
| lower (marked trades only) | 190 | 244 | 479 | 1,619 |
| middle (reported, decides nothing) | 213 | 296 | 489 | 1,849 |
| upper (every unmarked leg a trade) | 278 | 629 | 507 | 2,161 |

  582 launches with an entry, 3,355 entries, 0 left out; no contract swaps. The lower bound (190) and the upper (278)
  are both at or over 80, so by the amendment's item 5 **the count returns to the ruling tier**: neither "undecided"
  nor a run; no fetch is ordered (item 6). The earlier estimate above (about 74 at Solana's share) was low: by the lower
  reading 190 of 617 launches (31%) are scored uncapped, against Solana's 12%. The per-group cell floor was not computed; it is built only
  if the ruling needs it.

## NR-F-23: T-08's second probe, seeds 13 to 22, 2026-12-22 (R-057 (2) 3; TODO 10.4)

Run once, after the real run: `PYTHONPATH=. .venv/bin/python scripts/t08.py probe --second --trials <scratch> --out
<scratch> --day 2026-12-22 --workers 3` on 8d8212c; exit 0; 940 trials lines to the scratch path. NR-F-16's setup but
for the seeds and the warm-up: 96 days, chosen by the median past positions alone (seeds 0 to 2: 13, 14, 15; the real
uncapped median 17), committed before these seeds ran (J-173). Columns and readings as NR-F-16's.

| Seed | Planted S̄ (sd) | L̄ (sd) | Launches | Reading (with floor) | Absent S̄ (sd) | L̄ (sd) | Launches | Reading (with floor) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 13 | −0.019 (0.042) | +0.006 (0.037) | 72 | adds nothing (undecided) | −0.016 (0.025) | +0.006 (0.014) | 65 | adds nothing (undecided) |
| 14 | +0.017 (0.013) | +0.048 (0.021) | 77 | weak (undecided) | −0.044 (0.023) | −0.020 (0.019) | 77 | adds nothing (undecided) |
| 15 | +0.136 (0.080) | +0.159 (0.074) | 74 | adds something (undecided) | −0.019 (0.017) | +0.007 (0.016) | 75 | adds nothing (undecided) |
| 16 | +0.060 (0.089) | +0.082 (0.091) | 55 | adds nothing (undecided) | −0.028 (0.059) | −0.002 (0.052) | 73 | adds nothing (undecided) |
| 17 | +0.001 (0.092) | +0.020 (0.098) | 81 | adds nothing (adds nothing) | −0.010 (0.031) | +0.006 (0.030) | 68 | adds nothing (undecided) |
| 18 | +0.043 (0.025) | +0.076 (0.038) | 86 | adds something (adds something) | −0.034 (0.023) | −0.005 (0.027) | 63 | adds nothing (undecided) |
| 19 | +0.038 (0.019) | +0.073 (0.021) | 76 | adds something (undecided) | −0.017 (0.026) | +0.022 (0.033) | 61 | adds nothing (undecided) |
| 20 | +0.021 (0.036) | +0.056 (0.042) | 56 | weak (undecided) | −0.017 (0.023) | +0.010 (0.029) | 83 | adds nothing (adds nothing) |
| 21 | +0.032 (0.027) | +0.049 (0.026) | 72 | adds something (undecided) | −0.039 (0.021) | −0.016 (0.016) | 71 | adds nothing (undecided) |
| 22 | +0.039 (0.053) | +0.068 (0.058) | 67 | weak (undecided) | −0.019 (0.042) | +0.012 (0.041) | 83 | adds nothing (adds nothing) |
| Mean | +0.037 (10 seeds) | +0.064 | | | −0.024 (10 seeds) | +0.002 | | |

The rule: P1 10 of 10, P2 +0.037 > 0, A1 0, A2 −0.024 < +0.037, G 0: **it passes**. No undefined seed; 5 groups and 8
folds each. Without the floor (item 7 reads these): planted 4 adds something, 3 weak, 3 adds nothing; absent 0, 0, 10.
With it: planted 1, 0, 1, 8 undecided; absent 2 adds nothing, 8 undecided. **Power 7 of 10.** L̄ is above its sd on 7
planted seeds and no absent one.

Reading. Longer histories sharpen the test, as they should. On this market a "weak" or better came on 7 of 10 planted
seeds and 0 of 10 absent ones (NR-F-16: 4 and 1), so the real "weak" looks more like a trait than like no trait. Three
limits: the absent arm is wallets with no trait at all, and has none of the real market's confounders (never-movers,
0.546 of the real scored rows; missing transfers; bots), any of which could also give a "weak"; the synthetic median
is still under the real one, and its π and trait size are chosen, not measured; ten seeds are few.

## NR-F-24: what the top-now and bottom-now labels hold, 2026-12-22 (TODO 10.5)

The design slice alone (30 days, in no test fold), counted after T-07's run, which it does not change. Nothing fitted.

| Cells | Count | Launches | `y_top` 1 | `y_bot` 1 | Both 1 |
| --- | --- | --- | --- | --- | --- |
| no new money in the hour, momentum 0 | 3,289 | 89 | 0.928 | 0.868 | 0.821 |
| new money, momentum not 0 | 1,002 | 307 | 0.742 | 0.661 | 0.605 |
| new money, momentum 0 | 138 | 65 | 0.804 | 0.870 | 0.732 |
| no new money, momentum not 0 | 125 | 20 | 0.624 | 0.328 | 0.216 |
| all | 4,554 | 336 | 0.875 | 0.807 | 0.754 |

By holder concentration's quintiles, lowest to highest, `y_bot` is 0.430, 0.788, 0.905, 0.953, 0.933: a token held by few
is a token nobody trades. Momentum's four quintile edges are all 0, so (a) has two bins in use, not five.
Limits: "no new money" stands for "no trade" and is not the same; the slice is the sample's first month; how much of
T-07's S comes from this is not measured, since that needs a refit.

## NR-F-25: what a top looked like, 2026-12-22 (TODO 10.6)

`scripts/probe/tops.py` on all 183 windows, design slice only; definitions in `scripts/checks/tops.py`, fixed before the run
(J-176). Medians over launches [quartiles]; amounts are shares of the supply held at the moment.

| | Top (139) | Bottom (134) | Ordinary prints (1,360 of the same launches) |
| --- | --- | --- | --- |
| seconds after creation | 23 [5, 74.5] | 102 [41, 434.5] | 26 [11, 55] |
| sold within 60 s after | 0.999 [0.734, 1.000] | 0.066 [0.000, 0.993] | 0.995 [0.696, 1.000] |
| of it in profit; at a loss | 0.410; 0.406 | 0.000; 0.000 | 0.297; 0.396 |
| sold within 300 s after | 1.000 | 0.678 | 1.000 |
| seconds until half is sold | 13 [5, 36] | 28.5 [6, 161] | 14.5 [7, 38] |
| sold in the 60 s before | 0.191 | 40.7 | 0.642 |
| bought in the 60 s before | 1.130 | 9.4 | 1.497 |
| holders | 12 | 4 | 11 |

Reading. These launches live and die in about a minute, and nearly everyone holding at any moment is out within the
next. "Overwhelming" cannot be a share sold afterwards: at every level from 0.1 to 0.8 tops and ordinary prints are within
0.05 of each other. The difference is before: at a top a fifth of the held supply has been sold in the last minute, at an ordinary
print two thirds. Some of that is by definition (sales lower a curve's price, so a top has had few). The before-shares at
a bottom are large because almost nothing is still held there.
Limits: 435 of 575 launches had under 20 prints and are not in it; the slice is one month; no test of significance is made.

## NR-F-26: what T-15's turn tops are, 2026-12-23 (TODO 10.9)

The live design-slice cells (1,224), described after the run with no model fitted. Medians [quartiles].

| | Turn top (188) | Turn bottom (85) | Neither (951) |
| --- | --- | --- | --- |
| price over its earlier high | 0.54 [0.21, 0.86] | 0.51 [0.29, 1.00] | 0.64 [0.34, 0.95] |
| within 20% of that high | 0.303 | 0.294 | 0.402 |
| lowest price of the next day over the price now | 0.81 [0.59, 0.91] | 1.01 [0.99, 1.07] | 1.00 [0.95, 1.00] |
| prints in the next day | 6 [2, 12] | 10 [4, 17] | 0 [0, 5] |

Turn-top rate by quintile, lowest first: age 0.146, 0.120, 0.096, 0.060, 0.332; holder concentration 0.240, 0.308, 0.128, 0.058,
0.070; supply in profit 0.073, 0.316, 0.253, 0.272, 0.098; new money 0.279, 0.127, 0.065, 0.143, 0.155. Rank correlation
with age: new money −0.77, unknown-basis share 0.61, concentration −0.38, supply in profit −0.12.

Reading. A turn top says "from here it falls, and does not first rise": useful to a holder, but not the top of the chart. The fall is
modest at the median (19%) and comes in a handful of prints, so a sale at the shown price may not be possible. Tokens held by
many, and with part of their supply in profit, fall more often than those held by a few.
Limits: one month; one-way tables, so nothing here says which feature adds beyond (a), or how much of T-15's S is a finer age.

## NR-F-27: what T-16's exit warning is worth, 2026-12-23 (TODO 10.9)

T-16's 3,812 scored live cells, its frozen models, no refit; medians over cells. "Rises" and "flat" are the day after t: the price goes over 5%
above, or never leaves 5% either way.

| Cells | Turn tops | Rises | Flat | Lowest price of the day | Last price of the day | Prints in the day | Price over its earlier high |
| --- | --- | --- | --- | --- | --- | --- | --- |
| all (1,099 launches) | 0.155 | 0.176 | 0.670 | 1.000 | 1.000 | 0 | 0.698 |
| highest fifth by (b) (385) | 0.365 | 0.294 | 0.341 | 0.913 | 0.926 | 4 | 0.652 |
| highest tenth by (b) (231) | 0.445 | 0.285 | 0.270 | 0.878 | 0.889 | 4 | 0.676 |
| highest tenth by (a) (268) | 0.344 | 0.419 | 0.242 | 0.766 | 0.802 | 9 | 0.839 |

(b)'s probabilities are honest: in its ten equal parts, the mean said and the rate seen are within 0.045 of each other (the highest says 0.448, sees
0.446). (a)'s highest tenth falls further at the median (0.766) but rises far more often: the holders mostly take out the tokens that
still jump. Four prints a day may not let a holder out at the price seen; no fill was simulated.
