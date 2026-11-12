# The vision evaluated: holder thresholds, and the probability of a top or a bottom

**Status:** step 1 of HANDOFF's priority 0, written 2026-11-12. An evaluation and a set of recommendations,
not a decision. Nothing here is in force until Ghost answers it; step 3 then turns the answers into a decision
(amending R-040), ROADMAP §6's O3b, glossary terms and TODO items.

**Read with:** `vision.md` (the vision), `theGhost.md` R-040 (the direction it elaborates), `docs/ROADMAP.md` §6
"After phase 4: the on-chain direction" (O1 to O4).

## 1. What Ghost settled on 2026-11-12

In the session that wrote this file, Ghost said:

1. **The map feeds the model.** The supply-weighted thresholds of `vision.md` §5 are extended into the machine
   model: they are its inputs, and its output is probabilities.
2. **The output is a probability of top and of bottom.** "An instantaneous probability of top at the current price
   point, and probability of top at future price points. Same for probability of bottom."
3. **No data licence is needed:** "onchain data is public and perma live for numerous chains."
4. **The thesis:** "By grounding the prediction in psychology instead of chart patterns, we generate more actionable
   and relevant data than charts ever could."
5. **The method stays private.** The repository is private (R-011), and the method is the edge: without the code
   or the algorithm, an imitation falls back on the chart. A variant for equities (counterparty behaviour in place
   of chain data) is part of what the work is for.

Points 1 and 2 answer the vision's question 9 and most of question 6 (§4 below). Point 3 is right about the data
and needs one correction about access (§3). Point 4 is the hypothesis O3b tests (§5).

## 2. The output, made precise

"The probability that this is the top" needs a horizon to mean anything: every price is the top of some window.
The recommended definition:

- A token at time *t* has price *P_t*, quoted in USD through its pool's quote asset.
- Over a horizon *H* (hours to days, ROADMAP O1), the **top** is the highest price in (*t*, *t*+*H*], and the
  **bottom** the lowest.
- **P(top now)** is the probability that the top is at most *P_t* × (1 + ε): the price never rises more than a
  small band ε above where it stands within *H*. **P(bottom now)** is the mirror: it never falls more than ε below.
- **P(top at price *p*)** is a distribution over levels above *P_t*: the probability that the top lands in each
  price bin. Bins are in log price, a fixed fraction of *P_t* wide (§4, question 7), so a token at a millionth of a
  cent and one at a dollar are on the same scale. The bottom has the same distribution below *P_t*.
- **The bars** of `vision.md` §5 become this distribution: per bin, the probability that the top (or bottom) lands
  there; cumulative from *P_t* outward, the probability that the top (or bottom) is reached before that level.

Why this form: each prediction is resolved by what the price then does, so it can be scored. Calibration is
scored with reliability curves and the Brier score for P(top now) and P(bottom now), and with the log score (or
CRPS) for the distributions; each by horizon, with its dispersion over folds, through the crypto harness, each run
a trial (HAR-09's rule carried over). "Probability" is used in the product only once calibration holds on tokens
the model never saw (`vision.md` §5's warning stands until then).

**Ghost decides:** *H* (one horizon first, or a few), ε, and the bin width.

## 3. Data: public, but read through someone

The chain itself is public and permanent; no one licenses the ledger. What carries terms is the route that reads
it: RPC providers, indexers, Dune and the BigQuery public datasets each have terms of service, and some limit
commercial use or redistribution. A self-run archive node carries none, but a full history is very large (a
Solana archive runs to hundreds of terabytes).

Recommendation: O1's "licence for commercial use checked first" (R-040, ROADMAP O1, `neon-rain-data` D-001)
becomes "**the terms of the access route checked first**": the ledger needs no licence, the route is read for
commercial use and redistribution, and the check is recorded in `neon-rain-data` as D-001 asks. Changing R-040's
text is Ghost's (theGhost.md's header); this is the wording proposed.

Two rules still hold whatever the route:

- **Chain data never enters this repository** (CLAUDE.md, "Market data never enters this repository"; R-006).
- **The environment's proxy refuses most hosts.** The chosen endpoint goes on Ghost's allowed list, as
  `data.nasdaq.com` did for WIKI (J-042).

**Storage:** WIKI fit in git repositories of 100 MB files. A chain's swap history for even one launchpad will not:
`neon-rain-data` and `neon-rain-artifacts` are the wrong store for it. O1 has to choose one (object storage, or
a query service kept as the source of truth with only the extracts stored). A decision for O1, not for now.

## 4. The vision's ten questions, with a recommended answer each

Each is a recommendation for Ghost to accept, change or refuse.

1. **What is a comparable project, and when is it measured?** Measured **at the time of the historical trade**,
   never today: "current valuation" (`vision.md` §2) read today is look-ahead, the leak HAR-12 exists to stop.
   Start with the vision's two dimensions, age since launch and market capitalization in USD, both in logs, plus
   pool liquidity, because nominal unit prices do not compare (the vision says so itself). Any further dimension
   enters only by a trial that shows it helps.
2. **Single closest project, a weighted set, or a learned cohort?** A **similarity-weighted set**: every past
   position weighted by how close its token was. The single closest is too noisy; a learned cohort is a later
   trial, not the start.
3. **One number or a distribution?** **A distribution**, kept to the end: the output is a distribution (§2), and
   collapsing each wallet to one multiple throws away what the probabilities are made from.
4. **What is the breakpoint?** The **distribution of loss exits**, with its median as the summary shown, not the
   deepest loss, which one panic or one rug sets. A loss "exit" in a token whose liquidity was pulled is not a
   capitulation (the wallet could not sell); those positions are marked and kept apart.
5. **Cost basis with several buys, partial sells and transfers?** Per **actor** (O2's clusters), not per address:
   the quantity-weighted average cost of what is held; a partial sell lowers the quantity and leaves the average;
   a transfer between an actor's own addresses carries its basis; tokens received from outside the actor with no
   purchase (airdrops, transfers in) have an **unknown** basis and are counted apart, never priced at zero or at the
   price of the day.
6. **Per bin or cumulative, and in which direction?** Both, from §2: per bin is the distribution, cumulative runs
   from *P_t* outward on each side.
7. **The price increment?** Log price, bins a fixed fraction of *P_t* (for example 1%), USD through the pool's
   quote asset. Literal pennies fail for tokens priced in millionths.
8. **The denominator?** Supply held by actors: excluding liquidity pools, burn addresses, the token contract and
   bridges; an exchange's custody excluded and stated (rare in the discovery phase, by R-040's target); a clustered
   actor counted once.
9. **When are the bars probabilities?** Answered by Ghost (§1): when they are calibrated on held-out tokens (§2).
10. **Minimum history, and the fallback?** **Shrinkage, not a cut-off:** a wallet's own distribution weighted
    by its number of comparable positions *n* against its cohort's, as *n* / (*n* + *k*), with *k* set by a trial.
    A wallet with no history is its cohort; one with deep history is mostly itself. This is ROADMAP O3b's "by
    cohort, then by actor where history is deep", made continuous.

## 5. What the vision has not yet faced

1. **Censoring is the main statistical problem.** A sell multiple exists only for positions that were sold.
   Positions still held, and those held to zero, leave no exit, and an average of the exits that were seen is
   biased: it says the wallet sells sooner than it does. The fit should treat each position as a survival record:
   the price multiple reached so far, and whether it exited. Survival analysis (a hazard of selling against the
   multiple of cost) is the established tool; it uses every position, held ones included.
2. **Thin history is the usual case.** In discovery-phase tokens (R-040's target) many holders are new wallets,
   bots or one actor's many addresses. The cohort (§4, question 10) carries most of the weight at first, and the
   claim "this wallet's psychology" holds only where O2's actors have depth. The trial should report how much of
   the supply was scored from a wallet's own history and how much from its cohort.
3. **A wallet already past its breakpoint and still holding** is evidence against its profile, or a sign it has
   stopped trading the token (lost keys, a forgotten wallet). It is shown apart, not counted as pressure.
4. **Reflexivity.** A threshold reached sells tokens, the sale moves the price through the pool's curve, and the
   move reaches further thresholds. ROADMAP O3b's price path (actions summed, passed through the curve, with new
   money) is how a model sees cascades; the recommendation is to keep it as a feature of the probability model,
   not drop it (Ghost decides).
5. **Adversaries.** Splitting a wallet, washing trades and moving tokens to obscure cost basis all bend the
   inputs; O2's clusters and O3a's audit are the defence, which is one reason the order holds (§6).
6. **Visible signals change behaviour.** If the product of O4 shows the bars publicly, holders may sell before the
   green levels or wait out the red ones. That is a product decision for O4, not a reason to change O3b.
7. **The thesis is a hypothesis.** Part of holder psychology is already in the chart: holders' cost bases show up
   as volume at a price. O3b's check is therefore whether the holder inputs **add** calibration over a chart
   baseline (crypto momentum, and volume at price) on held-out tokens. The expectation is written before the run;
   a miss is a finding (`docs/GHOST-IN-THE-KERNEL.md`).

## 6. The order: what still holds

Recommendation: **the order of R-040 stands.**

- **Phase 4 first.** The network against the tree (TODO 4.0 to 4.5, T-03) is the project's open result, and its
  harness and network carry over.
- **O1 before O3b.** The crypto harness must be frozen before the first model (R-002), and O1's aggregate features
  (supply in profit, distance from price to cost basis) are themselves the first, cheapest test of the thesis: if
  aggregate cost basis carries nothing, per-wallet psychology is unlikely to.
- **O2 before O3b.** Cost basis per actor (§4, question 5) and the fallback by cohort (question 10) need actors.
- **O3a before O3b** is the product order of R-040's amendment (protection first); O3b's inputs do not need O3a's
  score, so the two could run side by side once O2 is done. Ghost decides.

What changes now is the **definition** of O3b (its output, its inputs, its check), written into ROADMAP §6 so
that O1 and O2 are built to serve it: O1's universe must keep every swap with its wallet, and O2 must carry cost
basis per actor, both of which ROADMAP already says.

## 7. The equity variant

Equity counterparties are mostly anonymous: a Bloomberg terminal shows prices, depth and holdings filings, not who
traded with whom. Where identities do show:

- **A dealer's or market maker's own client flow**, the firms such a variant would be shown to.
- **Exchanges that publish broker identifiers** (Hong Kong's broker queue, and a few others).
- **Filings:** 13F holdings each quarter and Form 4 insider trades, slow but naming real holders, from which a
  holder's cost basis can be estimated against prices.

The method carries unchanged: a counterparty's history, its exits against cost, weighted by holding, scored as
calibrated probabilities. The blockchain is the one market where every counterparty's history is public; O3b is
built there for that reason, and the equity data Neon Rain already has (WIKI, the feature table, the frozen
harness) is where a variant would be tested.

## 8. Step 3: what follows Ghost's answers

1. A decision amending R-040 (or a new R-nnn): O3b's output (§2), the access-terms wording (§3), the answers to
   §4, the order (§6). Ghost words what is his to word.
2. ROADMAP §6's O3b rewritten to it, and O1's check extended with the cost-basis aggregates as the first test of
   the thesis.
3. Glossary terms before their first use: **sell point**, **breakpoint**, **cost basis** (per actor), **top**,
   **bottom**, **threshold mass**, **actor**.
4. TODO items for O3b (design, then the survival fit, then calibration against the chart baseline), each with its
   check, placed after O2 so that phase 4 stays first.

## 9. The advisor's read

Ghost asked for a second model as advisor (Claude Fable, 2026-11-12), given the vision, R-040, ROADMAP §6 and
Ghost's answers, and none of this file's conclusions. It agreed independently on: the output as the distribution of
the highest (and lowest) price over a fixed horizon, scored by CRPS, Brier and reliability (§2); censoring as a
survival problem (§5.1); shrinkage to the cohort (§4.10); leakage through "current valuation" (§4.1); the access
terms being real (§3); the order holding (§6). What it added, each to be carried into step 3:

1. **Identification.** A realized sell multiple is the smaller of what the wallet wanted and what the token's path
   allowed: a wallet "sells at 4×" only on tokens that reached 4×. The survival fit of §5.1 must condition on the
   path (the multiple reached), or it reads a property of the token as a trait of the wallet.
2. **Overhang makes drift, not reversal.** The established result (Grinblatt and Han; Frazzini) is that cost-basis
   overhang slows a move; it makes a top only if new demand fails to absorb the selling. In tokens under 5,000
   holders the new-money term of ROADMAP O3b likely dominates and has no model yet. The threshold mass is half
   the equation.
3. **Trait stability is the crux, and is cheap to test first.** Stage 1: on one chain, a few hundred launches
   with the dead, raw addresses (no O2 clusters), predict "this holder sells within *H*" out of time, against a
   pooled hazard on unrealized multiple, time held and position size with no wallet identity. If a wallet's own
   history adds nothing, per-holder psychology is dead and only cohort overhang, already known, remains. Stage 2:
   whether threshold mass improves the score of the top over a volatility-scaled barrier baseline plus O1's
   features. The kill criterion is written first. Stage 1 fits inside O1 as trials.
4. **Overlapping windows** are autocorrelated: the effective sample is tokens and episodes, with purge and
   embargo as HAR-03 to HAR-05 do for equities.
5. **Ethics and privacy.** A per-wallet breakpoint map is a stop-hunting tool, against O4's position; publish
   cohort aggregates only. Clustering addresses into profiled actors is likely personal data under European law
   (the advisor's understanding; O4 already calls for a lawyer).
6. **For a hiring panel:** the frozen harness, counted trials, a pre-registered null and a forward test impress;
   "predicting tops", uncalibrated probabilities and a secret method do not, since a panel must see the work.
   The equity carry is fund cost-basis overhang with a sale hazard (13F, 13D/G, Form 4, Hong Kong CCASS), not
   wallet-level prediction.

Its five questions for Ghost, kept as asked:

1. If a wallet's history adds nothing over a cohort hazard, is O3b dropped or kept as a cohort model?
2. What *H* and ε define a top, and is the claim about sell flow, price, or both?
3. Who is the user, a protected buyer or a trader hunting holders? Is per-wallet output ever shown?
4. Is the showcase the method or the profit? What can a panel see if the repository stays private?
5. Does the access check (D-001) stand, and does phase 4 finish first?

## 10. Ghost's answers, 2026-11-12

Given in the session after this file was first committed, to §4's ten questions and §9's five (numbered on from
§4's as 11 to 15). Recorded here so that no session has to recover them from a conversation; they become a
decision (R-041) in step 3, and until then they are Ghost's word, not yet a decision in force.

1. **Comparable projects:** age since launch weighted most, liquidity second, market capitalization third.
2. **A weighted set.**
3. **Keep the range** (the distribution, not one number).
4. **The breakpoint:** as recommended (the median loss exit; exits from rugged tokens kept apart).
5. **Cost basis:** the average cost. "The moment that a wallet sells some of the tokens it holds, we flash that as in
   profit taking territory. Its no longer hypothetical, its confirmed. If it starts buying and selling, its a swing
   trader." (Proposed with it: a sell below average cost is loss-cutting, an observed breakpoint, not profit-taking.)
6. **Both** (per bin and cumulative).
7. **Log-price bins, a fraction of the price:** "ok for now".
8. **The exclusions:** as recommended.
9. **As recommended:** probabilities once calibrated on held-out tokens.
10. **As recommended:** shrinkage to the cohort.
11. **If a wallet's own history adds nothing, O3b is kept as a cohort model.**
12. **A top** "is a probability range where the probability of a sale by token holders reach an overwhelming
    amount. This is going to need real world data analysis." The model gives, at each point in time, the probable
    tops in the future and an instantaneous chance of the current top, and both are tracked over time, "because
    through them, the models representation of the world can be created." A non-LLM neural network does the top
    and bottom evaluation. (Proposed with it: each prediction is scored against both the realized selling and
    whether the price topped.)
13. **Two users:** a human trader, and an LLM-powered program that takes the output as inputs to its decisions.
14. **A hiring panel sees** a write-up of the method, its results, and a real-world study of its accuracy.
15. **The stock direction ends:** "We can scrap the old data agreements we were going after for the stock stuff.
    Those are just prices, and honestly, we would have been reinventing the wheel that EVERYONE is already trying
    to do. Everyone is looking at charts and trying to divine market intent. We are looking at minds."

Also decided: commits are authored by Ghost and committed by Claude (`noreply@anthropic.com`); CLAUDE.md's "Two
rules" still says to set `user.name Ghost`, and changes in step 3.

**Open, asked and not yet answered:** whether phase 4 (the network against the tree on WIKI) closes unfinished
(recommended) or finishes as the equity record; whether the output is cohort totals only by default, per-wallet
thresholds internal to the model (recommended, §9 (5)); whether `neon-rain-data` and `neon-rain-artifacts` are kept
as a frozen archive (recommended).

**Answered the same day:** all three as recommended, with the roadmap's defaults (Ghost: "I will go with fable on
these recommendations"), and the lawyer's part cut to one question before the feed goes outside (R-041).
