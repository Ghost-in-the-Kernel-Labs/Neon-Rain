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

### 8.1 The chains and their access routes

Plan: roadmap 8.1. The ledger needs no licence; each route's terms are read for commercial use, redistribution and
derived products (a feed is one), quoted with their URL and date, and a route recommended for each chain family.
Done but for acceptance: `docs/ACCESS-ROUTES.md` (Helius for Solana, BigQuery for Ethereum and Avalanche; Bitquery
the fallback whose terms allow commercial use outright).
Waits: Ghost, acceptance of `docs/ACCESS-ROUTES.md` and a plan's cost, asked 2026-11-12.
Check: the record names the route, the terms' date and each clause relied on; Ghost has accepted it.

### 8.2 Reachability

Plan: roadmap 8.2: the route's host on Ghost's allowed list; one launch's swaps fetched and counted.
Waits: Ghost, the route's host on the environment's allowed list, asked once 8.1 has quoted the terms (2026-11-12).
Check: a finding in `docs/FINDINGS.md` beside NR-F-01, with the volume and the time one launch's history cost.

### 8.3 The storage decision

Plan: roadmap 8.3. Accounts and cost are Ghost's, after 8.2 measures one launch's volume.
Waits: Ghost, the store and its cost, after 8.2 (2026-11-12).
Check: a decision in force; one extract round-trips by content hash.

### 8.4 This repository or a sibling, and the module layout

Plan: roadmap 8.4 and §3.6, as R-042 ruled: this repository; the token modules added to `docs/modules.json`
(`chain`, `tokenharness`, `tokenbaselines`, and the others of §3.6 as their phases open); `scorer` removed;
MOD-01 "no module imports a model client"; MOD-04 retired.
Check: `docs/modules.json` holds the layout; `test/test_modules.py` green.

### 8.5 Glossary

Plan: roadmap 8.5; the terms of P-08 are in `docs/GLOSSARY.md` (2026-11-12), each to be checked against its
first use in code. Check: `test/test_glossary.py`.

### 8.6 Tithe pass 8

Plan: `docs/rules/tithe.md`; with `CLAUDE.md`'s rows, this file and `docs/HANDOFF.md` rewritten to the roadmap.
Check: as the rules say.

## Phase 9: the crypto harness, adversarially tested and frozen

Nothing that fits anything to data, baseline or model begins until 9.6 passes (R-002). Phase 9 reads no real data,
so it proceeds while 8.2 and 8.3 wait (R-042); phase 10 waits for phase 8's Check.

### 9.1 The contract: `docs/TOKENHARNESS.md`, TKH-01 onward

Plan: roadmap 9.1, with R-042's rulings: time is integer UTC seconds of the block's timestamp; slots and heights
only an opaque tie-break key (chain, height, index); a stamp is strictly earlier in (time, key); a `holder_id` that
is a raw address in phase 9 and an actor from phase 12; a launch's price a sequence of venues (bonding curve, then
pool) with a migration time; *H*, ε and the bin width parameters in the config hash. It names the equity harness
functions imported unchanged and what is copied. Written from 8.1's field lists.
Check: the document's doc test holds its invariant ids, unique and in order, each with a test named beside it.

### 9.2 Targets

Plan: roadmap 9.2. Check: a hand-built launch of twenty swaps gives the hand-computed labels.

### 9.3 Splits

Plan: roadmap 9.3. Check: by brute force, independently of the split code: no training label's window overlaps a
test time; no fitted quantity for a test cell has a stamp at or after it.

### 9.4 Scoring rules

Plan: roadmap 9.4. Check: each rule against a hand-computed case, and against a naive reimplementation (9.6).

### 9.5 The trials file for tokens

Plan: roadmap 9.5. Check: a run without its trials line is refused.

### 9.6 The synthetic token market and the adversarial tests

Plan: roadmap 9.6, with R-042's additions: at least two chain shapes (sub-second and multi-second cadence,
same-second ties, a missing timestamp), a launch that migrates from its curve to a pool, and a test that relabels
heights with the times fixed and requires every score identical.
Check: every adversarial test red on its break and green on the honest input; T-06 inside its band.

### 9.7 Freeze

Plan: roadmap 9.7. Check: goldens from the synthetic market; `scripts/goldens.py` shows every golden identical.

### 9.8 Tithe pass 9

Plan: `docs/rules/tithe.md`. Check: as the rules say.
