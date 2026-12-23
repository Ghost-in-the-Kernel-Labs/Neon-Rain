# Neon Rain roadmap: holder thresholds, and the probability of a top or a bottom

**Name: Neon Rain** (Ghost, 2026-10-22). Repository: `ghost-in-the-kernel/neon-rain`, private (R-011).

**Status: in force with R-041** (2026-11-12), replacing the roadmap of 2026-10-22; drafted by Claude Fable,
reviewed by the coordinator. On 2026-11-12 Ghost ended the equity
direction ("We are looking at minds", `docs/VISION-EVALUATION.md` §10, answer 15; J-092) and made the on-chain
holder-behaviour direction of R-040 the project. This file is written from `vision.md`, VISION-EVALUATION.md
(§10 is Ghost's word; §9 the advisor's read) and R-040, which R-041 supersedes. Where it states a number from the literature it names the
source; where it states an estimate it says so. Nothing about tokens has been measured yet; phase 8 measures.

This is a plan, not a decision log. Phases 0 to 3 are built and stand below as their record. When a phase is
built, its section shrinks to a header naming the decisions it produced and what is left (P-06), and the
decisions live in `theGhost.md`. The three questions §10 left open were answered on 2026-11-12 (R-041):
phase 4 closes unfinished, the feed carries cohort totals only, the old data repositories are a frozen archive.

---

## 0. The product, in four sentences

For a small token in its discovery phase (under 5,000 holders, traded on DEXes; R-040 as amended), Neon Rain
gives at each moment the probability that the current price is the top, the probability that it is the bottom,
and a probability distribution over the price levels at which the top and the bottom will come. Its inputs are
not the chart: they are each holder's thresholds, a sell point above its cost and a breakpoint below it,
estimated from what that holder did on comparable tokens before, weighted by the supply it holds; a non-LLM
neural network turns them into the probabilities. Two users read the output: a human trader, as bars over the
price graph, and an LLM-powered program, as a feed it takes as inputs to its own decisions. Every prediction is
written to a ledger before its outcome exists and scored afterwards against both what the holders then sold and
whether the price topped, through a harness frozen before the first model.

The thesis to hold: **a harness that cannot be fooled, and whatever holder psychology turns out to add under
it.** The thesis to test, not to assume (Ghost, VISION-EVALUATION §1.4): that a prediction grounded in holders'
behaviour is more actionable than one read from the chart. The thesis to refuse: a calibration curve that looks
good. The honest result may be that a wallet's own history adds nothing over its cohort, or that threshold mass
adds nothing over a barrier scaled by volatility; each is a result, written up as one.

---

## 1. What is settled: facts the roadmap stands on

F-01, F-03, F-04, F-05, F-06 and F-09 were the equity plan's; they are closed with it and their numbers are not
reused. F-02, F-07 and F-08 stand and are restated. New facts run from F-10.

- **F-02** Random k-fold on overlapping labels leaks; walk-forward with purging and an embargo is the remedy
  (López de Prado, *Advances in Financial Machine Learning*, 2018, ch. 7 and 11). It binds harder here: a top
  over a horizon *H* is a label over a window, and windows at neighbouring moments overlap almost entirely. The
  effective sample is tokens and episodes, not moments (VISION-EVALUATION §9.4). Held by R-005, carried.
- **F-07** The session's shell reaches PyPI, GitHub and the hosts Ghost allows; every other host is refused
  (NR-F-01, J-004; `data.nasdaq.com` allowed for WIKI, J-042). Implication: the chain's access route is a host
  Ghost adds, and its reachability is phase 8's measurement.
- **F-08** No CI and no local machine (R-003). Implication: ingestion and the forward study run in cloud
  sessions or on a service Ghost approves; which is phase 8's and phase 16's question, not an assumption.
- **F-10** A public chain shows what equities hide: every holder, every swap with its wallet and its price, so
  a cost basis and a history of exits per holder can be computed (R-040). The ledger needs no licence. **The
  route that reads it does:** RPC providers, indexers, query services and public datasets each carry terms, and
  some limit commercial use or redistribution (VISION-EVALUATION §3).
- **F-11** Holders sell winners sooner than losers, and behave by reference to what they paid: the disposition
  effect (Shefrin and Statman 1985; Odean 1998), prospect theory (Kahneman and Tversky 1979). This is why a
  threshold relative to cost basis is a reasonable thing to estimate.
- **F-12** In equities, cost-basis overhang is known to slow a move, not to reverse it (Grinblatt and Han 2005;
  Frazzini 2006). It makes a top only if new demand fails to absorb the selling. Implication: threshold mass is
  half the equation; the rate of new money is the other half and has no model yet (VISION-EVALUATION §9.2).
- **F-13** A realized sell multiple is the smaller of what the wallet wanted and what the token's path allowed,
  and it exists only for positions that were sold. Averages of observed exits are biased twice: by censoring
  (held positions leave no exit) and by the path (a wallet "sells at 4×" only on tokens that reached 4×).
  Survival analysis, conditioned on the multiple reached, is the tool (VISION-EVALUATION §5.1, §9.1).
- **F-14** A probability is scored by a proper scoring rule and a reliability curve: the Brier score for an
  event, the log score or CRPS for a distribution (Gneiting and Raftery 2007). Implication: the harness's
  metrics are these, with dispersion; accuracy alone is refused.
- **F-15** Chain history does not fit the project's stores. WIKI fit in git repositories of 100 MB files
  (R-016); one launchpad's swap history will not, and a full archive of a chain such as Solana runs to hundreds
  of terabytes (an estimate, VISION-EVALUATION §3). Implication: a storage decision before the first fetch.
- **F-16** On an account-based chain one actor holds many addresses, and funding-source and co-spending
  heuristics recover some of them with error (Meiklejohn et al. 2013 for Bitcoin; funding lineage is the
  account-chain analogue). No source is cited for their error on launchpad tokens; phase 12 measures it.
- **F-17** Most launches are expected to die or be rugged within days. No measured rate is cited; it is the
  expectation behind "the universe is every launch, the dead included" (NR-F-03's lesson), measured in phase 10.

---

## 2. Principles carried from Suite Builder and Katana

Each is a rule the project enforces by a test or a document, not advice. P-12 is reworded; the rest stand.

- **P-01 The oracle before the thing it checks.** The crypto harness is adversarially tested and frozen before
  any model is fitted, the pooled hazard of 10.4 included (R-002's rule, carried by R-041).
- **P-02 Goldens are the only definition of done for a refactor.** A change not meant to change results lands
  as its own commit with every golden identical (R-002, HAR-14). The equity goldens stay held too.
- **P-03 Findings before claims.** A bias, a leak, a baseline the model failed to beat: each is in
  `docs/FINDINGS.md` before any result that depends on it is reported.
- **P-04 One shape until it is proven.** One network, one horizon, one chain family at a time, until the
  network beats the baselines on held-out tokens (R-009, R-037). The chains are Solana and the EVM chains
  Ethereum and Avalanche (R-041, amended): everything is chain-neutral from the start, T-08 runs on Solana
  first, and the EVM chains come one at a time, Avalanche's C-Chain first and then Ethereum, through one EVM
  adapter that Ethereum reuses (R-055, which amends R-041's "together, after T-08's answer"; Avalanche's plan is
  §6, "Avalanche's C-Chain").
- **P-05 Decisions numbered, with supersession checked by a test.** `test/test_ghost.py`.
- **P-06 Plans shrink into decisions.** A built phase becomes a header.
- **P-07 Every number has a trials line and a dispersion.** No score is reported without the count of trials
  behind it (R-005) and its spread across time folds and held-out token groups (R-014's rule).
- **P-08 One canonical word per concept.** `docs/GLOSSARY.md` gains a term before its first use in code: sell
  point, breakpoint, cost basis, top, bottom, threshold mass, actor, cohort, comparable.
- **P-09 The routing table is the front door.** `CLAUDE.md` is a table from task to the two to five files.
- **P-10 Ratchets only where there is debt.**
- **P-11 Proven by a run, not on paper.** An input family is in the model when its ablation ran through the
  harness and its trials line exists.
- **P-12 No model client in the pipeline.** The news scorer is closed with the equity phases, so nothing under
  `neonrain/` imports a model client at all. An LLM is a user of the feed, outside the repository's pipeline.
- **P-13 Nothing proprietary or licence-restricted enters git**, and no chain data: nothing the data can be
  read back from (R-006; CLAUDE.md, "Market data never enters this repository").
- **P-14 The agent's environment is a first-class deliverable.** One commit in eight and a pass per phase
  (R-012); mutation-tested checks (R-015); dependencies read before they come in (R-038); tokens spent at the
  cheapest tier the gate can check (R-039).
- **P-15 No order is ever placed from this repository** (R-013). A feed another program trades on is not an
  order from here; what it is in law is phase 17's question.

---

## 3. Architecture

### 3.1 The pipeline

```
access route (terms checked, 8.1)  →  chain store (outside git, 8.3)  →  universe: every launch, the dead included
                                                                               ↓
swaps, transfers, pools  →  actors (clusters, labels, 12)  →  positions: cost basis per actor, exits, censoring
                                                                               ↓
comparables (age, liquidity, market cap, as of the trade)  →  thresholds: sell-point and breakpoint
                                                               distributions, shrunk to the cohort (14)
                                                                               ↓
token state at t: threshold mass per price bin, weighted by supply held · new money · pool · rug-risk (13)
                                                                               ↓
crypto harness (targets · split · scoring rules · trials)  ←  baselines (11)  ·  the network (15)
                                                                               ↓
prediction ledger (append-only, written before the outcome)  →  the feed (trader's bars · program's API)
                                                                               ↓
                                              scoring after H: realized selling, and whether the price topped
```

Each arrow is a pure function of what is to its left plus a time; nothing reads the clock except ingestion
and the forward study. Every input cell carries the latest time of anything it was computed from, and the
harness refuses a cell that knows anything from on or after its own time (HAR-12's rule, carried).

### 3.2 The output, exactly

Definitions follow VISION-EVALUATION §2 and Ghost's answer 12. For a token at time *t* with price *P_t*, in USD
through its pool's quote asset, and a horizon *H*:

- The **top** is the highest price in (*t*, *t*+*H*], the **bottom** the lowest.
- **P(top now)** is the probability that the top is at most *P_t* × (1 + ε); **P(bottom now)** is the mirror.
- **The level distributions:** over bins of log price, each a fixed fraction of *P_t* wide (answer 7: "ok for
  now"), the probability that the top lands in each bin above *P_t*, and the bottom in each bin below. Shown
  per bin and cumulative from *P_t* outward (answer 6).
- **The selling beside it:** per bin, the share of supply held at *t* that the model expects holders to sell
  if the price reaches it. Ghost's top (answer 12) is the range of levels where that selling becomes
  overwhelming; what "overwhelming" is in numbers comes from data (step 10.6), not from this file.
- **The picture: Ghost's instantaneous heatmap (R-061).** At *t*, one column centred on *P_t*: a gradient bar up
  and a gradient bar down from it. Each bar is the sum of one sub-bar per wallet holding the token at *t*, weighted
  by the share of the token it holds; the sub-bars are the mathematics, not drawn. A wallet's sub-bar ends at its
  sell point, read at a fixed probability of 50%: the median of that wallet's past exits on similar tokens (up, its
  take-profit multiple of cost; down, its loss exit). The bar's shading is where the weighted sub-bars end (the sell
  walls); the column runs from the predicted bottom to the predicted top, and *P_t* is marked at its place in that
  range: 70% of the way to the top shows 30% of the column above the price and 70% below.
- **Both are tracked over time.** The sequence of predictions for a token is itself kept (answer 12: "through
  them, the models representation of the world can be created"); the ledger of §3.4 is that record.

Each prediction is resolved twice (answer 12, as proposed with it): by the price (did the top fall where the
distribution said) and by the selling (did holders sell what the model said, where it said). The word
"probability" is used in the product only once calibration holds on tokens the model never saw (answer 9).
*H*, ε and the bin width are Ghost's (VISION-EVALUATION §2); the defaults proposed are in 9.2.

### 3.3 The inputs: thresholds from comparable-token histories

Per §10, answers 1 to 11:

- **Actor, not address.** Positions, cost basis and history are per actor (phase 12's clusters); a clustered
  actor counts once.
- **Cost basis** is the quantity-weighted average cost of what is held. A partial sell lowers the quantity and
  leaves the average; a transfer among an actor's own addresses carries its basis; tokens received with no
  purchase have an unknown basis and are counted apart, never priced (answer 5; VISION-EVALUATION §4.5).
- **What a sale says.** A partial sell above average cost is confirmed profit-taking: the holder is in its
  selling range, observed and no longer projected. A sell below average cost is loss-cutting, an observed
  breakpoint. An actor that buys and sells the same token repeatedly is a swing trader, marked and modelled
  apart from holders with one exit (answer 5).
- **Comparables.** A past position informs this one by how close its token was, measured as of the past trade
  and never today: age since launch weighted most, pool liquidity second, market capitalization third, all in
  logs (answer 1). A similarity-weighted set, not the single closest (answer 2).
- **Distributions, kept to the end.** A sell point and a breakpoint are each a distribution of exit multiples
  of cost, never one number (answer 3); the breakpoint shown is the median loss exit (answer 4). They are fitted
  as survival records (F-13): every position, held ones included, conditioned on the multiple its token reached.
- **Shrinkage to the cohort.** An actor's own distribution is weighted *n* / (*n* + *k*) against its cohort's,
  *n* its count of comparable positions, *k* set by a trial (answer 10). If a wallet's own history adds nothing
  (T-08), the weight is zero and the model is a cohort model (answer 11).
- **Exclusions.** The denominator is supply held by actors: liquidity pools, burn addresses, the token contract
  and bridges excluded; exchange custody excluded and stated (answer 8). Loss exits from tokens whose liquidity
  was pulled are marked and kept apart: the wallet could not sell (answer 4). A holder past its breakpoint and
  still holding is shown apart, not counted as pressure (VISION-EVALUATION §5.3).
- **Threshold mass** is the result: per price bin, the supply-weighted mass of sell points (above) and
  breakpoints (below), with the share scored from an actor's own history and the share from its cohort beside it.

### 3.4 The prediction ledger and the feed

**The prediction ledger** is append-only: token, time, horizon, the two instantaneous probabilities, the two
level distributions, the expected selling per bin, the model's weight hash, the input snapshot's hash, and the
harness version, written before the horizon elapses; a script appends each resolution after. It is Katana's
proof ledger pointed at this kernel: what was known, when, and what was claimed from it. `docs/LEDGER.md` holds
its schema; the news ledger's schema there is closed. The ledger is derived from chain data, so it lives in the
store of 8.3, never in this repository; what is committed is its scores (CLAUDE.md, "Two rules"; J-032).

**The feed** serves what the ledger holds and nothing else: a prediction is ledgered before it is served. One
schema, versioned, for both users: the trader's view draws it as bars over the price graph; the program reads
it as records, each carrying its calibration status so a program cannot take an uncalibrated number for a
probability. **The feed carries cohort totals only;** per-wallet thresholds stay internal to the model (R-041: a
per-wallet breakpoint map is a tool for hunting holders, against phase 17's position; VISION-EVALUATION §9.5).

### 3.5 The network

One network (R-009): the multilayer perceptron of R-037, its shape carried and its four equity heads replaced.
Input: the token-state row at *t*: threshold mass per bin on each side, the own-history share, the confirmed
profit-takers' and swing traders' shares of supply, supply in profit, unknown-basis share, the rate of new
money, pool liquidity, age, recent volatility, the rug-risk score. Heads: P(top now), P(bottom now), and one
distribution over bins on each side. Pooled across tokens; proper-scoring losses; early stopping and any
calibration map fitted on the walk-forward validation fold only, never on test. A windowed or attention shape
stays refused until this one has beaten the baselines (R-009). PyTorch is the CPU-only wheel Ghost approved,
entering through R-038's review (J-086, J-091).

### 3.6 Module layout

`docs/modules.json` says what each module is for and what it may import; `test/test_modules.py` refuses anything
else. A new module is a decision; the layout below is proposed, fixed in 8.4 with "this repository or a sibling".

| Module | Purpose | May import |
| --- | --- | --- |
| `neonrain/chain` | readers of the chain store: launches, swaps, transfers, pools, with the time cut | nothing of ours |
| `neonrain/actors` | clusters, labels, positions and cost basis per actor | `chain` |
| `neonrain/thresholds` | comparables, the survival fit, shrinkage, threshold mass | `chain`, `actors` |
| `neonrain/audit` | the manipulation audit and the rug-risk score | `chain`, `actors` |
| `neonrain/tokenharness` | targets (top, bottom, selling), splits, scoring rules, trials | `chain`, `harness` (functions that fit unchanged) |
| `neonrain/tokenbaselines` | climatology, barrier, momentum, supply in profit (the equity `baselines` stays frozen) | `tokenharness`, `chain` |
| `neonrain/models` | the one network, liftable one way (R-025) | nothing of ours |
| `neonrain/training` | trains the network and runs it through the harness | `models`, `tokenharness`, `thresholds`, `audit` |
| `neonrain/ledger` | the prediction ledger's writer, reader and scorer | nothing of ours |
| `neonrain/feed` | serves ledger rows in the feed's schema | `ledger` |

Rules: **MOD-01** no module imports a model client (P-12). **MOD-02** the harness never imports `models`,
`baselines`, `training`, `thresholds` or `audit` (the referee does not read the players' code). **MOD-03** no
module imports a broker, wallet-signing or order client (R-013). **MOD-06** stands (R-025). The equity modules
(`universe`, `features`, `targets`, `harness`, the equity baselines) stay as they are, frozen, their tests green.

### 3.7 What is deliberately not built

No equity model, no news scorer, no equity data agreements (answer 15). No trading, no wallet that signs
(R-013). No chart-pattern features beyond the baselines they are measured against. No architecture search
before a win (R-009). No per-wallet output in the product (R-041, §3.4). No EVM adapter before T-08 has
its answer on Solana (P-04) was R-041's order; R-055 starts Avalanche's plan and measurements before it, and whether
Avalanche's adapter is built before T-08's answer is the ruling tier's (§6, "Avalanche's C-Chain"). No notebook as a source of truth (R-001). No CI (R-003).

---

## 4. Meta-architecture: what holds the project together for a person and an agent

| Document | What it holds | Test |
| --- | --- | --- |
| `theGhost.md` | every decision, numbered | `test/test_ghost.py` |
| `docs/ROADMAP.md` | this plan; shrinks as phases close | |
| `vision.md`, `docs/VISION-EVALUATION.md` | the vision, its evaluation, Ghost's answers (until R-041 holds them) | |
| `docs/HARNESS.md` | the equity harness contract, HAR-01 to HAR-14, frozen | `test/test_harness_doc.py` |
| the crypto harness contract (9.1) | its invariants, numbered in their own series | its own doc test |
| `docs/LEDGER.md` | the prediction ledger's and the feed's schemas | `test/test_ledger.py` |
| `docs/FINDINGS.md` | biases, leaks and failures, NR-F-12 onward, before the result they qualify | `test/test_results.py` |
| `docs/RESULTS.md` | every reported number: mean, dispersion, trials line, findings cited | `test/test_results.py` |
| `docs/GLOSSARY.md` | one word per concept | `test/test_glossary.py` |
| `docs/AGENT.md` | the agent's environment: contract and ratcheted metrics | `test/test_metrics.py` |
| `docs/JOURNAL.md` | what happened while the work was done, fixed fields | `test/test_journal.py` |
| `docs/modules.json` | modules and their imports | `test/test_modules.py` |
| `data/MANIFEST.md` | every dataset and extract: source, route, terms, fetch command, hash | `test/test_manifest.py` |
| the trials file | every evaluation run (the equity file is closed, kept; a new one for tokens, 9.5) | `test/test_results.py` |
| `TODO.md`, `docs/DONE.md` | the open items in order; the done ones | `test/test_todo.py` |
| `CLAUDE.md` | the routing table | mandatory-context word count in `AGENT.md` |

The doc tests are plain `pytest` files with no fixture beyond the repository; `scripts/precommit.sh` runs them,
the unit tests, the import rule and the mutation score, and prints a line the agent quotes in the commit.

---

## 5. The navigation tithe

Every eighth commit is a tithe (R-012): no result changes, the agent's environment improves. Every phase ends
with a tithe pass, one agent in one session following `docs/rules/tithe.md`: re-measure `docs/AGENT.md`, fix
what agents ran into, and score the phase's debriefs against the routing rows (R-023). Targets are as re-based
(R-024, R-027, R-031) and move only by a decision.

| Metric | Target | Why it matters to the agent |
| --- | --- | --- |
| Mandatory context (words) | < 1,400 | every task pays it (R-027) |
| Fast loop (s) | < 60 | unit and doc tests, no data, no model; run after every edit (R-060) |
| Full check, `precommit.sh` (min) | < 10 | paid before every push while there is no CI (R-003) |
| Largest source file (lines) | < 400 | fits a read without paging |
| Files a routing row opens | ≤ 5 | first five reads decide the task |
| Decisions without `See also` | 0 | links find what grep misses |
| Results without a trials line | 0 | P-07 |
| Results without dispersion | 0 | R-014 |
| Datasets without a manifest line | 0 | R-006 |
| Docs lines per source line | < 1.5 | records left out (R-024) |

The first tithe pass of the new direction (8.6) also moves the equity rows of `CLAUDE.md` out of the mandatory
context: a frozen record should cost a reader nothing until it is opened.

---

## 6. Phases

Each phase has steps; each step has a check that fails before the work and passes after; each phase names its
Check and its trials, records its decisions and ends with a tithe pass. Durations are estimates for one engineer
working with agents in cloud sessions. Phase numbers are never reused: the on-chain phases R-040 named O1 to O4
are phases 8 to 17 here (O1: 8 to 11; O2: 12; O3a: 13; O3b: 14 and 15; O4: 16 and 17).

### Phases 0 to 3: the record (built 2026-10-22 to 2026-10-30; `docs/DONE.md` has each item)

**Phase 0, founding** (J-001 to J-012, J-036 to J-038). The documents and their tests; R-001 to R-016.
Reachability measured: every market-data host refused, PyPI and GitHub open (NR-F-01, J-004), which produced
the two private data repositories (R-016, superseding R-010) and the artifact store by content hash (J-038).
The lock compiled once and installed only from it (R-017, R-018). `precommit.sh` with the mutation gate (R-015).

**Phase 1, the equity harness, frozen** (J-013 to J-018, J-026, J-029 to J-033). `neonrain/harness/` to
`docs/HARNESS.md` HAR-01 to HAR-14: the synthetic market with a planted edge, the four horizons' targets, the
walk-forward split with purge and embargo crossed with held-out ticker groups, costs on every trade (R-021),
accuracy, IC, Sharpe and the deflated Sharpe with dispersion on both axes, the trials file, the stamp check
that makes look-ahead a refusal. T-01 answered: a zero-edge strategy's deflated Sharpe sits in its noise band
over 100 seeds. Eleven adversarial tests, each red on its break; the metrics mirrored blind, which uncovered a
leak by agreeing (J-018). Frozen with goldens (J-032). What the phase taught: every step found the contract
imprecise, and the fix was the document before the code (J-013 to J-018).

**Phase 2, real data** (J-039 to J-069). Quandl's WIKI prices, public domain, 1998-01-02 to 2017-11-07 (R-026),
staged by Ghost and hash-checked before any read (J-042, J-053); a point-in-time universe of 1,000 names; four
feature families, sixteen features, each stamped, rank-normalized per day; the feature table rebuilt byte for
byte from the artifact store (J-068). Found: WIKI holds no name that left before 2014-04 (NR-F-03), stops
adding names (NR-F-04), marks no delisting (NR-F-06) and decays at its end (NR-F-07); the survivor-only bias
has a sign and a size (NR-F-09). Every result is reported for two periods apart (R-026).

**Phase 3, baselines, frozen** (J-071 to J-085). Zero, 12-1 momentum, 1-month reversal and a LightGBM tree with
hyperparameters chosen blind (R-034), each through the frozen harness, both periods apart (R-032); goldens held
by hash (R-036); `docs/RESULTS.md`'s first table. T-02 answered. Found: the zero baseline's portfolio is the
tie-break's book (NR-F-10); the tree's IC is +0.014 to +0.032, positive at every horizon in both periods, no
baseline has a deflated Sharpe above 0.12, and the expectation written before the runs (an edge at short
horizons only) was missed and recorded as such (NR-F-11).

### Phase 4, and the equity phases 5 to 7: closed

**Phase 4 (the network against the tree)** was opened (J-086): the shape decided (R-037), the PyTorch CPU wheel
approved, the dependency and token postures adopted (R-038, R-039; J-087, J-091). Step 4.0 and the network
itself were not built; T-03 was not run. **Phase 4 closes unfinished** (R-041): its question is the one Ghost called
reinventing the wheel, and its three weeks buy nothing the new direction uses. **Phases 5 to 7** (news, the news-augmented model, the equity forward test) are closed by answer
15: the feed, the scorer (R-008), the calibration set and T-04 and T-05 are not built, and the data agreements
sought for them are dropped. The equity record's honest last line is NR-F-11: the tree is the bar, unbeaten
because unchallenged.

**What carries over:**
- the harness discipline (R-002, R-005, R-014, HAR-09's trial count, HAR-12's stamps, HAR-14's goldens), and
  much of the code that is not about equities: fold construction, purge and embargo, group hashing, dispersion,
  the trials file and config hash, the golden machinery. The crypto harness copies the rules and reuses code by
  import or by copy as 9.1 decides; the equity harness itself is not touched (R-040);
- the network's shape (R-037) and its home (R-025), and the PyTorch CPU wheel's approval and review route;
- the decision record, the journal, the findings register, the glossary and their tests;
- tithes (R-012), mutation testing and the blind mirror (R-015), the supply-chain posture (R-017, R-018,
  R-038), the token posture (R-039), cloud only (R-003), nothing proprietary in git (R-006).

**`neon-rain-data` and `neon-rain-artifacts` are kept as a frozen archive** (R-041: the goldens and
`docs/RESULTS.md` are reproducible only from them); nothing new is written there
except the access-terms record of 8.1, which D-001 places in `neon-rain-data`.

### Phase 8 (O1): the ground (about one week)

8.0 **R-041** (done 2026-11-12): records §10, supersedes R-040 and the equity decisions R-004, R-007 and
    R-008; R-016 stands for the archive, and chain data's store is 8.3's.
8.1 **The chains and their access routes.** Solana first, then Avalanche's C-Chain, then Ethereum, through one
    EVM adapter that Ethereum reuses (R-041, amended; the order R-055's); a route chosen for each family. The ledger needs no licence; the route's terms are read for
    commercial use, redistribution and derived products (a feed is one), and the reading is recorded in
    `neon-rain-data`'s theGhost.md (D-001's rule, reworded as VISION-EVALUATION §3 proposes).
    *Check:* the record names the route, the terms' date and each clause relied on; Ghost has accepted it.
8.2 **Reachability.** The route's host on Ghost's allowed list; one launch's swaps fetched and counted from the
    session. *Check:* a finding in `docs/FINDINGS.md` beside NR-F-01: reachable or refused, with the volume and
    the time one token's history cost.
8.3 **The storage decision** (F-15): object storage, or a query service as the source of truth with only
    extracts stored; where extracts, model weights and the prediction ledger live; how an extract is named by
    hash and listed in `data/MANIFEST.md`; and where ingestion and the forward study run, since both need a
    schedule beyond a cloud session (R-003; F-08), decided once one launch's volume is measured (8.2). Nothing the chain can be read back from enters this repository.
    *Check:* a decision in force; one extract round-trips by content hash.
8.4 **This repository** (R-042), and §3.6's module layout in `docs/modules.json`.
8.5 **Glossary:** the terms of P-08, each before its first use. *Check:* `test/test_glossary.py`.
8.6 **Tithe pass 8**, with `CLAUDE.md`, `TODO.md` and `docs/HANDOFF.md` rewritten to this roadmap.

**Check:** a token's swaps can be fetched lawfully, stored outside git and read back by hash, from a session.
Decisions recorded: R-041; the chain and route; storage; the repository question.

### Phase 9 (O1): the crypto harness, adversarially tested and frozen (about three weeks)

Nothing that fits anything to data, baseline or model, begins until 9.6 passes (R-002's rule).

9.1 **The contract**, `docs/TOKENHARNESS.md` with invariants TKH-01 onward (R-042), written first and made precise
    before the code (HANDOFF's phase-1 rule). Time is integer UTC seconds; a slot or height is only a tie-break key;
    a launch's price is a sequence of venues (bonding curve, then pool); *H*, ε and the bin width are parameters
    in the config hash. It covers what the
    harness is given (launches, pools, swaps with wallets, holdings at a time, the input frame with stamps), in
    its own document with its own invariant series. It states which equity harness code is imported and which
    copied. The blind mirror is written from this document alone.
9.2 **Targets.** Top and bottom as §3.2; the selling target (the share of supply held at *t* sold within *H*,
    per bin reached); and the holder-level event 10.4 needs (this holder sells within *H*). One horizon
    first, 24 hours (R-041); bins 1% of *P_t* in log price; ε chosen on the
    design slice (9.3) so that "top now" is neither almost never nor almost always true. A token that dies
    inside the window keeps its label: the bottom is where it died (NR-F-02's lesson).
    *Check:* a hand-built token of twenty swaps gives the hand-computed labels.
9.3 **Splits.** Walk-forward by time, crossed with held-out token groups (every token in exactly one group,
    R-014's rule); training labels whose window reaches a test time are purged, with an embargo of at least *H*;
    a **design slice**, the earliest months, is used for choosing definitions and is in no test fold. A
    threshold fitted for a test token uses only positions resolved before the test time.
    *Check:* by brute force, independently of the split code: no training label's window overlaps a test time;
    no fitted quantity for a test cell has a stamp at or after it.
9.4 **Scoring rules** (F-14): Brier score and reliability for the two instantaneous probabilities; log score
    and CRPS for the level distributions; the same for the selling target; skill against climatology; each as
    mean and dispersion over folds and token groups, the sample counted in tokens and episodes (F-02). Prices
    are the pool's; a level counts as reached only at a traded size the contract fixes, so one dust trade does
    not make a top.
9.5 **The trials file** for tokens: every run a line, the count feeding every reported score's line (HAR-09's
    rule). The equity trials file is closed and kept.
9.6 **The synthetic token market and the adversarial tests.** A seeded generator of launches with planted
    truth: wallets with known sell-point and breakpoint distributions, a known share of traits that are stable
    and a share that are noise, dead tokens, pulled liquidity, one actor in many addresses, a known top hazard.
    Each test red on its break, green on the honest input:
    - a comparable measured with today's valuation is refused by its stamp;
    - a universe without its dead launches is caught by the inflation it shows;
    - a label that crosses the embargo is caught;
    - a model that memorizes a token shows the dispersion signature across held-out groups;
    - exits averaged without the held positions are caught: the planted threshold is missed in the known direction;
    - a forecaster with no skill (climatology) scores no skill, inside its noise band over 100 seeds (T-06);
    - a planted stable trait is recovered, and a planted absence of one is reported as absent (T-08's rehearsal);
    - the scoring code agrees with a naive reimplementation written blind from the contract (R-015).
9.7 **Freeze:** goldens from the synthetic market; from here a harness change needs every golden identical or
    a decision. 9.8 **Tithe pass 9.**

**Check:** every adversarial test red on the broken input and green on the honest one; T-06 inside its band.
Decisions recorded: *H*, ε, the bin width, the embargo, the group count, the traded-size rule.

### Phase 10 (O1): the universe, the falsifying test and the aggregate probe (about three weeks)

10.1 **The universe:** every launch on the chosen chain and launchpad over the sample, the dead and the rugged
     included, each with its pool, its launch time and its end; a clean rug label (liquidity pulled, or the
     price down 90% within a stated time of launch), because exits from a rugged token are kept apart (answer
     4) and phase 13 is scored against it. *Check:* counts by month in `docs/FINDINGS.md`: launched, dead,
     rugged, alive; the share of launches the route could not return is stated (F-17).
10.2 **Swaps and holdings**, by raw address: every swap with its wallet, price and size; transfers; holdings
     at any time; the exclusions of answer 8 by label. Manifested, stored per 8.3.
10.3 **Cost basis by raw address** (the actor version is phase 12's): average cost, partial sells, unknown
     basis counted apart. *Check:* unit tests against hand-built wallets; on real data the supply with unknown
     basis is measured and stated.
10.4 **Does a wallet's own history predict its selling?** (VISION-EVALUATION §9.3, stage 1; first, because
     everything after it changes if it fails.) On a few hundred launches, the dead included, raw addresses,
     out of time: predict "this holder sells within *H*" with (a) a pooled hazard on unrealized multiple of
     cost, time held and position size, with no wallet identity, and (b) the same plus the wallet's own past
     exits on comparable tokens, as survival records conditioned on the path (F-13). **The kill criterion is
     written before the run:** the improvement of (b) over (a) in log score that counts as "adds something",
     with its dispersion, and what a wallet must have (how many past positions) to be scored at all.
     *Check (T-08):* the run, its trials lines, the expectation set against it. **If (b) adds nothing,
     per-wallet psychology is closed as a finding and phases 14 and 15 continue as a cohort model** (answer
     11); phase 12 is then cut to what the cohort model and phase 13 need.
10.5 **Aggregate features** (R-040, O1): supply in profit, the distance from price to holders' cost, holder
     concentration, holder growth as the rate of new money. Each stamped, each a glossary term.
10.6 **What a top looked like:** a measurement on the design slice only: around realized tops and bottoms, how
     much of held supply was sold, by whom (in profit, at a loss), how fast. This is the "real world data
     analysis" answer 12 asks for; from it Ghost fixes what "overwhelming" means in numbers.
10.7 **Tithe pass 10.**

**Check:** T-08 as 10.4 says, then **T-07:** do the aggregate features improve the scores of the top and
bottom targets over crypto momentum, on held-out tokens? Expectation written first. Each trial is read on its
own: a null T-07 with a positive T-08 means the signal is in individual holders, not in aggregates, which is
the thesis (R-041). A null is a finding either way.

### Phase 11 (O1): the baselines frozen (about one week)

11.1 **The baselines**, each through the frozen harness, on the top, bottom and selling targets:
     - climatology: the base rates by token age and pool size;
     - a barrier scaled by volatility: the distribution of the maximum and minimum of a driftless walk with the
       token's recent volatility over *H* (the chart-only null that already knows how far prices travel);
     - crypto momentum, and volume at price;
     - aggregate supply in profit (10.5), the cohort overhang the literature already knows (F-12).
     One fixed setting each, chosen once and recorded; no search, or the search is counted.
11.2 **Baseline goldens** held by hash (R-036's rule) and the first token table in `docs/RESULTS.md`, the
     expectation set against what came. 11.3 **Tithe pass 11.**

**Check (T-09):** each baseline's calibration and skill with both dispersions; the bar the network must beat
is the best of them, named.

### Phase 12 (O2): addresses into actors (about three weeks; R-040's O2)

12.1 **Clusters:** by funding source, hop by hop, each hop weighted; exchange, bridge, pool and contract
     labels. Lineage fades through exchanges, bridges and mixers, and a wallet a scammer paid may be a victim:
     every link carries its weight and its evidence.
12.2 **Cost basis per actor**, carried across an actor's own addresses; a transfer in from outside the actor
     stays unknown (answer 5). **Confirmed profit-takers, loss-cutters and swing traders** marked from
     observed sells (§3.3).
12.3 **Wallet reputation across launches:** an actor's record on every past token, its rugs included.
12.4 **Tithe pass 12.**

**Check (T-10):** against a hand-checked sample of clusters, the error measured and stated (false merges and
false splits apart, F-16); and T-08 re-run once on actors: does clustering change the answer? Adversaries
(wallet splitting, washing, transfers that hide cost) are planted in the synthetic market and the miss rate
reported (VISION-EVALUATION §5.5).

### Phase 13 (O3a): the manipulation audit and the rug-risk score (about two weeks; R-040's O3a)

Placed here because it needs phase 12's lineage and because it serves the model three ways: it filters tokens
whose "top" is a pulled pool, not a holders' top; it marks the exits kept apart (answer 4); and its score is an
input of the network. It remains R-040's first product, protection.

13.1 **The signals** (R-040 as amended): a deployer or its funding lineage tied to a past rug; contract features
     matched to past rugs by what the code does, never by a shared template; bundled holders; snipers in the
     first blocks; insider concentration; unlocked liquidity.
13.2 **The score**, with each flag's evidence kept beside it (phase 17: flags show their evidence).
13.3 **Tithe pass 13.**

**Check (T-11):** against 10.1's label, precision and recall with dispersion over time folds and held-out
deployers, every version a trial; the audit is an arms race, so the score is re-measured on every version.

### Phase 14 (O3b): the thresholds (about three weeks; R-040's O3b, its inputs)

14.1 **Comparables:** the similarity of answer 1, measured as of each past trade; the weights' form fixed once.
14.2 **The survival fit:** sell-point and breakpoint distributions per cohort, then per actor shrunk to its
     cohort; *k* by a counted trial; swing traders and confirmed profit-takers each modelled as §3.3 says.
14.3 **Threshold mass** per token and time, with the own-history share and the excluded and set-apart supply.
14.4 **New money:** a first model of the rate of new buyers, since threshold mass is half the equation (F-12);
     the cascade through the pool's curve (VISION-EVALUATION §5.4) enters as a feature only by a trial that
     shows it helps. 14.5 **Tithe pass 14.**

**Check (T-12):** does threshold mass predict the realized selling, by bin, on held-out tokens, better than
the pooled hazard of 10.4 and than supply in profit? Reported with the share of supply scored from own history
against cohort (VISION-EVALUATION §5.2). Expectation first; a null is a finding.

### Phase 15 (O3b): the network (about three weeks; R-040's O3b, its output)

15.1 **PyTorch into the lock** through R-038's review (the CPU wheel, scoped to torch alone; findings to Ghost
     before the lock changes). 15.2 **The model**, one file in `neonrain/models/` (R-025), trained in
     `neonrain/training/` as §3.5. 15.3 **The run** through the frozen harness against 11.2's goldens.
15.4 **Ablations**, one family at a time, a trials line each: chart-only inputs; plus aggregates; plus
     threshold mass; plus new money; plus the rug-risk score. 15.5 **The write-up** in `docs/RESULTS.md`,
     whichever way it went. 15.6 **Tithe pass 15.**

**Check (T-13):** on held-out tokens, is the network calibrated (reliability inside its band) and does it beat
the best baseline of T-09 in Brier and CRPS, on the price resolution and on the selling resolution, by more
than its dispersion? And does threshold mass **add** to the chart-only inputs (VISION-EVALUATION §5.7)? If
not, `docs/FINDINGS.md` gets the entry, the product does not say "probability", and the honest state is "the
baseline is the model". A result that surprises by being good is distrusted first (GHOST-IN-THE-KERNEL).

### Phase 16 (O4): the prediction ledger, the feed and the forward study (one week to build, then elapsed)

The study runs six to eight weeks elapsed, an estimate that depends on *H* and on how many launches a week arrive.

16.1 **The ledger** (§3.4) and its scorer. *Check:* append-only; a row whose outcome time is not after its
     written time is refused; a resolution never edits a prediction.
16.2 **The feed**, serving ledger rows in one versioned schema to both users; cohort totals only
     (R-041). *Check:* a served record equals its ledger row; nothing unledgered can be served.
16.3 **The forward study, pre-registered:** before the first live prediction, a document fixes the tokens'
     entry rule, the sample size, the scores, the baseline beside each and what counts as agreement with the
     backtest. Then predictions are made on live launches and scored as horizons elapse. This is the one place
     the project reads the clock, and where it runs is a decision (F-08).
16.4 **The write-up for a panel** (answer 14): the method, its results and the forward study's accuracy, each
     number with its trials line and dispersion, the nulls included.
16.5 **Tithe pass 16.**

**Check (T-14):** do the forward scores agree with the backtest's within its dispersion? A forward study that
disagrees with the backtest is the most valuable finding the project can produce. Nothing is claimed before it
(R-040).

### Phase 17 (O4): the product (Ghost's decisions; R-040's O4)

- **The position:** analysis and protection, never help for founders to run holders, and never a map for
  hunting one holder (§3.4, R-041).
- **Flags show their evidence**, never a verdict, with measured error rates and a way to dispute a flag.
- **Independence:** no project ever pays for its rating.
- **Distribution:** the trader's tool and the program's feed; a risk API for wallets, DEX aggregators and
  launchpads.
- **Revenue:** as R-040 has it (ads that never promote a token, Ghost's novels marked as his, the API).
- **Legal** (R-041): the restructuring removed most of it. The data is public and needs no licence; the
  output is cohort totals, naming no holder; phases 8 to 16 are private research with no user. What is left is
  one question, asked before the feed is offered to anyone outside: the rules for a feed that people and
  programs trade on (R-013). The service's own security is a product question here, not a legal one.
- **The equity variant** (VISION-EVALUATION §7, §9.6): fund cost-basis overhang from filings, with a sale
  hazard. Recorded as what the method is for; not planned here.

### Avalanche's C-Chain (R-055, R-056): the plan, ruled; the extractor's order of work

The second chain, before Ethereum (R-055). The ruling tier answered this plan's open questions in R-056: the
extractor is built and the census fetched now, without waiting for T-08, under R-056 (1)'s conditions (no trial,
model or score on Avalanche frames before T-08's criterion line on Solana is written; fetching, decoding, labelling
and descriptive counts are not trials). Its measurements are NR-F-18 (2026-11-15/16); its routes are
`docs/ACCESS-ROUTES.md` §8; its code is `neonrain/chain/evm.py` (the EVM pieces Ethereum reuses) and
`neonrain/chain/arena.py` (the launchpad's reader), TODO 10.8.

- **The launchpad.** One: the bonding-curve launchpad `0x8315f1eb449dd4b779495c3a0b05e5d194446c6e` (Arena Launch's
  shape), whose creates carry a sequential token id; a launch migrates to a Uniswap V4 WAVAX pool on the PoolManager
  `0x06380c0e0912312b5150364b9dc4542ba0dbbc85`. About 600 launches in R-045's six months, about 1.4% migrating.
- **(A) The census, the universe now (R-056 (2)), its manifest design fixed before any fetch.** *Bounds:* Solana's,
  to the second: creation time in [1778025600, 1793836800), that is 2026-05-06 00:00 UTC to 2026-11-04 inclusive,
  `neonrain/chain/windows.py`'s `SAMPLE_FIRST_DAY` and `SAMPLE_DAYS` (Solana's windows lie inside these days; no
  window applies here). *Launches:* every create of the launchpad inside the bounds, the dead and the migrated
  included, no stratifying on migration; completeness by token id: every id from the first to the last inside the
  bounds present exactly once, a missing or repeated id counted (F-17). *Age:* A = 7 days per launch,
  `observed_until` per launch (TKH-03). *Holders' histories:* every holder of every launch if the pilot's count puts
  the histories under about 40,000 Data API requests, else only `sha256(seed:address) % 4 == 0` (R-045 (b)); either
  way the manifest keeps a column `holder_sampled` computed by `neonrain.chain.windows.holder_sampled` with Solana's
  seed (`neon-rain-R-045-2026-11-13`), so the Solana-matching stratum is recoverable; the cap unchanged: at most 200
  transactions counting back from the first buy, never before t − L, each history with `history_from` and `capped`.
  Which of the two applies is written into the manifest, with the pilot's count, before the first history request.
  *Use:* proof that the adapter and TKH-03's frames are chain-neutral, and 10.1's descriptive counts for a second
  chain; a T-08 or T-07 run by chain only if R-051's floors (80 launches and 4 folds; min_launches 10), counted before
  any model, are met, else "undecided, not a null" without running; no statement about pool-stage behaviour from
  about 8 migrations; never pooled with Solana rows in one walk-forward for a criterion. A run on (A) is its own
  config hash and a counted trial, its expectation in `docs/RESULTS.md` first.
- **(B) The 2025 boom, deferred: its design fixed now (R-056 (2)).** Not fetched now; the replication set. It
  returns to the ruling tier when T-08 or T-07 on Solana says "adds something" or "weak". If fetched: a separate
  universe `avalanche-boom-2025` with its own manifest, never pooled with a 2026 sample, reported as a replication on
  another chain and period. Mirroring R-045 (a): one creation window a day over the same calendar days a year
  earlier (2025-05-06 to 2025-11-04, 183 days), each day's window in one hour of the day drawn as
  `neonrain/chain/windows.py` draws Solana's (every hour 7 times, 15 hours an eighth, shuffled, the start second
  inside the hour drawn per day), its seed and every window's start second written in its manifest before any fetch;
  the window's length is left to be set from the token-id rate the pilot measures, for about 33 launches a day
  (at the 2025 rate of about 570 a day, about 5,000 s); holders and age as (A).
- **The V4 pool's liquidity (R-056 (3)): nothing assumed.** The pilot reads, read-only: what `0xf04b01e4…` (the
  position NFT's owner) is (code, the EIP-1967 slots, its whole transaction list; whether it ever moved a position NFT
  or called the PositionManager `0xb74b1f14…`); every PoolManager event of each migrated pool id (`eth_getLogs` by
  address and topic 1, any topic 0); every ModifyLiquidity with a negative delta after migration, its size against
  the pool's liquidity and its recipient (a delta of 0 is a fee collection, not a pull); the position NFT's Transfers;
  the launchpad proxy's Upgraded events inside the census window (if upgraded, the layouts are checked to decode the
  same either side). The hook `0xe32a5d78…e044` is read from V4's flag bits (13, 6, 2: beforeInitialize, afterSwap,
  afterSwap-returns-delta: a cut on swaps, no liquidity callback), to be confirmed by comparing Swap amounts with the
  holder's own token and WAVAX transfers. Written by outcome: no removal in any pool read is "rugged 0 observed (N
  pools, removal not excluded by construction)", never "by construction"; a removal leaving the pool tradable is
  counted `liquidity_pulls` (manifest, 10.1), `end_kind` by R-049 (b), a rugs row only if R-049 (c)'s price clauses
  fire, no new kind without a ruling; a removal taking the pool's liquidity to zero with no qualifying swap after it
  before `observed_until` is `rugged`, `end` the removal's time, death price 0 (TKH-06); the first removal of at
  least half a pool's liquidity is reported to the ruling tier (R-049 (e)'s mirror) and fetching continues.
  *Read by the pilot (NR-F-19):* the NFT's owner is a Safe (threshold 1) idle since 2026-01-16, when it approved an
  operator contract for all its positions; that operator has only added liquidity (65 adds, 24 pools); LIKE's pool
  had no removal in its 7 days; the launchpad was not upgraded in the census window; the hook is a 0.45% cut on the
  swap's output to the creator and `0x2cf3ea4e…`. So: rugged 0 observed, removal not excluded by construction.
- **The frames (TKH-03), chain `avalanche`.** *Time* is the block's timestamp, *height* its number, *index* the
  log's `logIndex` (unique and ordered in a block), so the key is `(avalanche, block, logIndex)`; C-Chain blocks are
  about 1.06 s apart and several can share a second, which the key orders (TKH-01, TKH-02's running maximum applies
  as on Solana). *launches:* `launch_id` the token's address (lowercase hex), `created` the create's block time,
  `end` and `end_kind` by R-049 (b). *venues:* venue 0 the curve, `venue_id` `0x8315…:<token id>` (the launchpad is
  shared, so its address alone is not a venue), quote `AVAX`; venue 1 the V4 pool, `venue_id` its pool id, from the
  migration transaction's time, quote `AVAX` (WAVAX counts as AVAX, as WSOL as SOL). *swaps:* on the curve, a mint
  of the token to a holder (buy) or a burn from one (sell) matched in its transaction to the launchpad's
  `0xeb68657f`/`0x7c4bd1ad` event by token id and amount, `quote_amount` the AVAX that entered or left the curve, pump.py's
  convention (a buy's gross less its fees, a sell's gross before its fee; read from four receipts offline, the
  pilot's first check); in the pool, the PoolManager's `Swap` for the pool id, the
  holder the end party of the token's transfers in that transaction (the event's sender is a router). A check that
  fails withholds the swap and keeps its transfers, counted, as `neonrain/chain/pump.py` does. *transfers:* every
  `Transfer` of the token (from 0x0 `from_id` null, to 0x0 `to_id` null); the duplicate `0xb8b26cb1` event is not a
  transfer. *labels:* the launchpad and the PoolManager `pool`; the 250-million reserve address, the PositionManager,
  Permit2 and the routers `contract`. *quote_usd:* asset `AVAX`, below.
- **The route.** The Data API (unauthenticated, no key) for the launchpad's transactions (the creates), each token's
  transfers, and holders' histories; the public RPC for receipts (the curve's events), the pool's `Swap` logs and
  the quote. Both agree exactly where compared (NR-F-18). The rate is R-056 (4)'s, below. BigQuery (R-043 (a)) is not needed for Avalanche; it stays Ethereum's route.
- **The quote.** AVAX's USD series by R-050's rule (300 s grid, the first swap at or after each grid second within
  300 s, |ΔUSDC| ≥ 100, the 1.5x continuity filter) from Uniswap v3's WAVAX/USDC 0.05% pool
  `0xfae3f424a0a47706811521e3ee268f00cfb5c45e`, its price |ΔUSDC| / |ΔWAVAX| read straight from the `Swap` event's
  amounts (one `eth_getLogs` of 100 blocks per grid point, no transaction read).
- **The cost**, estimated from NR-F-18's counts (replaced by the pilot's measured counts before the bulk fetch, R-056 (4)): the creates, about 100 Data API pages
  and 600 receipts; transfers, about 1,000 pages; the curve's events, one receipt per curve trade transaction, about
  140 a launch, so about 85,000; the pool's swaps of about 8 migrated launches, about 8,000 `eth_getLogs`; the quote,
  about 53,000 grid points, about 55,000 requests. About 150,000 requests, about 21 hours at 2 a second plus 8%
  retries; extracts of a few tens of MB in R2 (R-044). Holders' histories: 2 pages a wallet.
  **Restated by the pilot (NR-F-19, measured counts):** the creates about 90 Data API pages and 600 receipts;
  transfers about 1,100 pages; receipts one per transaction holding a transfer, about 25,000 (32 a dead launch on
  average, about 780 a migrated one), the pool's events read in them (`eth_getLogs` of a pool id for 7 days would be
  about 5,700 a pool); so the census is about 27,000 requests. Holders' histories about 23,000 (every holder, under
  40,000, to be confirmed from the census's own count); the quote about 2 requests a grid point, about 110,000.
- **The order of work (R-056 (4)), every fetch checkpointed and resumable:**
  1. This ruling recorded and (A)'s manifest design above written, before any fetch.
  2. The offline decoders with unit tests on hand-built fixtures in the real shapes (`neonrain/chain/evm.py`,
     `neonrain/chain/arena.py`; `test/test_chain_evm.py`, `test/test_chain_arena.py`). No real response in git.
  3. The pilot, at most about 2,000 requests: ids 113,417 (migrated) and 113,366 (dead) and about 10 consecutive ids.
     Its checks: the fee side (a buy's and a sell's transaction value, the event's AVAX and the fee transfer to
     `0x0ab4def8…`); the curve's net AVAX summed to migration, about 503.14; one id one launch (ids contiguous, one
     token each; both create methods, `0xa9b3f3e5` and `0x30f51a46`, read and what differs said); non-AVAX launches
     counted `dropped_no_quote` (R-050's mirror); every mint and burn matching one launchpad event by id and amount,
     balances never negative, a mismatch withholding the swap, counted; trades per launch, direct against routed
     (about 140 a launch assumed from one dead launch, about 21 in NR-F-18's table), the cost restated before the bulk
     fetch; pool swaps (the hook's cut; the holder and the amounts in multi-hop and multi-swap transactions, the
     ambiguous withheld and counted); the liquidity and proxy reads above; the quote's coverage at 20 grid points,
     the quietest hours included (the share with a qualifying swap in the 100-block window, R-050's filters); route
     agreement (Data API transfers against RPC logs over the pilot launches' whole 7 days); ordering (several blocks
     share a second; the key (avalanche, block, logIndex) orders them). A failing check stops the bulk fetch and
     returns to the ruling tier.
     Run 2026-11-16 (NR-F-19): no check failed after two decoder fixes (a create's first buy carries a 0.25 AVAX
     creation fee; a pool buy's holder is settled after the hook's 0.45% cut); rugged 0 observed, removal not excluded.
  4. The quote series (the largest single part, independent of the census), once its pilot check passes.
  5. The census: creates, transfers, curve receipts, pool logs.
  6. Holders' histories, by (A)'s holder rule.
  7. Labelling, R2 objects (R-044), `data/MANIFEST.md` rows, NR-F-18's cost replaced by the measured counts.
  Steps 4 to 6's commands (J-121): `scripts/chain/avax_quote.py fetch`, `avax_census.py fetch` then `frames`,
  `avax_histories.py count` then `fetch`; every request through one limiter per host (`scripts/checks/avaxclient.py`).
  Measured by their smoke run (2026-11-16): the quote about 5.5 requests a grid point (the grid second's block takes
  about 3.5 headers, the swap's own second one more, R-050's row time), so about 300,000 requests, about 41 hours at
  2 a second, not 110,000; the census about 30,000 (NR-F-19's 27,000 and a few headers a launch); histories about 1.55
  Data API requests a holder entry.
  Rate: one limiter shared by every process, per host. The public RPC at most 2 a second; on a 429 back off
  doubling from 1 s, capped at 60 s; once 429s pass 15% of any 1,000 requests, 1 a second for the rest of the run.
  The Data API at most 2 a second and 50,000 requests a day. The Data API for creates, token transfers and
  histories; the RPC only for receipts, pool logs and the quote. No key, no paid tier, no new route.

### Trials: questions settled by running something

T-01 and T-02 are answered (phases 1 and 3). T-03 is closed unrun with phase 4 (R-041); T-04 and T-05
are closed with phases 5 and 6. Each new trial gets a journal entry of class `trial` and its expectation in
`docs/RESULTS.md` before the run.

- **T-06 (9.6)** Does a no-skill forecaster score no skill inside its noise band over 100 seeds?
- **T-07 (10.5)** Do aggregate cost-basis features add to crypto momentum on the top and bottom targets?
- **T-08 (10.4)** Does a wallet's own history predict its selling beyond a pooled, identity-free hazard?
- **T-09 (11.1)** How good is the volatility-scaled barrier, and does anything simple beat it?
- **T-10 (12)** What is the clusters' error, and does T-08's answer change on actors?
- **T-11 (13)** The rug-risk score's precision and recall, on deployers it never saw.
- **T-12 (14)** Does threshold mass predict realized selling beyond the pooled hazard and supply in profit?
- **T-13 (15)** Is the network calibrated on held-out tokens, and does it beat the best baseline?
- **T-14 (16)** Does the forward study agree with the backtest?
- **T-15 (10.9)** On a live token, do the aggregate features tell a turn beyond the token's activity? (R-066)
- **T-16 (10.9)** Does T-15's turn top hold on launches no trial has seen, against a baseline that knows the age? (R-067)

### What can sink it, each to be measured rather than argued

- A wallet's traits are not stable, or too few wallets have history: T-08; the cohort model is the fallback.
- Threshold mass is overhang, overhang is drift, and new money decides tops: T-12 and T-13's ablation.
- Clusters are wrong often enough to bend cost basis: T-10.
- Manipulators adapt to any visible detector, and holders to visible bars (VISION-EVALUATION §5.6): re-measured
  on every version; the forward study is where it shows.
- Users acting on one signal in a 2,000-holder token move it: the tool changes what it measures.
- Snipers act in seconds, before a 24-hour horizon means anything: the horizon is a trial once one has a result.
- The access route's terms forbid the product, or the store's cost outruns the project: phase 8, first.

---

## 7. Trial agents and roles

Ghost as program director and the only one who decides. By R-039: a coordinator at the strong tier for
decisions, contracts, trial designs and the gate; fresh workers at the cheapest tier a task's score allows
(J-027); an advisor asked independently where a design is Ghost's to judge (as on 2026-11-12, J-092). No model
runs inside the pipeline (P-12). The mirror of 9.6 is written by an agent that has not seen the scoring code,
by design, and expectations are written by someone who has not seen the run.

