# Decisions, one line each

Written by `python3 -I scripts/decisions_index.py` from `theGhost.md`; do not edit here. Search `### R-012` in theGhost.md for the entry.

| Id | Decision | Status | subject |
| --- | --- | --- | --- |
| R-001 | Python 3.12, PyTorch, and the scientific stack | in force | toolchain |
| R-002 | The harness before the model, and the harness is frozen before the first model trains | in force | method |
| R-003 | Cloud only, no CI, no local runs, for the foreseeable future | in force | environment |
| R-004 | Four horizons, cross-sectional, direction and rank, never price | superseded by R-041 | target |
| R-005 | Walk-forward only, purged and embargoed, every trial counted | in force | method |
| R-006 | Data is regenerated, never committed; its provenance is | in force | data |
| R-007 | Baselines first, and the tree model is a baseline the network must beat | superseded by R-041 | method |
| R-008 | News is scored once by a pinned Haiku, into an append-only ledger, point-in-time | superseded by R-041 | news |
| R-009 | One network until the tabular trunk is proven; its shape is a decision, not a search | in force | model |
| R-010 | Artifacts (weights, ledger snapshots, feature caches) live in an artifact store, not git | superseded by R-016 | environment |
| R-011 | Licensing and publication | in force | license |
| R-012 | The navigation tithe: one commit in eight, one pass per phase | in force | environment |
| R-013 | Nothing here is investment advice, and nothing trades real money without a separate decision | in force | scope |
| R-014 | Held-out ticker groups are the second evaluation axis; dispersion is reported with the mean | in force | method |
| R-015 | Tests are the audit: mutation-tested, readable Python, and the mirror written blind | in force | method |
| R-016 | Data and artifacts live in two private GitHub repositories as plain git blobs | in force | environment |
| R-017 | The lock is compiled by `uv pip compile`; `pip` installs it | in force | toolchain |
| R-018 | A dependency enters the lock in the phase that first imports it, and no version younger than seven days | in force | toolchain |
| R-019 | The largest source file and docs per source line are recorded at tithe passes, not on every commit | in force | agent environment |
| R-020 | A trial's task and pass condition stay out of the repository until it has run | superseded by R-023 | agent environment |
| R-021 | Costs are charged on every trade that could be charged, never netted | in force | method |
| R-022 | A Claude Sonnet agent makes one attempt at a hard code fix, then escalates to Claude Opus | in force | agent environment |
| R-023 | A tithe pass scores the phase's debriefs; the fresh-agent trial is retired | in force | agent environment |
| R-024 | The metric targets re-based after phase 1: source lines, docs per source, the full check | in force | agent environment |
| R-025 | The network lives in this repository and can be lifted out, one way | in force | model |
| R-026 | WIKI's sample ends 2017-11-07; its survivor-only years are reported apart and the bias measured | in force | data |
| R-027 | baselines and training may import universe; CLAUDE.md may grow to 1,400 words | in force | agent environment |
| R-028 | Four of Ghost-Core's tools adopted; Ghost-Core is read only | in force | agent environment |
| R-029 | CLAUDE.md's reading goes into conditional files; always-on rules stay inline | in force | agent environment |
| R-030 | Autonomous development by the roadmap: an escalation ladder, and human items moved back | in force | agent environment |
| R-031 | The fast loop's target re-based to 40 s | superseded by R-060 | agent environment |
| R-032 | Results by period, the DSR line outside the conflict rule, and V defined exactly | in force | harness |
| R-033 | The context canary: every reply starts with "Context Canary" | in force | agent environment |
| R-034 | The tree baseline's hyperparameters, fixed and chosen blind | in force | baselines |
| R-035 | A speed change to the frozen harness: `portfolio.daily` partitions its scores by date once | in force | harness |
| R-036 | A baseline's golden is its trials lines, held by hash, never recomputed | in force | harness |
| R-037 | The network's shape is the multilayer perceptron (R-009's decision, phase 4) | in force | network |
| R-038 | Dependency updates are read before they come in (Suite Builder's posture, 2026-11-01) | in force | supply chain |
| R-039 | Token posture: the cheapest tier the gate can check, and a coordinator that stays small (Suite Builder, 2026-11-01) | in force | agent environment |
| R-040 | The project's main direction after phase 4: holder behaviour on public blockchain data | superseded by R-041 | direction |
| R-041 | The project is the holder-behaviour direction: the probability of a top or a bottom, read from holders' minds | in force | direction |
| R-042 | The ruling tier's rulings for phase 8 and 9: this repository, waiting items, the token harness's time | in force | method |
| R-043 | Free routes first, and six months of a holder's history | in force | data |
| R-044 | Chain extracts live in a Cloudflare R2 bucket, named by content hash | in force | data |
| R-045 | The sampled universe: daily creation windows, a hashed subsample of holders, a fixed age per launch | in force | data |
| R-046 | Save freely on a session branch; only `main` is gated; the end-of-turn hook is answered by a push | in force | agent environment |
| R-047 | T-08 tests the patience trait first, on the free routes; level traits wait for its answer | in force | data |
| R-048 | Three test tiers: the gate in minutes, a medium set at each tithe, mutation as a nightly sweep | in force | agent environment |
| R-049 | A pump.fun launch's end: dead or alive at its fixed age; rugs are a separate extract | in force | data |
| R-050 | SOL's USD series is read on chain, from Orca's SOL/USDC pool, every 300 s | in force | data |
| R-051 | T-08's kill criterion, written before the run | in force | method |
| R-052 | The actors module's cost basis, and the rulings for T-08's 10.4 (b) | in force | method |
| R-053 | T-08's second round: the reproduction rule, LSD_holder_own, B9 corrected, and R-052 (C) | in force | method |
| R-054 | T-07's rulings (the ruling tier's fifth round): the code's home, the placeholders, the probe, the definitions | in force | method |
| R-055 | The EVM chains one at a time: Avalanche's C-Chain first, then Ethereum | in force | data |
| R-056 | Avalanche's extractor: built and its census fetched now; the universe; the V4 pool's liquidity read, not assumed; the order of work | in force | data |
| R-057 | T-08's real run: the vault labelled `contract` by a structural rule, the median corrected, the run's settings, the manifest, the sweep | in force | method |
| R-058 | Avalanche's labels: the launchpad's mint rule, the batch reader, the floors read on scored rows, the decoder, the order | in force | data |
| R-059 | The front end: a page on this machine over the frames on disk, no packages, no score, no prediction yet | in force | scope |
| R-060 | The fast loop's target re-based to 60 s | in force | agent environment |
| R-061 | The future heatmap: one column at a moment, built from each wallet's sell point | in force | scope |
| R-062 | A local profile: the viewer on Ghost's Windows machine | in force | environment |
| R-063 | Local runs are allowed: R-003's "no local runs" clause is lifted | in force | environment |
| R-064 | Inputs in Neon-Rain-Data, outputs in Neon-Rain-Artifacts; the viewer's chain data mirrored there and pulled from a clone | in force | data |
| R-065 | The WIKI prices and their feature tables removed; the equity metrics kept | in force | data |
| R-066 | T-15: a live token's turns, scored beyond its activity | in force | method |
| R-067 | T-16: T-15's turn top confirmed or dropped, once, on launches no trial has seen | in force | method |
