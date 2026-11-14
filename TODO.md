# TODO: the open items, in order

The roadmap as a chain: items are done in this order, never out of it, and an item that cannot be
done as written stops the chain and goes to Ghost. Each item's plan is its step in docs/ROADMAP.md
§6, by the same number; its check is the roadmap's, copied here. A done item moves to `docs/DONE.md`
with its number kept. `test/test_todo.py` (phase 0.5) holds this file: headings in numeric order,
and the first open item has a check: a line that begins `Check:` (mid-line it does not count; 2.6
was red for it, J-068). An item whose only remaining step is Ghost's approval carries a line beginning
`Waits: Ghost,` with what was asked and when; the chain passes it to the next item whose roadmap step does not
depend on it, and the check falls on that item (R-042). "Hard" never makes an item wait.

## Phase 0: founding

## Phase 1: the harness

Nothing under `neonrain/models/` or `neonrain/baselines/` begins until 1.6 passes (R-002).

## Phase 2: real data

The source is Quandl's WIKI prices (Ghost, 2026-10-24, J-041): about 3,000 US companies, daily
OHLCV, dividends, splits and adjusted columns, public domain, frozen since 2018-04-11. The raw export
is staged in `neon-rain-data` (`raw/wiki/`, five parts, its hash on `data/MANIFEST.md`; J-042). The
sample is 1998-01-02 to 2017-11-07: the calendar's first year to the last session before the feed's
holes (R-026, NR-F-07; the plan's first date was 2017-12-29). Every result on it is reported for two
periods apart, before 2014-04-01 (survivor-only) and from it (R-026, NR-F-03). 

## Phase 3: baselines

Nothing under `neonrain/baselines/` existed before this phase; 1.6 passed, so it may begin (R-002).
WIKI's licence is accepted for private research and a portfolio piece (D-002, in `neon-rain-data`):
its results may be reported, none licensed or sold. Every result is for two periods apart (R-026).

## Phase 8: the ground

The equity direction ended on 2026-11-12 (R-041): phase 4 closed unfinished and phases 5 to 7 were dropped
(`docs/DONE.md`); phase numbers are never reused, so the on-chain phases are 8 to 17 (`docs/ROADMAP.md` §6, which
maps them to R-040's O1 to O4). The chains: Solana first, then Ethereum and Avalanche through one EVM adapter.


## Phase 9: the crypto harness, adversarially tested and frozen

Nothing that fits anything to data, baseline or model begins until 9.6 passes (R-002). Phase 9 read no real data,
so it ran while 8.2 and 8.3 waited (R-042); phase 8's Check is met, and phase 10 follows 9.8.


## Phase 10: the universe, the falsifying test and the aggregate probe

Solana, by R-045's design and R-047: patience first. Nothing here changes the frozen token harness (R-002); each
trial's expectation is written in `docs/RESULTS.md` before its run.

### 10.1 The universe

Plan: `docs/ROADMAP.md` §6, 10.1.
Check: counts by month in `docs/FINDINGS.md`: launched, dead, rugged, alive; the
share of launches the route could not return is stated (F-17).

### 10.2 Swaps and holdings, by raw address

Plan: `docs/ROADMAP.md` §6, 10.2.
Check: swaps and transfers manifested and stored per 8.3, holdings at any time
read back by hash.

### 10.3 Cost basis by raw address

Plan: `docs/ROADMAP.md` §6, 10.3.
Check: unit tests against hand-built wallets; on real data the supply with
unknown basis is measured and stated.

### 10.4 Does a wallet's own history predict its selling? (T-08)

Plan: `docs/ROADMAP.md` §6, 10.4; R-047, NR-F-13.
Check: the kill criterion written before the run; the run, its
trials lines and the expectation set against it. If (b) adds nothing, per-wallet psychology is closed as a finding.

### 10.5 Aggregate features (T-07)

Plan: `docs/ROADMAP.md` §6, 10.5.
Check: each feature stamped and a glossary term; T-07's expectation written first.
Open (J-112): the family is `neonrain/actors/aggregates.py`, its home and its docs/modules.json entryPoints
for Ghost or the ruling tier; T-07's PLACEHOLDERs in docs/RESULTS.md (model form, crypto momentum's setting, *W*,
θ, the launch floor, the metric names, a power probe) are fixed before T-07 runs.

### 10.6 What a top looked like

Plan: `docs/ROADMAP.md` §6, 10.6.
Check: a measurement on the design slice only, written as a finding.

### 10.7 Tithe pass 10

Plan: `docs/rules/tithe.md`.
Check: as the rules say.
