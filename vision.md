# Vision: wallet holder behaviour and token price pressure

**Status:** working vision, requiring technical evaluation before implementation  
**Scope:** the on-chain direction adopted in R-040, especially O3b (holder-psychology forecast)  
**Purpose:** describe the intended model in enough detail that the next coordinator can evaluate it, identify unresolved decisions, and turn it into an implementable roadmap and TODO sequence.

## 1. The central idea

A token's holders are not interchangeable. Each wallet has a history: what kinds of projects it buys, the prices or valuations at which it buys, how far those positions rise before it sells, and how much loss it tolerates before capitulating.

Neon Rain should use that history to build **token-specific holder-psychology profiles**. When evaluating a token, it should compare that token with historically similar projects, select the relevant behavioural profile for each holder, and project that holder's likely sell and loss thresholds onto the token's current price scale.

The aggregate of those wallet-level thresholds becomes a price-pressure map: at each price level, how much of the token's current held supply belongs to wallets whose historical behaviour suggests they may sell into strength, or sell under distress?

This is intended to estimate the behaviour of holders, not merely extrapolate a price chart.

## 2. Comparable-token profiles, not one universal wallet multiple

A wallet's behaviour on an established asset should not automatically define its behaviour on a new, speculative token. The same wallet may tolerate very different returns and losses depending on the type and maturity of the project.

For example:

- A wallet buys a speculative token called Gimpy at 0.1 ETH and later sells at 0.4 ETH. Its realized return multiple is 0.4 / 0.1 = **4.0×**. That observation contributes to the wallet's sell-point profile for projects comparable to Gimpy.
- The same wallet buys established ETH at $2,000 and sells at $2,500. Its realized return multiple is 2,500 / 2,000 = **1.25×**. That observation contributes to its established-project profile, not automatically to its speculative-token profile.

The model ranks historical projects by similarity to the token being evaluated. The currently stated similarity dimensions are **project age** and **current price/valuation**. The closest relevant historical projects inform the profile used for the target token. The exact similarity function, feature normalization, weighting, and treatment of sparse history remain to be specified.

The intended principle is that a wallet's Gimpy-like history informs its behaviour on another Gimpy-like project, while its ETH-like history informs its behaviour on an ETH-like project.

## 3. The sell point: the upside threshold

For a wallet and a comparable-token profile:

1. Identify the wallet's historical buy and sell activity on relevant comparable projects.
2. For each usable completed position, calculate the realized sell multiple relative to its entry cost basis. A simple single-entry example is sale value divided by purchase value.
3. Aggregate the relevant observations into the wallet's sell-point multiple for that token profile. The aggregation method (for example, recency weighting, robust statistic, or distribution) is a design decision, not yet fixed.
4. Apply that profile multiple to the wallet's cost basis in the target token to obtain its projected sell point.

For a target-token position, the intended calculation is conceptually:

`projected sell value per token = target-token cost basis per token × comparable-profile sell multiple`

Where the wallet has accumulated a position through multiple buys, the cost basis must represent the position actually held. A quantity-weighted average entry price is a natural starting definition, but the implementation must explicitly decide how to handle partial sells, multiple lots, transfers, fees, and changes in wallet ownership.

The sell point is therefore not simply the highest price the target token has ever reached. It is a threshold inferred from what this wallet has historically realized on similar projects.

## 4. The breakpoint: the downside threshold

The breakpoint is the inverse side of the same behavioural gauge. It estimates how much loss a wallet has historically tolerated before selling out of a position under distress.

For a wallet's historical loss-making exits on comparable projects:

1. Relate the sale value to the relevant entry cost basis.
2. Retain observations where the wallet realized a loss.
3. Derive the wallet's downside threshold for the relevant comparable-token profile.
4. Apply that threshold to the target-token position's cost basis to project its breakpoint.

For example, if a wallet entered a comparable token at 1.0 unit of value and sold the position at 0.7, the observed exit multiple is 0.7× of cost basis: the wallet exited after a 30% loss. Applied to a target-token cost basis of 0.02 ETH, that illustrative breakpoint would be 0.014 ETH per token.

The exact aggregation rule matters. A wallet may have several loss exits at different severities; the model must decide whether the breakpoint represents a typical capitulation level, a conservative/maximum pain threshold, or a distribution of observed loss exits. It must not mistake a price drawdown for capitulation unless an actual wallet sale is observed. A wallet that has not sold at a loss supplies no direct loss-exit observation; missing evidence must not be fabricated.

## 5. The holder gauge and price-pressure map

Sell point and breakpoint are two sides of a **holder-behaviour gauge**:

- **Upside / green:** the price levels at which holders' projected sell points are reached. These holders may supply tokens into strength.
- **Downside / red:** the price levels at which holders' projected breakpoints are reached. These holders may sell under distress.

For each target token:

1. Resolve the current holder wallets and estimate each wallet's share of the token's held supply.
2. Calculate each wallet's comparable-token profile, projected sell point, and projected breakpoint.
3. Rank or weight wallets by their percentage of the token held, so large holders contribute proportionally more than small holders.
4. Project each wallet's thresholds from its target-token purchase cost basis onto the target token's price axis.
5. At each price increment, aggregate the relevant holder weights whose thresholds are reached.
6. Render horizontal bars over the asset's price graph. The green side represents cumulative holder weight whose sell points would be reached as price rises; the red side represents cumulative holder weight whose breakpoints would be reached as price falls.

The intended visual is a price-indexed distribution of potential supply pressure. Each penny (or other price increment appropriate to the asset) is a horizontal bin/bar showing the cumulative weighted share of holders whose projected threshold lies at or beyond that level. The exact cumulative direction, bin boundaries, token precision, and whether the display is cumulative or per-bin must be defined unambiguously in the technical specification.

**Important:** these bars are initially weighted holder exposure or threshold mass, not proven probabilities. Calling them probabilities requires calibration against subsequent observed wallet sales and out-of-sample validation. A wallet's historical exit threshold is evidence about its past behaviour, not a guarantee that it will repeat it.

## 6. Data and modelling requirements to evaluate

The technical design must address at least:

- **Holder inventory:** reliable holder snapshots, circulating/eligible supply, token balances, wallet-to-actor clustering, transfers, LP/pool addresses, burn addresses, exchange and bridge custody, and changes in balances over time.
- **Wallet transaction history:** buys, sells, swaps, partial exits, multiple entries, transfers, fees, routing through aggregators, and ambiguous transactions.
- **Cost basis:** a defensible per-wallet and per-token accounting method, including how to treat transfers between related wallets and tokens acquired without a conventional purchase.
- **Comparable-project matching:** project age at the relevant trade, current valuation/price, and any additional dimensions justified by evidence. Raw token unit prices across projects are not directly comparable; evaluate valuation/market-cap, liquidity, and other normalized measures rather than treating nominal unit price as sufficient.
- **Profile construction:** minimum sample sizes, sparse-history fallbacks, outlier handling, time decay, confidence/uncertainty, and prevention of look-ahead leakage.
- **Supply weighting:** current held-token percentage, denominator definition, duplicate/clustered wallets, and how to prevent exchange or pool addresses from distorting ownership weights.
- **Price axis:** pool selection, quote currency, decimals, price precision, liquidity, slippage, and the relationship between spot price and executable exit value.
- **Validation:** whether threshold mass predicts actual sell flow, price impact, or both; calibration of any probability language; comparison with simple cost-basis and concentration baselines; forward testing.
- **Adversarial behaviour:** sybil wallets, wash trading, wallet splitting, transfers designed to obscure cost basis, sniper activity, manipulated pools, and strategies that adapt once the signals become visible.

## 7. Relationship to the existing on-chain plan

This vision elaborates **O3b, the holder-psychology forecast**, in ROADMAP §6 and R-040. It does not replace the earlier foundations:

- **O1** establishes the chain/data source, licence, universe, aggregate feature probe, and frozen crypto harness.
- **O2** resolves addresses into actors and builds wallet/actor history and reputation across launches.
- **O3a** builds the manipulation audit and rug-risk score, the first product.
- **O3b** develops the wallet-specific, comparable-token sell-point and breakpoint model described here.
- **O4** determines the product and its safeguards.

The coordinator must evaluate sequencing and dependencies explicitly. The existence of this document does not by itself authorize skipping the current phase-4 result or the O1/O2 foundations; any change to the order must be reconciled with R-040 and recorded as a decision.

## 8. Questions the next evaluation must settle

Before implementation, the coordinator should bring these questions to Ghost rather than silently choose answers:

1. What exactly defines a comparable project? Are project age and current valuation sufficient, and at what timestamp are they measured?
2. Is the profile based on the single closest project, a similarity-weighted set, or a learned cohort?
3. How are multiple historical positions combined into one sell-point and breakpoint profile? Should the system retain a distribution rather than collapse to one number?
4. Does “breakpoint” mean the typical loss multiple, the deepest loss at which the wallet has capitulated, or another statistic?
5. How is a wallet's cumulative target-token buy price calculated when it has multiple entries, partial exits, transfers, or related addresses?
6. Are the bars per-price-bin holder weight or cumulative holder weight? In which direction is the cumulative sum taken?
7. What price increment is appropriate across tokens with different decimals and quote currencies? Should the graph use log-price or percentage/multiple coordinates rather than literal pennies?
8. Which holder balances count toward the denominator, and how are LPs, exchanges, bridges, contracts, and clustered actors handled?
9. What evidence and calibration would justify describing the bars as probabilities rather than weighted exposure?
10. What is the minimum history/confidence required before a wallet-specific profile is used, and what fallback applies when history is insufficient?

## 9. Research posture

Neon Rain's existing discipline remains binding: define the contract before implementation, write expectations before runs, count every trial, prevent look-ahead, compare against baselines, and report null or adverse results as findings. First demonstrate that holder identities, cost bases, similarity matches, and threshold distributions are reproducible and correctly weighted. Then test whether those distributions forecast actual selling and price pressure out of sample.

The visualization is a way to expose the model's estimate. It is not, by itself, evidence that the estimate predicts the market.
