# The token harness: the contract

**Status:** TODO 9.1, 2026-11-12: drafted by a strong-tier worker from the roadmap, R-041 to R-043 and HARNESS.md,
reviewed by the coordinator; the code of 9.2 to 9.7 is built to it.

The token harness is the evaluation code of the holder-behaviour direction (R-041): the price path, the targets,
the splits, the scoring rules, the trials file. It is built before any baseline or model and frozen at TODO 9.7
(R-002); after the freeze it changes only in a commit where every golden in `harness/token_goldens/` is
byte-identical, or under a decision in `theGhost.md` that says why not. It lives in `neonrain/tokenharness/`, may
import `neonrain/chain` and the equity harness's functions named in TKH-29, and nothing else of ours (MOD-02).

Invariants are numbered TKH-01 onward, in this document only, and a number is never reused. Each names the test
that holds it. `test/test_tokenharness_doc.py` holds this document: the ids unique and in order, each with a test
named beside it, and the code's `# Decision: TKH-nn` lines the ids of this file, and the reverse.

**This document is the specification the blind mirror is written from** (R-015c). An agent reimplementing the
targets and the scoring rules must be able to work from this file alone, without reading `neonrain/tokenharness/`
or `neonrain/harness/`. Anything here not precise enough to implement is a defect of this document, fixed here
first (HANDOFF's phase-1 rule). Frames are polars; a column is named and typed exactly as written. `ln` is the
natural logarithm, `⌊x⌋` the floor. The harness never reads the clock, never reaches the network, and never
imports `models`, `training`, `tokenbaselines`, `thresholds` or `audit` (MOD-02).

## What the harness is given

## TKH-01 Time is integer UTC seconds; the key only breaks ties (R-042) · held by `test/test_tkh_market.py`

Every time is an `Int64` count of seconds since 1970-01-01T00:00:00 UTC: the timestamp of the block that holds the
event. A height (Solana slot, EVM block number) and an index (the event's place in its block, composed by the
adapter so that it is unique and orders the block's events) are never added, subtracted, scaled or compared with a
time: together with the chain they form the **key** `(chain, height, index)`, used only to order events that share
a second. An event's **place** is `(time, key)`; places of one chain are ordered by time, then height, then index.

A **cell's place** is `(t, κ)`, where κ is a key or `⊤` (after every key of second *t*). Every cell of the evaluation
grid (TKH-07) has κ = `⊤`. A stamp `(s, σ)` is **strictly earlier** than the cell `(t, κ)` when `s < t`, or when
`s = t`, σ and κ are keys of the same chain and σ < κ, or when `s = t` and κ = `⊤`. A stamp with `s = t` whose
chain differs from κ's is not strictly earlier (two chains' same second has no order) and is refused. For a grid
cell the rule is therefore `s ≤ t`. Heights of two chains are never compared.

## TKH-02 The running maximum: what each adapter does to block times (R-042) · held by `test/test_tkh_market.py`

A chain's raw timestamps can repeat, be missing, or step back. `running_time(heights, times)`, in
`neonrain/tokenharness/market.py` and used by every adapter and by the synthetic market, takes one chain's blocks
sorted by height ascending (a height twice is refused) and returns their times and a count: the time of block *i*
is `max(T_{i−1}, raw_i)`, where a missing `raw_i` takes `T_{i−1}`; the count is the number of blocks whose time was
not their own raw value. A missing raw time on the first block is refused (`LayoutRefused`): the adapter starts
from an earlier height. The count is reported as a finding of the dataset (`docs/FINDINGS.md`). The checks of
TKH-03 refuse, per chain, a time that decreases as the key increases, so an adapter that skips this is caught.

## TKH-03 The frames · held by `test/test_tkh_market.py`

`neonrain/tokenharness/market.py` holds the `TokenMarket` type (the frames below, in this order) and
`check_token_market`, which raises `LayoutRefused` (the equity class, TKH-29), naming the frame and the first
offending row in sort order. A chain is a lowercase String (`solana`, `ethereum`, `avalanche`; a synthetic
chain's own name). Amounts are `Float64` in whole tokens or whole quote units, decimals applied by the adapter.

- **launches**: `chain` String, `launch_id` String (the token's address), `created` Int64, `end` Int64 or null
  (alive at the data's end), `end_kind` String in {`alive`, `dead`, `rugged`}; `end` null exactly when `alive`.
  The universe is every launch, the dead and the rugged included (F-17). The **launch key** is `f"{chain}:{launch_id}"`.
- **venues**: `chain`, `launch_id`, `venue_id` String, `kind` in {`curve`, `pool`}, `order` Int64 (0, 1, … with no
  gap), `start` Int64, `quote_asset` String. Venue 0 starts at `created`; venue *n*+1's `start` is the **migration
  time** from venue *n*, strictly after venue *n*'s start. At most one curve, and if present it is venue 0.
- **swaps**: `chain`, `launch_id`, `time` Int64, `height` Int64, `index` Int64, `holder_id` String, `side` in {`buy`,
  `sell`} (the holder's side), `token_amount` Float64 > 0, `quote_amount` Float64 > 0, `venue_id` String.
- **transfers**: `chain`, `launch_id`, `time`, `height`, `index`, `from_id` String or null (a mint), `to_id` String or
  null (destroyed), `amount` Float64 > 0. Every change of a balance is a transfer, those inside swaps included.
- **labels**: `chain`, `address` String, `class` in {`pool`, `burn`, `contract`, `bridge`, `exchange`}; an address
  once. A curve's account and a pool's account are `pool`.
- **quote_usd**: `quote_asset` String, `time` Int64, `usd` Float64 > 0; time strictly ascending per asset. The USD
  price of an asset at second *s* is the `usd` of its last row with `time ≤ s`, undefined before its first row.
- **observed_until**: an Int64, the last second the data covers: the maximum of the launches' own `observed_until`.
  Each launch is fetched to a fixed age *A* after creation (R-045, default 7 days), so `launches` carries its own
  `observed_until` Int64 (≥ `created`); no event of a launch is later than its own, and every rule that reads
  `observed_until` for a launch (TKH-07, TKH-13's last fold) reads the launch's.

In swaps and in transfers the key is unique within the frame (a swap and its transfer may share one), never null,
and time is non-decreasing in key per chain (TKH-02). A swap's `venue_id` is one of its launch's venues; its time is
at or after `created` and, for a launch with an `end`, at or before it. A `holder_id` is a raw address in phase 9
and an actor from phase 12 (R-042); the harness treats it as an opaque String.

## TKH-04 Holdings at a time, and the supply denominator · held by `test/test_tkh_market.py`

The **balance** of holder *h* in launch *L* at a cell `(t, κ)` is the sum of `amount` over transfers of *L* with
`to_id = h` minus the sum over those with `from_id = h`, taken over transfers whose place is strictly earlier than
the cell (TKH-01; for a grid cell, `time ≤ t`), summed in key order. A balance below `−1e−9 × total minted` is
refused (the transfers are incomplete); one within it is read as 0. The **holders** at the cell are the addresses
with a balance above 0 that are not in labels. The **held supply** `Q(t)` is the sum of their balances. Labelled
addresses are excluded from the denominator, each class reported apart as its share of all positive balances
(`share_pool`, `share_burn`, `share_contract`, `share_bridge`, `share_exchange`); exchange custody is excluded and
stated (answer 8). A cell with `Q(t) = 0` makes no selling or holder label (TKH-10, TKH-11) and is counted
`dropped_no_holders`.

## TKH-05 The input frame and its stamps · held by `test/test_tkh_market.py`, `test/test_tkh_adversarial.py`

What a model reads is one row per grid cell: `chain`, `launch_id`, `t` Int64, then for each input `f` a numeric
column `f` and three stamp columns `f_stamp_time` Int64, `f_stamp_height` Int64, `f_stamp_index` Int64: the place of
the **latest event, row or label window end of any input used to compute it**, the chain being the cell's. A value
that is not null has a stamp; a null value may have a null stamp and is not checked. A fourth column `f_stamp_from`
Int64 holds the lookback's lower stamp (TKH-15). A column ending in `_stamp_time`, `_stamp_height`, `_stamp_index`
or `_stamp_from` is a stamp, never an input; an input without all four, or a stamp without its input, is refused. Data from another chain (a quote asset's USD series) is stamped by its time with the
height and index null, and is then strictly earlier only when `s < t`, or `s = t` for a grid cell.

`check_token_stamps(inputs)` raises `StampRefused` (the equity class, TKH-29) unless every stamp is strictly earlier
than its cell. The message is `input 'f' refused at cell (LAUNCH_KEY, t): stamp (s, h, i) is not strictly earlier`,
for the first input in ascending name order with an offending cell and within it the first cell by (launch key,
t), with ` (and N more cells)` when N > 0. A comparable measured with today's valuation is refused here (TKH-26).

## The price

## TKH-06 The price path: per venue, from qualifying swaps, in USD · held by `test/test_tkh_price.py`

- A swap's **price** is its execution price `quote_amount / token_amount` times the USD price of its venue's quote
  asset at the swap's time (TKH-03); a swap whose quote asset has no USD price then has no price.
- A swap **qualifies** when its venue is the launch's venue active at its time (venue *n* is active from its
  `start` to the next venue's `start`, exclusive) and its USD value `quote_amount × usd` is at least `q_min`
  (default 20.0 USD, in the config hash). Only qualifying swaps make the price: a dust trade cannot make a top. A
  swap on a venue that is not active (a secondary pool) counts in holdings and selling, never in the price.
- The **price path** of a launch is the step function `P(s)`: the price of the last qualifying swap whose time is
  ≤ *s* (the last by key within its second), undefined before the first. It does not jump at a migration: the
  last curve price stands until the pool's first qualifying swap.
- **Death**: for a launch with an `end` *e*, `P(s)` for `s ≥ e` is the **death price**: 0 when `end_kind` is
  `rugged` (liquidity was pulled; no holder can sell), and `P(e)` when `dead` (the last price stands, as a delisting
  return does in HAR-02).
- `P_t` of a grid cell is `P(t)`.

## Targets

## TKH-07 The evaluation grid: which times are labelled · held by `test/test_tkh_targets.py`

The cells of a launch are the times `t = created + a` for each offset *a* of the **grid**: the early offsets
`(60, 300, 900, 1800)` seconds, then every multiple `j × g` for `j = 1, 2, …`, with `g` the **grid step** (default
3,600 seconds; the early offsets and *g* are in the config hash), such that: the launch is alive at *t* (no `end`, or `t < end`); and
`t + H ≤ observed_until`, so the whole window is observed. The last such *j* is the last cell; later times make no
cell and are not counted. Among them a cell is dropped and counted when `P_t` is undefined (`dropped_no_price`)
or when the USD price of the active venue's quote asset at *t* is undefined (`dropped_no_quote`). A cell whose
window holds the launch's `end` keeps its labels (`died_in_window`, and `rugged_in_window` when rugged, counted).
Every result carries these counts; a run that drops more than 5% of its cells says so beside its numbers.

## TKH-08 Top, bottom, top now, bottom now · held by `test/test_tkh_targets.py`

For a cell at *t* and the horizon *H* (seconds; default 86,400, in the config hash; one horizon first, R-041):

- The **top** `U` is the maximum, and the **bottom** `D` the minimum, of: `P_t`; the price of **every** qualifying
  swap with time in `(t, t + H]` (all of them, several in one second included: a top is the highest traded price,
  not the last print of its second); and the death price if `t < e ≤ t + H`. So `U ≥ P_t ≥ D ≥ 0`. (`P(s)` of
  TKH-06, the last print of a second, gives `P_t` and the selling bins; the extremes read every print.)
- **Top now** `y_top = 1` when `U ≤ P_t × (1 + ε)`, else 0. **Bottom now** `y_bot = 1` when `D ≥ P_t / (1 + ε)`,
  else 0 (the mirror in log price). ε is in the config hash; the synthetic default is 0.05, and the real-data
  value is chosen on the design slice (Choices).

## TKH-09 The level bins and the two distributions · held by `test/test_tkh_targets.py`, `test/mirror_tkh.py`

With bin width `w` (a fraction of `P_t`; default 0.01, in the config hash), `u = log1p(w)` (Python `math.log1p`),
and a cap `M` (default 100.0, in the config hash), `J = ⌈ln(M) / u⌉` (463 at the defaults).

- The **top bin** `j* = min(⌊ln(U / P_t) / u⌋, J)` ∈ {0, …, J}: bin *j* < *J* is `[P_t(1+w)^j, P_t(1+w)^(j+1))`, and
  bin *J* is open above. Bin 0 holds "the price never rose a full bin".
- The **bottom bin** `k* = min(⌊ln(P_t / D) / u⌋, J)` ∈ {0, …, J}, with `D = 0` giving *J*: bin *k* < *J* is
  `(P_t / (1+w)^(k+1), P_t / (1+w)^k]`, and bin *J* is open below, a rug's bottom included.
- Computed exactly as written: `math.floor(math.log(U / P_t) / math.log1p(w))` in IEEE double, so a price on a bin
  edge falls wherever that expression puts it, the same in the code and the mirror.
- The **level distributions** are the probability vectors over these `J + 1` bins that a model gives for `j*` and
  for `k*`; the cumulative form from `P_t` outward is their running sum (answer 6), not scored separately.

## TKH-10 The selling target · held by `test/test_tkh_targets.py`, `test/mirror_tkh.py`

For a cell with `Q(t) > 0`: each holder *h* of TKH-04 starts with `remaining_h = balance_h(t)`. Its sell swaps with
time in `(t, t + H]`, in place order, each count `c = min(token_amount, remaining_h)`, and `remaining_h` falls by
*c*: tokens bought after *t* and sold are not supply held at *t*. A counted sale is put in a bin by its own price
*p* (TKH-06; qualifying or not): above side `j = min(⌊ln(p / P_t) / u⌋, J, j*)` when `p ≥ P_t`; below side
`k = min(⌊ln(P_t / p) / u⌋, J, k*)` when `p < P_t`. The clamp at `j*` and `k*` puts a dust sale beyond the path in
the furthest bin reached. A sale with no price is counted in `sales_unpriced` and in no bin.

- `S_top[j]` = (sum of *c* in above-side bin *j*) / `Q(t)`, **defined only for `j ≤ j*`** (bins the price reached);
  `S_bot[k]` likewise for `k ≤ k*`. A bin not reached has no label: absence of selling there is censored, not
  zero (F-13). The sum over both sides is at most 1.
- Sells to exchanges by transfer are not sales (the swap is the sale); their share is reported apart.

## TKH-11 The holder-level event · held by `test/test_tkh_targets.py`

For each cell and each holder *h* with `balance_h(t) ≥ m_h × Q(t)` (default `m_h = 1e−5`, in the config hash; the
smaller are counted in `dropped_dust_holders`): `y_h = 1` when the counted sales of *h* in the window (TKH-10) sum to
at least `δ × balance_h(t)` (default `δ = 0.01`, in the config hash), else 0. A holder cell of a launch rugged in
the window is kept and counted, and scored apart (TKH-21): the holder could not sell (answer 4).

## TKH-12 Episodes and the effective sample · held by `test/test_tkh_targets.py`

Neighbouring cells of one launch share almost all of their window (F-02). A cell's **episode** is
`(launch key, ⌊(t − created) / H⌋)`: cells of one episode lie within one horizon of each other. Every result reports,
beside each number, the count of distinct launches, of episodes and of cells it was computed on (and of holders,
for TKH-11); the effective sample is launches and episodes, never cells.

## Splits

## TKH-13 Walk-forward in seconds, purged and embargoed, after the design slice · held by `test/test_tkh_split.py`, `test/test_tkh_adversarial.py`

Let `T0` be the earliest `created` of the universe. The **design slice** is `[T0, T0 + D)` (default `D` = 30 days =
2,592,000 s, in the config hash). A **fold** is three spans of seconds: training `[a, b)`, embargo `[b, b + E)`,
test `[b + E, c)`.

- `E ≥ H`, refused otherwise (`ValueError` naming the embargo); default `E = H`.
- **Purge**: a training cell at *t* is kept only when `t + H < b` and `t ≥ a`. Test cells are never purged.
- The first fold's `b` is `T0 + max(D, min_train)` (default `min_train = D`); each next fold's `b` is the last
  plus the **step** (default 14 days = 1,209,600 s); `c = b + E + step`. Expanding by default (`a = T0`); a rolling
  window `W` gives `a = b − W`, refused when `W − H < min_train`. A fold exists only when `c ≤ observed_until − H + 1`
  (its whole test span can be labelled); a partial last span is not a fold.
- So **the design slice is in no test span**; its cells may train. ε and every definition chosen on data are
  chosen on design-slice cells only.
- A training label **crosses the embargo** when `t + H ≥ b` or `t < a`; the adversarial test counts them by brute
  force over integer times, independently of this code: non-zero unpurged, zero on every grid cell.
- **A short sample.** The free routes (Solana's public RPC and Helius's free tier; BigQuery's free tier for EVM) give
  a fetched sample `S = observed_until − T0` of at most about six months. The defaults are sized for it: folds
  number `n = ⌊(S − D − E − H + 1) / step⌋`, which is 10 for `S` = 183 days. A run with fewer than 4 folds reports
  that fact beside its numbers (HAR-08's fold axis is then thin), and one with none is refused (`ValueError`
  naming `S`). `test/test_tkh_split.py` holds the 10 folds of a 183-day sample.

No random k-fold, no shuffle across times, no stratified sampling over times, ever (HAR-03, carried).

## TKH-14 The second axis: held-out launch groups (R-014) · held by `test/test_tkh_split.py`

Every launch is in exactly one of `k` groups (default 5): `group_of(launch_key, k, seed)` of the equity harness,
`int(sha256(f"{seed}:{launch_key}".encode("utf-8")).hexdigest(), 16) % k`, with `k` and `seed` in the config hash; an
empty group is refused. The **grid** is folds × groups: cell `(f, g)` trains on fold *f*'s purged training cells of
launches not in *g* and tests on its test cells of launches in *g*; training on fewer than two launches is refused.
A launch's holder cells (TKH-11) follow its launch.

## TKH-15 Nothing fitted for a test cell has a stamp at or after its training end · held by `test/test_tkh_split.py`, `test/test_tkh_adversarial.py`

For each grid cell the runner hands the harness a **fit stamp**: the latest time of anything the fit read: inputs,
the label windows' ends `t + H`, thresholds, positions resolved, normalization and calibration statistics, early
stopping. It is refused (`StampRefused`, naming fold and group) unless it is `< b`. So a threshold used for a test
launch uses only positions resolved before the test time (roadmap 9.3). Early stopping and any calibration map use a
validation slice cut from the end of the purged training span, never the test span (HAR-04, carried).

**The lookback** `L` (default 183 days = 15,811,200 s, in the config hash; Ghost: "6 months is the most we need to
look back to understand the psychology of a person in their current state", R-043): every fitted quantity for a cell at
*t* (a threshold, a comparable, a cohort weight, an own-history count) uses only positions resolved in
`[t − L, t)`. Mechanically, each input of TKH-05 carries a fourth stamp column `f_stamp_from` Int64, the earliest
resolution time of any position it used (null when it used none); `check_token_stamps` refuses `f_stamp_from < t − L`
with the reason `stamp_from s is before the lookback t − L`. The fit hands `fit_from`, the earliest resolution time of
any position it read, beside its fit stamp; it is refused when `fit_from < a − L` (a training cell at `t ≥ a` may
look back `L`, no further).

## Scoring

## TKH-16 What a model hands the harness · held by `test/test_tkh_scoring.py`

Per grid cell `(f, g)`: a **cell frame**, one row per test cell, `chain`, `launch_id`, `t`, `p_top_now` and
`p_bot_now` (Float64 in [0, 1]), `top_dist` and `bot_dist` (List[Float64] of length `J + 1`, every entry > 0, sum
within 1e−9 of 1), `sell_top` and `sell_bot` (List[Float64] of length `J + 1`, entries in [0, 1]); and a **holder
frame**, `chain`, `launch_id`, `t`, `holder_id`, `p_sell` (Float64 strictly in (0, 1)). A missing or extra row, a
null, or a value outside its range is refused (`ProbabilityRefused`, a `ValueError`, naming the frame, column and
first row). A model that cannot give a part hands the climatology of TKH-17 for it and says so in the trials note.

## TKH-17 Climatology: the reference, fitted on training only · held by `test/test_tkh_scoring.py`

For each grid cell, from its purged training cells only: `p̄_top`, `p̄_bot` the means of `y_top`, `y_bot`;
`top_clim[j] = (n_j + 1) / (N + J + 1)`, with `n_j` the training cells whose `j* = j` and *N* their count (add-one,
so no bin is 0), `bot_clim` the same for `k*`; `sell_clim_top[j]` the mean of the defined `S_top[j]` (0 where none
is defined), `sell_clim_bot` likewise; and `p̄_h` the mean of `y_h` over training holder cells (clipped to
[1e−6, 1 − 1e−6]). It is the reference of every skill score and T-06's no-skill forecaster's ground.

## TKH-18 The two instantaneous probabilities and the holder event: Brier, log score, reliability · held by `test/test_tkh_scoring.py`, `test/mirror_tkh.py`

Over a grid cell's *n* test rows with forecast *p* and outcome *y*:

- **Brier** `BS = (1/n) Σ (p − y)²`. **Binary log score** (holder event only) `LS = −(1/n) Σ [y ln p + (1 − y) ln(1 − p)]`.
- **Reliability**: ten bins; a forecast's bin is `bisect.bisect_right([0.1, 0.2, …, 0.9], p)` over those nine
  double literals (so `[0, 0.1), …, [0.8, 0.9), [0.9, 1.0]`); per bin its count `n_b`, mean forecast `p̄_b`,
  outcome rate `ȳ_b`, reported as the curve; the scalar `REL = (1/n) Σ_b n_b (p̄_b − ȳ_b)²` (Murphy's term).
- Scored for `p_top_now`, `p_bot_now` (BS, REL) and `p_sell` (BS, LS, REL). Holder cells of launches rugged in the
  window are scored apart by LS only (`LS_holder_rugged`), and are in no other holder number, climatology's `p̄_h`
  included.

## TKH-19 The level distributions: log score and ranked probability score · held by `test/test_tkh_scoring.py`, `test/mirror_tkh.py`

For a row with vector `q` over bins 0…J and realized bin *r* (`j*` or `k*`):

- **Log score** `−ln q[r]`, mean over rows.
- **Ranked probability score** (CRPS over ordered bins) `RPS = Σ_{m=0}^{J} (F_m − O_m)²`, with `F_m = Σ_{i≤m} q[i]`
  and `O_m = 1` when `m ≥ r`, else 0; not divided by *J* (its unit is bins); mean over rows.

## TKH-20 The selling target: squared error over reached bins · held by `test/test_tkh_scoring.py`, `test/mirror_tkh.py`

`SE = mean over all (row, side, bin) with a defined label of (ŝ − S)²`, with ŝ the row's `sell_top[j]` or
`sell_bot[k]`. Proper for a mean share; unreached bins are not scored (TKH-10).

## TKH-21 Skill, the effective-sample floor, and dispersion · held by `test/test_tkh_scoring.py`, `test/test_dispersion.py` (imported code)

- Per grid cell, a **skill** is `1 − score / score_clim`, where `score_clim` is the same rule applied to TKH-17's
  climatology on the same test rows: `BSS` (Brier), `LSS` (log score), `RPSS`, `SES`. A reference score of 0 makes
  the skill undefined.
- A grid cell whose test rows come from fewer than `min_launches` launches (default 10, in the config hash) has
  every metric undefined.
- Every metric is reported with HAR-08's dispersion over folds and over groups, computed by the equity
  `dispersion` function on the `(fold, group)` cell values (TKH-29). **The memorization flag is read on skill
  scores only** (a Brier is never below 0, so its sd never exceeds its mean's size by chance of sign).
- A result with a positive skill whose group-axis flag is set does not count as beating climatology (R-014).

## Trials

## TKH-22 The config hash · held by `test/test_tkh_trials.py`

A run is identified by the first 16 lowercase hex digits of the SHA-256 of the canonical JSON (HAR-01's exact rule:
sorted keys at every depth, separators `,` and `:`, non-ASCII escaped, NaN refused, an int and a float distinct) of

```
{"harness": "token", "harness_version": "...", "inputs": [...sorted, a name twice refused],
 "target": {"H": 86400, "epsilon": 0.05, "w": 0.01, "M": 100.0, "q_min": 20.0, "grid_early": [60, 300, 900, 1800], "grid_step": 3600,
            "m_h": 1e-05, "delta": 0.01},
 "split": {"E": 86400, "D": 2592000, "min_train": 2592000, "step": 1209600, "window": null,
           "k": 5, "seed": 0, "min_launches": 10, "L": 15811200},
 "model": {"name": "...", "hyperparameters": {...}}, "data_manifest": {...}}
```

`harness_version` is `"0"` while phase 9 builds the harness and `"1"` from the freeze (9.7); a change that moves a
golden raises it by one under a decision. `"harness": "token"` keeps a token run's hash from ever equalling an
equity run's.

## TKH-23 The token trials file, and what a run writes · held by `test/test_tkh_trials.py`

Every run appends to `harness/token_trials.tsv` (git-tracked, append-only; the equity `harness/trials.tsv` is closed
and kept) through the equity `append_trial`, unchanged (TKH-29): HAR-09's header, fields, conflict rule and
`trials_so_far` (lines before this one with the same metric, in this file). `horizon` is *H* in seconds. One line per
metric: `BS_top_now`, `BSS_top_now`, `REL_top_now`, the same for `bot_now`; `LS_top_dist`, `LSS_top_dist`,
`RPS_top_dist`, `RPSS_top_dist`, the same for `bot_dist`; `SE_sell`, `SES_sell`; `BS_holder`, `LS_holder`,
`LSS_holder`, `REL_holder`, and `LS_holder_rugged`. `note` holds `launches=N; episodes=N; cells=N; holders=N`
and the counts `dropped_no_price`, `dropped_no_quote`, `dropped_no_holders`, `dropped_dust_holders`,
`died_in_window`, `rugged_in_window` (holders = holder cells), as `name=N` joined by `; `; `thin_folds=N` when fewer
than 4 folds (TKH-13); and any refusal or failure. A metric that is undefined has no mean and its note says
`undefined: <reason>`. A run's lines are checked for conflicts all together before any is written, so a run is
written whole or not at all.

A run with no trials line is refused by the reporting path: `docs/RESULTS.md` holds no token number without one
(TODO 9.5's check). A result is **reportable** when it has its lines, both axes, the counts above, the findings it
carries, and the goldens unchanged if the harness was touched (HAR-13, carried); otherwise it is a draft.

## TKH-24 Determinism · held by `test/test_tkh_synthetic.py`

HAR-11, carried: same inputs, config and seed, byte-identical output. Every reduction runs over rows sorted by
(chain, launch_id, t, holder_id) or by place, so a frame's row order cannot change a number; every random draw
takes the seed from the config.

## The synthetic token market and the adversarial tests

## TKH-25 The synthetic token market and its planted truths · held by `test/test_tkh_synthetic.py`

`neonrain/tokenharness/synthetic.py` builds a `TokenMarket` from `TokenMarketConfig` and a seed, with one
`numpy.random.default_rng(seed)`, and returns beside it the **truth** (what no real market tells): each actor's
addresses, each actor's sell point and breakpoint, which actors are stable, each launch's planted top time.

- **Two chain shapes at least** (R-042): `fast` (blocks every 0.4 s, so several blocks and many events share a
  second; one block in 500 with no raw time; one in 1,000 a second earlier than its predecessor) and `slow` (blocks
  every 12 s). Times go through `running_time` (TKH-02), whose count the truth records.
- **Launches** created at uniform times; venue 0 a constant-product curve (virtual reserves fixed in the config),
  **migrating** to a pool (venue 1) once its real quote reserve reaches the config's threshold; quote assets with
  their own `quote_usd` series, a seeded geometric random walk at 60 s.
- **Holders** with a sell point (log-normal exit multiple above 1) and a breakpoint (below 1); a share `π_stable` of
  actors keep theirs across launches, the rest redraw per launch (the noise); an actor sells its position when the
  price over its cost basis reaches either. Some actors split over several addresses.
- **A known top hazard**: each launch's buying intensity stops at a top time drawn from an exponential law with the
  config's rate, after which only selling arrives.
- **Dead** launches (no trade after a drawn time, `end_kind = dead`) and **rugged** ones (pool emptied, `rugged`),
  dust prints (a swap under `q_min` at three times the spot price), and a few `exchange` and `burn` addresses.

## TKH-26 The adversarial tests: each red on its break, green on the honest input · held by `test/test_tkh_adversarial.py`

1. **Today's valuation**: a comparable's market capitalization stamped at `observed_until` is refused by TKH-05;
   an own-history input reading a position resolved before `t − L` is refused by TKH-15's lookback.
2. **The dead removed**: removing every dead and rugged launch raises the rate of cells with `y_bot = 1` by at least
   0.05 on the test's market, while removing as many launches at random moves it by less than 0.02; and the biased
   universe has no `died_in_window` cell, itself the alarm.
3. **A label across the embargo**: TKH-13's brute-force count, non-zero unpurged, zero on the grid; an embargo under
   *H* refused; a fit stamp at `b` refused (TKH-15).
4. **A launch memorizer** (launch key → its training mean of `y_top`, unseen launches by hash bucket) scored on the
   grid shows the signature of HAR-08 on BSS over several seeds; the honest pooled stand-in is flagged on none.
5. **Exits without the held positions**: on the truth's stable actors, the mean of observed profit-taking exit
   multiples falls below the planted median sell point (censoring, F-13), while a Kaplan–Meier estimate over all
   positions, censored at the multiple reached, recovers it within the test's band.
6. **No skill (T-06)**: climatology fitted on a seeded random half of each cell's training launches, on a market whose
   top hazard is memoryless and whose inputs carry nothing, has BSS, RPSS and LSS fold-axis means over 100 seeds
   whose mean is at most two standard errors above 0; red when skill is taken against 0.5 or a uniform vector
   instead of TKH-17's climatology.
7. **A stable trait recovered, an absence reported** (T-08's rehearsal): with `π_stable = 0.5` a test-side holder
   model with the actor's own past exits beats the pooled one in `LS_holder` beyond its group-axis dispersion; with
   `π_stable = 0` it does not.
8. **The mirror**: TKH-27.
9. **Chain shapes** (R-042): same-second events ordered by key; a missing raw time and a backward step each taken
   to the running maximum and counted; a frame whose time falls as the key rises refused; a same-second stamp of
   another chain refused.
10. **Migration**: a launch whose top is on its curve, and one whose top is in its pool, give the hand-computed
    `U`; a swap on an inactive venue moves no price.
11. **Dust**: dust prints change no label; with `q_min = 0` the top-now rate falls (red on the rule removed).
12. **Relabelled heights**: heights mapped by a strictly increasing function (`h ↦ 7h + 1,000,003`, and one
    non-affine map), times fixed, give byte-identical labels, splits and scores of every TKH-18 to TKH-21 metric.
13. **Twenty swaps** (TODO 9.2): a hand-built launch of twenty swaps across a migration and a rug gives the labels
    of TKH-08 to TKH-11 computed by hand in a table Ghost can check (R-015d).

## TKH-27 The mirror · held by `test/mirror_tkh.py` (written blind; never edited), `test/test_tkh_mirror.py`

An agent that has read this document and nothing of `neonrain/tokenharness/` writes `test/mirror_tkh.py`: the price
path, TKH-08 to TKH-10's labels, and TKH-17 to TKH-20's scores, by plain loops. On the synthetic market's goldens
seed, every label and score agrees with the harness: integers exactly, floats within a relative 1e−12.

## TKH-28 The goldens and the freeze · held by `test/test_tkh_goldens.py`

At 9.7 the harness's own numbers on one fixed synthetic market (its config and seed written in
`neonrain/tokenharness/goldens.py`, its model the climatology of TKH-17 plus a fixed hand rule) are recorded in
`harness/token_goldens/` with an index of their SHA-256 and `changed_by`, as HAR-14 says for the equity goldens
(12 significant digits, sorted keys, one-space indent, a final line break; undefined is `null`). `scripts/goldens.py`
checks both directories. After the freeze any change under `neonrain/tokenharness/` leaves every golden
byte-identical or comes with a decision in force and a raised `harness_version`.

## TKH-29 The equity harness: what is imported, what is copied, and that it is never edited · held by `test/test_modules.py`, `test/test_tkh_imports.py`

**Imported unchanged** (R-042): from `neonrain.harness.dispersion`, `Axis`, `Dispersion`, `axis`, `averages`,
`dispersion` (TKH-21); from `neonrain.harness.split`, `group_of` and `ticker_groups` (TKH-14; given launch keys,
they take any String); from `neonrain.harness.trials`, `TRIALS_COLUMNS`, `HEADER`, `TrialConflict`, `number`,
`axis_text`, `dispersion_text`, `clean`, `check_file`, `append_trial` (TKH-23); from `neonrain.harness.goldens`,
`rounded`, `dumped`, `sha256`, `first_difference`, `in_force` (TKH-28); from `neonrain.harness.market`,
`LayoutRefused` and `StampRefused`.

**Copied and changed** in `neonrain/tokenharness/`: `trials.config_hash` (it writes the equity keys and its
`HARNESS_VERSION`); `split.folds`, `training`, `testing`, `cell` (calendar positions and a 63-day embargo, against
seconds and `E ≥ H`); `goldens.write`, `check`, `index_text`, `file_problems` (they read the equity version);
`market.check_keys` and `check_stamps` (ticker and date layouts, Date stamps). Each copy carries a line naming its
original. **Not used**: `metrics.py` (accuracy, IC, Sharpe, DSR: F-14 refuses accuracy alone and nothing here
trades), `portfolio.py` (HAR-06's costs: no trading result is scored), `synthetic.py`. The equity harness, its
goldens and `harness/trials.tsv` are never edited; `test/test_tkh_imports.py` holds that the imports above resolve
and that the equity goldens stay identical.

**HAR rules carried**: HAR-01's canonical JSON and conflict rule, HAR-03's fold form, HAR-04, HAR-05, HAR-08,
HAR-09, HAR-11, HAR-12's idea, HAR-13, HAR-14. **Not carried**: HAR-02 (targets), HAR-06 (costs), HAR-07 (metrics),
HAR-10 (the equity synthetic market).

## Choices made here

Each is a choice the roadmap or a decision left open; the coordinator checks each.

1. **The evaluation grid is a schedule from creation, not every swap** (TKH-07): 1, 5, 15 and 30 minutes, then every
   `g` = 3,600 s. Per swap would weight a launch by its activity (a sniped minute thousands of times) and a feed
   predicts on a schedule; hourly cells under a 24-hour window are already near-copies (F-02). The early offsets are
   the coordinator's addition (review, 2026-11-12): a discovery-phase launch's action is in its first minutes and
   many die within the hour, so an hourly grid alone would never label them. Both are in the hash.
2. **Grid cells see second *t* whole** (κ = ⊤, TKH-01): the window `(t, t+H]` starts at `t + 1`, so nothing is both
   known and predicted. The general strict-earlier rule stays for event-anchored cells later (phases 12, 13).
3. **The price is a step function, the last qualifying print in USD at its own time** (TKH-06), so `U ≥ P_t ≥ D`
   and both bin indices start at 0; a quote asset's move between prints moves no price. Execution price (quote over
   token amount), since the routes give amounts, not reserves.
4. **The traded-size rule is a fixed USD floor, `q_min` = 20 USD** (TKH-06): simple, chain-neutral, and in the
   hash; a volume-at-level rule was weighed and left for a decision if dust tests or 10.6 show the floor too weak.
5. **The death price is 0 for a rug, the last price for a dead launch** (TKH-06): "the bottom is where it died"
   read as: a rug leaves nothing to sell into.
6. **Bottom now is log-symmetric**, `D ≥ P_t / (1 + ε)` (TKH-08), so it mirrors the bins; `P_t(1 − ε)` differs
   at second order.
7. **Bins: `w` = 1%, capped at `M` = 100× each way, an open last bin** (TKH-09): 464 bins a side. The cap is mine.
8. **ε for real data**: from the ladder {0.01, 0.02, 0.05, 0.10, 0.20}, the smallest whose design-slice rate of
   `y_top = 1` is at least 0.25 (neither almost never nor almost always, roadmap 9.2); 0.05 on the synthetic market.
9. **Selling counts at most what was held at *t*, in place order, censored on unreached bins** (TKH-10); a dust
   sale beyond the path is put in the furthest bin reached.
10. **The selling target is scored by squared error, not log score or CRPS** (TKH-20): it is a vector of shares, not
    a distribution; roadmap 9.4 says "the same for the selling target", which I read as "a proper score with skill
    and dispersion". Confirmed by the coordinator's review (2026-11-12): squared error is proper for a mean share, and a log score
    would need a distribution the target is not.
11. **The holder event needs a sale of at least `δ` = 1% of the balance**, and holders under `m_h` = 1e−5 of held
    supply are left out (TKH-11): one dust sale is not an exit, and dust holders would swamp the holder cells.
12. **Episodes are horizon blocks from creation** (TKH-12), a count that needs no fitting.
13. **Splits: `E = H`, `D` = 30 days, step 14 days, `min_train = D`, `k = 5`, `min_launches = 10`** (TKH-13, TKH-21),
    sized for Ghost's free routes and a sample of at most about six months: 10 folds on 183 days, the design slice a
    sixth of it. The design slice may train; it is in no test span. A longer paid sample needs no new rule, only
    more folds. Under 4 folds is reported, not refused, since a short honest sample is better than none.
14. **Distribution vectors must be strictly positive** (TKH-16): the log score needs no floor, which would be a
    hidden constant; climatology is add-one smoothed to meet the same rule.
15. **T-06's no-skill forecaster is a half-sample climatology** (TKH-26.6): the reference climatology against
    itself scores 0 by construction and would test nothing.
16. **Holdings from transfers only**; swaps are the trade record (TKH-04). The routes give point-in-time balances
    nowhere (ACCESS-ROUTES §6), so they are rebuilt from complete transfers.
17. **Sales are swaps**; a transfer to an exchange is reported, not counted as sold (TKH-10). Selling through a
    custodian is invisible until it trades; counting deposits would mix custody with exits.
18. **The token trials file is a new file through the unchanged `append_trial`**, with *H* in seconds in `horizon`
    and the sample counts in `note` (TKH-23). HAR-09 says `note` is empty for an ordinary run; this file's rule
    differs, and is stated here.

19. **The lookback `L` = 183 days is in `split` of the hash and is checked by a fourth stamp, `f_stamp_from`**
    (TKH-15; Ghost's decision of 2026-11-12, R-043). On a sample of at most six months it
    binds only at the sample's far end; it is in the contract now so that a longer sample cannot quietly widen it.

**Not settled here**: the numbers of the adversarial bands (TKH-26.2's 0.05 and 0.02 are carried from HAR-10 by
analogy; T-06's and test 7's bands are measured when 9.6 builds the market, as HAR-12's 0.60 was); the synthetic
generator's exact constants (TKH-25 fixes its structure and planted truths; its config dataclass, written with
9.6, becomes part of this document at the freeze); and how an exchange's custody share should be shown in the feed.

## Precisions (2026-11-12, from the builders' and the mirror's questions)

Whose the later ones are: 11, 12 and 14 are T-08's, 13 is T-07's, 15 is T-15's, 16 is T-16's.

Each settles a reading the text above left open; each binds the code and the mirror alike.

1. **TKH-02:** `running_time(heights: list[int], times: list[int | None]) -> tuple[list[int], int]`.
2. **TKH-03:** a frame has exactly its columns (an extra one is refused); a column not named as nullable is never
   null; a label address is unique per (chain, address); every launch has a venue 0 starting at `created`; `end ≥
   created`; a launch's `end`, its venues' starts and its events are at or before its own `observed_until`. The
   first offending row is named in sort order: launches and labels by (chain, id); venues by (chain, launch_id,
   order); swaps and transfers by (chain, time, height, index); quote_usd by (quote_asset, time).
3. **TKH-04:** "total minted" is the sum of mints strictly earlier than the cell; the `share_*` values are 0 when
   no address has a positive balance.
4. **TKH-05:** `check_token_stamps(inputs, lookback=15_811_200)`. A stamp's height and index are both null or both
   set (one without the other is refused). When a cell breaks both rules, the strict-earlier reason is given. A
   null height or index prints as `None`; `t − L` prints as its computed integer.
5. **TKH-07:** the grid is the set of offsets, so an early offset equal to a multiple of *g* makes one cell; a cell
   with neither price nor quote counts once, as `dropped_no_price`; `died_in_window` and `rugged_in_window` count
   kept cells whose window holds the end (`t < end ≤ t + H`).
6. **TKH-10:** a sale that counts nothing (`c = 0`) is in no count, `sales_unpriced` included. TKH-11's sum uses
   the counted amounts, priced or not.
7. **The label frames** (what TKH-08 to TKH-11 produce and TKH-16 to TKH-21 read): a cell frame `chain`,
   `launch_id`, `t`, `created`, `y_top`, `y_bot` (Int64 0/1), `j_star`, `k_star` (Int64), `S_top`, `S_bot`
   (List[Float64] of length `J + 1`, null in a bin not reached, the whole list null when `Q(t) = 0`),
   `rugged_in_window` (Boolean); a holder frame `chain`, `launch_id`, `t`, `holder_id`, `y_h` (Int64 0/1),
   `rugged_in_window`.
8. **TKH-15:** `fit_from` before `a − L` is refused with `StampRefused`; `None` means the fit read no position.
9. **TKH-17, TKH-21:** an empty training span raises `ValueError`; a score over no rows is undefined;
   `min_launches` applies to each frame's own rows (the holder frame's launches are counted apart).
10. **Summation (TKH-17 to TKH-21):** every sum over rows or bins in a score is exactly rounded (`math.fsum`, or an
    equivalent), so the code and the mirror agree within a relative 1e−12 on a skill: a plain float loop over about
    10⁵ squared terms of an RPS missed it by 1.2e−12 (J-099).
11. **T-08's statistic as three trials metrics** (R-051; `docs/RESULTS.md`'s "T-08", written before the run):
    `LSS_holder_own` (the uncapped stratum, the criterion), `LSS_holder_own_capped` and `LSS_holder_own_all`. Per
    (fold, group) cell (TKH-13, TKH-14), each is `S = 1 − LS(b) / LS(a)`, TKH-21's skill with TKH-18's binary log
    score, where (a) is `pooled_hazard` and (b) `own_history` as "T-08" defines them, both fitted on the cell's
    training rows, scored on the same rows: the cell's test holder cells (Precision 7's holder frame, `y_h`) that
    are (i) of a sampled wallet-entry (`holder_id`, `launch_id`) of the holders' histories (R-045 (b)) whose wallet
    has at least 3 past positions as "T-08" counts them; (ii) in the metric's stratum by that entry's `capped` flag:
    false for `LSS_holder_own`, true for `_capped`, either for `_all`; (iii) with (a)'s probability in [0.05, 0.95],
    both ends included; (iv) not of a launch whose `end` is in the window (`t < end ≤ t + H`, Precision 5), so no
    cell rugged or dead in its window is in them. Both models' probabilities are strictly inside (0, 1), as TKH-16
    asks of `p_sell`; sums as Precision 10. A cell is undefined when its rows come from fewer than 2 launches, or
    when LS(a) is 0; this floor of 2 launches replaces `min_launches` for these three metrics only (R-051), so they
    can be defined where `LS_holder` is not. Each is reported with TKH-21's dispersion of its cell values; the line's
    `mean` is the fold-axis mean (HAR-09), and the criterion reads the group axis (mean, sd, `n`) and the fold axis
    (mean, `n`) from the same line. They are not among TKH-23's metrics: only (b)'s run writes them, under (b)'s
    config hash, `horizon` *H*, after its TKH-23 lines and in the order above, through the equity `append_trial`
    (TKH-29), checked for conflicts together with those lines (TKH-23: written whole or not at all). Each one's
    `note` is `launches=N; episodes=N; holders=N; wallets=N` over its scored rows of every test cell (holders =
    holder cells, wallets = distinct `holder_id`), then `thin_folds=N` when fewer than 4 folds, then `undefined:
    <reason>` when no cell is defined. No golden moves for them (TKH-28, R-002); the criterion is read on the
    `LSS_holder_own` line whose `trials_so_far` is 0.
    **Amended 2026-11-14, before any run (R-052 (B) items 6 to 10; no golden moves):** the coordinates of a holder
    cell at second *t* of a sampled wallet-entry are (a) **the multiple** `P_t / (usd(t) × avg_cost)`, `P_t` the
    TKH-07 price in USD, `usd(t)` the last TKH-03 `quote_usd` row of the launch's quote asset at or before *t*,
    `avg_cost` from `neonrain.actors.costbasis.position_at(t)` (quote units a token, the known part only); a null
    `avg_cost`, or no `usd(t)`, is its own sixth bin after the five of the quintile edges; (b) **time held** `t − f`,
    *f* the wallet's first buy in this launch, never reset by a later exit or rebuy; a cell before *f* is not
    scored. This departs from the rehearsal (TKH-26 item 7), which reset the time at each of an actor's buys; (c)
    **the position share** `balance_h(t) / Q(t)` (TKH-04); (d) **the launch age** `t − created`; (e) for (b) only,
    **the own chance** `1 − S(τ + H) / S(τ)`, τ the time held and *S* the Kaplan–Meier survival of the wallet's
    past positions, 1 when `S(τ)` is 0, binned at 0.25, 0.5, 0.75. **A past position** is one per (wallet, other
    token) of its fetched history, opened at its first buy inside the history; its event is the first sell of at
    least 0.01 of the balance built from the history's trades just before that sell, its value the time from the
    opening to that sell; with no such sell it is censored at the wallet's first buy here. An exit by a transfer the
    history does not show is therefore censored, a bias toward patience reported with the run (phase 12); a sell
    with no buy before it in the history is ignored. **The training rows:** both models are fitted on the same rows,
    the training holder cells of scored wallet-entries (at least 3 past positions), of any stratum, under conditions
    (i) and (iv) above; (a) is shrunk with weight 2 toward TKH-17's `p̄_h` of the cell's training frame, and (b)'s
    rate of (the base bins × the own bin) with weight 5 toward (a)'s rate for the base bins, the Kaplan–Meier chance
    itself not shrunk; a bin unseen in training takes (a)'s probability. Both weights are hyperparameters (in the
    config hash). The quintile edges of the multiple, the time held, the share and the age are those of the
    design-slice holder cells of the same kind (of scored wallet-entries, under (iv)); a coordinate with fewer than
    100 such cells has no edges (one bin).
    **The real run's settings (R-057 (3), 2026-11-16, before any run; no golden moves)** are the token harness's
    defaults, `TargetConfig()` and `REAL_SPANS`: *H* 86,400 s, ε 0.05, `w` 0.01, `M` 100, `q_min` 20 USD, the grid
    60, 300, 900 and 1,800 s then every 3,600 s, `m_h` 1e-5, δ 0.01, *D* and `min_train` 2,592,000 s each, step
    1,209,600 s, *E* = *H*, *k* 5, `min_launches` 10 and *L* 15,811,200 s.
12. **T-08's fourth metric, `LSD_holder_own`** (R-053, before any run; no golden moves): per (fold, group) cell,
    `LSS_holder_own`'s S minus the mean of S over 20 curve shuffles, the shuffles' seeds 0 to 19. A shuffle is (b)
    fitted and scored again on the same rows with each scored wallet-entry's Kaplan–Meier curve swapped for
    another's (a permutation of the scored entries, `random.Random(seed).shuffle` of them in sorted order), in
    training and test alike; (a), the edges and the rows are unchanged. The uncapped stratum only; the cell is
    undefined when S is. It is written by (b)'s run under (b)'s config hash, after the three of Precision 11 and
    checked for conflicts with them, with the dispersion of its cell values and the note of `LSS_holder_own`. It
    guards what a null may close (R-053 (2)); it is never the criterion. **Precision 11's last sentence, corrected
    (R-053 (3)):** a base coordinate with fewer than 100 non-null design-slice cells of scored wallet-entries (under
    (iv)) stops the run before any line is written (`ValueError`), on the real data and the synthetic alike; it is
    not one bin.
13. **T-07's statistic as two trials metrics, `BSS_top_agg` and `BSS_bot_agg`** (R-054 (2) 7; `docs/RESULTS.md`'s
    "T-07", before any run; no golden moves). Per (fold, group) cell (TKH-13, TKH-14) and per target, `S = 1 −
    BS(b) / BS(a)`, TKH-18's Brier score of `p_top_now` (for `_top_agg`) or `p_bot_now` (for `_bot_agg`) over the
    cell's test cells (Precision 7's cell frame), where (a) is `momentum` and (b) `aggregate` as "T-07" defines them,
    both fitted on the cell's training cells and scored on the same rows: a cell with null momentum carries TKH-17's
    climatology in both, a cell with a null input of (b) carries (a)'s probability in both. A cell is undefined when
    its test cells come from fewer than `min_launches` (10, TKH-21) launches, or when BS(a) is 0. Each is reported
    with TKH-21's dispersion of its cell values; the line's `mean` is the fold-axis mean (HAR-09). They are not
    among TKH-23's metrics: only (b)'s run writes them, under (b)'s config hash, `horizon` *H*, after its TKH-23
    lines and in the order above, through the equity `append_trial` (TKH-29), checked for conflicts together with
    those lines and (a)'s (written whole or not at all). Each one's `note` is TKH-23's note of the run, then
    `null_momentum=N; null_aggregate=N` (test cells carrying climatology's, and (a)'s, probability), then
    `equal_labels=N`, written only when N > 0: the (fold, group) cells whose training labels were all equal, where
    both models return climatology's probability (R-054 as amended), then `undefined: <reason>` when no cell is
    defined. (Added 2026-12-22, before any real run, no golden moves: every note of the real run ends with
    `incomplete_transfers=N`, the launches left out whole, before any `undefined:`, as T-08's do; J-175.) The criterion is read on the line whose `trials_so_far` is 0.
14. **T-08's phantom control, `LSS_holder_own_moved`** (R-052 (C) 9, added 2026-11-18 before any run; no golden
    moves; the ruling names it "Precision 13", which T-07's two metrics already hold, so it is numbered 14 here):
    per (fold, group) cell, Precision 11's S on the rows `LSS_holder_own` scores (the uncapped stratum, (i) to (iv))
    less those of a never-mover: a wallet-entry with no transfer out of its address placed after its last buy in
    the launch (`t08.never_falls`, the dry assembly's predicate for R-057's phantom bound, one function). Fitted as
    `LSS_holder_own` is (the same probabilities: only the rows scored differ); undefined under the same rules. It is
    written by (b)'s run under (b)'s config hash, after `LSD_holder_own` and checked for conflicts with the lines
    before it, with TKH-21's dispersion of its cell values. Its `note` is Precision 11's over its own scored rows, then
    `never_mover_rows=N/M; never_mover_launches=N/M; largest_launch_rows=N/M` over `LSS_holder_own`'s scored rows
    of every test cell (the never-movers' rows, the launches with such a row, and the largest launch's rows, each
    over the rows or their launches), then the real run's two keys of R-057's amendment, then `undefined: <reason>`
    when no cell is defined. "Adds something" with it at or below 0 or undefined is distrusted first (a transfer
    habit, not patience) and goes to Ghost; it is never the criterion.
15. **T-15's statistic as two trials metrics, `BSS_turn_top` and `BSS_turn_bot`** (R-066; `docs/RESULTS.md`'s "T-15",
    before any run; no golden moves). Per (fold, group) cell and target, `S = 1 − BS(b) / BS(a)`, the Brier score over
    the cell's **live** test cells (a qualifying print in (t − 3600, t]) of a probability of `y_top × (1 − y_bot)` or
    `y_bot × (1 − y_top)`, both from TKH-08's labels; (a) is `activity`, (b) `holders`, as "T-15" defines them. Undefined
    from fewer than `min_launches` (10) launches or when BS(a) is 0. The targets are not TKH-23's, so neither model writes
    TKH-23 lines; the two lines go under (b)'s config hash, in the order above, checked on a copy first. Each `note` is
    `folds=N; live_cells=N; launches=N; positive_launches=N; largest_launch_share=X; skill_a=X; null_holders=N;
    equal_labels=N; incomplete_transfers=N`, then `undefined: <reason>` when no cell is defined.
16. **T-16's statistic, `BSS_turn_top_new` and `BSS_turn_top_high`** (R-067; `docs/RESULTS.md`'s "T-16", before any run; no golden moves).
    Precision 15's S for the turn top, both models fitted once on the old sample and scored on the new launches: the "folds" of the dispersion are the
    creation weeks, the groups TKH-14's hash over the new launches. `_high` is the same on the cells with P_t at least 0.8 of the launch's highest
    qualifying print up to t. Undefined as in Precision 15, whose note they carry, in its order.
