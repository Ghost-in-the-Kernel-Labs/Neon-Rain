# Navigation log: what agents found hard to find

Each new task goes to a fresh worker at its scored tier (no context carried from an earlier task), and the
coordinator reviewing it pushes it (`docs/rules/tiers.md`, R-039). At the end of its task the agent debriefs here: one entry,
its complaints and suggestions about finding its way (routing rows, documents, names, rules that were
unclear), not about the task's code. Ghost's rule, 2026-10-23 (J-027).

**The review, at every tithe pass and every ten commits or so** (`docs/rules/tithe.md` step 4) (`scripts/precommit.sh` prints how many since the last):
read the entries for what agents converge on. With nothing actionable, wipe the entries and go on.
With something actionable, wipe the entries too, and review each item for validity first; act on the
valid ones (a routing row, a document, a name), and take any open question to the ruling
tier (`docs/rules/tiers.md`). Record the review in the journal, then set the line below to the review's commit.

Last review: a7abac5 (2026-11-14, after the T-08 probe, J-111: four debriefs given verdicts, entries wiped)

## Entries

### 2026-11-14 TODO 10.5: T-07's expectation and the aggregate features (strong tier)
- **Task:** T-07's expectation in docs/RESULTS.md before any feature; supply in profit, cost distance, holder concentration and new money, stamped by TKH-05, each a glossary term, with tests; no run.
- **Opened:** CLAUDE.md's feature-family row, TODO.md 10.5, docs/ROADMAP.md §3.6 and §6 (phase 10, phase 11, trials), theGhost.md R-040, R-041, R-050 to R-052, docs/modules.json, docs/RESULTS.md "T-08", docs/TOKENHARNESS.md TKH-01 to TKH-08, TKH-15, TKH-18, TKH-21 and Precisions 1 to 4 and 11, neonrain/features/{returns,common}.py, neonrain/actors/costbasis.py, neonrain/tokenharness/{price,market}.py, scripts/checks/t08.py, test/test_actors_costbasis.py, docs/GLOSSARY.md, docs/rules/done.md, docs/JOURNAL.md.
- **Complaints:** the feature-family row points at `neonrain/features`, the equity family (per ticker per day, may import `universe` and `ledger`), which cannot import `actors`; ROADMAP §3.6 puts supply in profit in `tokenbaselines`, which may import `tokenharness` and `chain` but not `actors`. No row or module says where a token feature lives, so the home is a choice (J-112). The readability rule against `*args` met only by running the loop (done.md says it; the row does not).
- **Suggestions:** a CLAUDE.md row "A token feature (phase 10 on)" naming its module once Ghost places it; ROADMAP §3.6's `tokenbaselines` (or a `tokenfeatures` module) to list `actors` among its imports.

### 2026-11-14 TODO 10.5 / T-07: R-054 recorded, T-07's code built (strong tier)
- **Task:** record the ruling tier's fifth round; fill T-07's placeholders and Precision 13; new money over min(W, t − created); T-07's models, lines and power probe with tests; no probe, no calibration.
- **Opened:** the round's rulings (scratch), docs/RESULTS.md "T-07" and "T-08", theGhost.md R-051 to R-053, docs/TOKENHARNESS.md TKH-16 to TKH-23 and Precisions 7, 11, 12, scripts/checks/t08*.py, scripts/t08.py, neonrain/actors/aggregates.py and its tests, neonrain/tokenharness/{price,scoring,split,trials,targets}.py, test/test_t08*.py, test/test_readability.py, docs/modules.json, pyproject.toml, docs/JOURNAL.md, docs/GLOSSARY.md.
- **Complaints:** T-08's code was the model and was enough; nothing said that TKH-21's 10-launch per-cell floor leaves every cell of T-08's synthetic setup undefined (about 2 launches a test cell), found only by a smoke run on a non-probe seed. The function-length limit (39 lines) is in test_readability, not named by the brief's row.
- **Suggestions:** a ruling that fixes a floor for the real run could say whether the synthetic probe keeps it, as R-053's fourth round did for the 80 launches.

### 2026-11-14 T-07: rounds 6 and 7 recorded, the calibration, the power probe (strong tier)
- **Task:** R-054's two amendments; the floor argument, the all-equal-labels fix, two planted arms, the truncation test; the calibration on seeds 0 to 2 (stopped once, resumed under round 7); the probe on seeds 3 to 12 once; NR-F-17 and RESULTS.md's power statement.
- **Opened:** the round 6 rulings (scratch), theGhost.md R-053 and R-054, docs/RESULTS.md "T-07", docs/TOKENHARNESS.md TKH-16 and Precisions 7 and 13, scripts/checks/t07*.py and t08_synthetic.py, scripts/t07.py, test/test_t07*.py, docs/FINDINGS.md NR-F-16, docs/JOURNAL.md, docs/journal/J-111-120.md, TODO.md, docs/rules/done.md, neonrain/tokenharness/{market,price,synthetic}.py (TokenMarket, launches, Truth).
- **Complaints:** the truncation check needed the synthetic Truth (the planted top times), which `t08_synthetic.synthetic` drops; the mechanism script rebuilt the market with `synthetic.build` to get it. A calibration ladder of doublings with a narrow band can step over it; the rule's stop was found only after the runs.
- **Suggestions:** a calibration rule could name its fallback (finer rungs, midpoints) with the ladder, as round 7 did, so a worker does not stop on it; `t08_synthetic.synthetic` could hand the Truth beside the market.

### 2026-11-14 TODO 10.7: tithe pass 10 (strong tier)
- **Task:** every step of docs/rules/tithe.md: re-measure, fix what the notes found, verdicts on the two debriefs above and J-111's open items, CLAUDE.md's phase 10 row within the word budget.
- **Opened:** docs/rules/tithe.md, docs/AGENT.md, docs/NAVIGATION-LOG.md, scripts/precommit.sh, docs/JOURNAL.md, docs/journal/J-111-120.md, scripts/checks/metrics.py, the heads of scripts/t0*.py, scripts/chain/*.py, scripts/checks/{t0*,labelpass,historyfetch}.py and neonrain/actors/*.py, TODO.md, docs/DONE.md, theGhost.md R-054, docs/modules.json, docs/GLOSSARY.md, scripts/checks/{pointers,readability,glossary,todo}.py, docs/rules/done.md, docs/ROADMAP.md §6.
- **Complaints:** tithe.md's step 5 says "commit nothing" and gives the TODO move to the reviewer, while the brief asked for commits on the branch (R-046, squashed by the coordinator) and TODO moves: the brief was followed, the log's entries and the journal left to the reviewer. The brief's "say position (time, height, index)" clashes with the glossary, where a position is a holding and the word for (time, height, index) is place. The phase 10 row routed to no code ("none yet") while phase 10 had some twenty files.
- **Suggestions:** tithe.md could say what a worker's pass commits when a coordinator reviews and squashes it (a ruling-tier question, not a tithe edit).

### 2026-11-15 TODO 10.1: SOL's USD series through the public RPC (strong tier)
- **Task:** measure Solana's public RPC for R-050's series, check it against a day of the Helius checkpoint, build `--route public` with offline tests, amend R-050, ACCESS-ROUTES §7; no bulk fetch.
- **Opened:** CLAUDE.md, theGhost.md R-050 (and the amendment form of R-053, R-054), scripts/checks/quoteusd.py, scripts/chain/quote_usd.py, test/test_quoteusd.py, docs/ACCESS-ROUTES.md, docs/HANDOFF.md's data lines, docs/rules/done.md, docs/JOURNAL.md, docs/journal/J-111-120.md, docs/GLOSSARY.md (head), pyproject.toml (ruff, also_copy), scripts/checks/glossary.py (head), docs/AGENT.md (one row).
- **Complaints:** the fast loop's "Largest source file" metric (under 400 lines) is met only by running it: adding a second fetcher to quoteusd.py took it to 413 and the code was tightened to 398; the brief named the file, a split would have been outside the working set. test/ is not a package (`from test.x import` fails); the shared helpers are imported as `from test_quoteusd import`, which nothing says.
- **Suggestions:** the data row of CLAUDE.md (or done.md) could name the 400-line ceiling beside the 39-line one; quoteusd.py is at 398, so the next change to it should split the public route into its own module.
### 2026-11-16 R-055: Avalanche first, its launchpad and routes measured (strong tier)
- **Task:** record Ghost's order of the EVM chains (R-055), measure Avalanche's launchpad, one launch, both free routes and an AVAX/USD route, and write the plan (ROADMAP §6), the finding (NR-F-18) and ACCESS-ROUTES §8; no extractor.
- **Opened:** CLAUDE.md, theGhost.md R-041 to R-050 (and the head), docs/decisions.md, docs/ROADMAP.md (§1, §3.7, phases 8 to 10), docs/ACCESS-ROUTES.md, docs/FINDINGS.md (the table, NR-F-12, NR-F-14), docs/TOKENHARNESS.md TKH-01 to TKH-04, neonrain/chain/pump.py (head), neonrain/chain/windows.py (head), TODO.md, docs/JOURNAL.md, docs/journal/J-111-120.md, docs/rules/done.md, docs/NAVIGATION-LOG.md, docs/GLOSSARY.md (head).
- **Complaints:** NR-F-14 already measured Avalanche's routes in a line, and nothing pointed from ACCESS-ROUTES §3 to it, so the brief's "Avalanche section" of ACCESS-ROUTES held less than FINDINGS did; the ROADMAP has no home for a chain's plan that is not a numbered phase (phases 10 to 15 are Solana's in practice), so the plan went in as an unnumbered §6 section before "Trials".
- **Suggestions:** CLAUDE.md's phase-10 row could say that a second chain's plan lives in ROADMAP §6 under the chain's name; ACCESS-ROUTES could carry one line per finding that measured a route (NR-F-12, NR-F-14, NR-F-18).
### 2026-11-16 R-056: Avalanche's ruling recorded, its offline decoders (strong tier)
- **Task:** record the ruling tier's Avalanche answers (R-056) with the manifest design in ROADMAP §6 and TODO 10.8; build the offline EVM and launchpad decoders with tests on hand-built fixtures; no fetch.
- **Opened:** CLAUDE.md, the rulings file, theGhost.md R-052 to R-055, docs/FINDINGS.md NR-F-18, docs/ROADMAP.md §6 "Avalanche's C-Chain", docs/ACCESS-ROUTES.md §8, docs/TOKENHARNESS.md TKH-01 to TKH-06, neonrain/chain/pump.py, tx.py, windows.py, test/test_chain_pump.py, docs/modules.json, data/MANIFEST.md, scripts/checks/todo.py, readability.py, docs/journal (J-118), the raw responses outside git.
- **Complaints:** the brief sent me to data/MANIFEST.md for Solana's universe rows (T0, end seconds, seed), and it has none: the bounds live as `SAMPLE_FIRST_DAY`/`SAMPLE_DAYS` and the seed as `SEED` in neonrain/chain/windows.py, the R2 indexes in HANDOFF; NR-F-18 says the trade event has 8 words and the receipts show 9; the readability check refuses `*args` in tests too, which a fixture's word encoder wants (not obvious until it fails); the journal index must be regenerated (`scripts/journal_index.py`) after an entry, which CLAUDE.md's journal row does not say.
- **Suggestions:** data/MANIFEST.md could carry Solana's universe row now (bounds in seconds, seed, the two R2 index hashes), since R-056 and later chains copy it; CLAUDE.md's "Writing down what happened" row could name `scripts/journal_index.py`.
### 2026-11-16 TODO 10.8 step 3: Avalanche's pilot (strong tier)
- **Task:** run every pilot check of R-056 on ids 113,366, 113,417 and about 10 consecutive ids within about 2,000 public requests; fix the decoders where it shows them wrong; NR-F-19; no bulk fetch.
- **Opened:** CLAUDE.md, theGhost.md R-056, TODO.md 10.8, docs/ROADMAP.md §6 "Avalanche's C-Chain", docs/FINDINGS.md NR-F-18, docs/ACCESS-ROUTES.md §8, neonrain/chain/evm.py, arena.py, test/test_chain_arena.py, docs/modules.json, docs/JOURNAL.md, docs/journal/J-111-120.md, docs/GLOSSARY.md (tail), the previous worker's scratch client, the raw responses outside git.
- **Complaints:** the brief's "section 4's The pilot list" is the inline list in R-056 (4) step 3, repeated as ROADMAP §6 step 3; ROADMAP's pool cost (8,000 `eth_getLogs` for 8 pools) did not follow from its own 100-block cap (7 days is about 5,700 windows a pool); arena.py was at 387 lines, so any fix needed the split the brief allowed, and the new file's types had to come in under TYPE_CHECKING to avoid an import cycle, which ruff's ANN001 forces.
- **Suggestions:** a fetch plan could state its per-item request arithmetic beside each total, so a wrong total shows on reading; the 400-line ceiling could be named in the phase-10 row (as the previous debriefs asked).

### 2026-11-16 TODO 10.8 steps 4 to 6: Avalanche's bulk-fetch commands (strong tier)
- **Task:** build and test the quote, census and histories commands with R-056's shared limiter; a smoke run; no full run.
- **Opened:** CLAUDE.md, theGhost.md R-056 and R-050, docs/FINDINGS.md NR-F-18 and NR-F-19, TODO.md 10.8, docs/ROADMAP.md §6, docs/ACCESS-ROUTES.md §8, neonrain/chain/evm.py, arena.py, arena_pool.py, windows.py, pump.py (Extract, merge), scripts/chain/launches.py, quote_usd.py, r2.py, scripts/checks/launchfetch.py, historyfetch.py, quoteusd.py, r2store.py (signatures), readability.py (limits), test/test_chain_arena.py, test_launchfetch.py, test_manifest.py, data/MANIFEST.md, docs/JOURNAL.md, the pilot's scratch client and scripts.
- **Complaints:** NR-F-19's quote cost (2 requests a point) counted no header for the swap's own second, which R-050's row time needs, nor the second header a first-block search needs; `data/MANIFEST.md`'s table cannot hold an escaped pipe (an absolute value written `\|x\|` splits the row); the Data API's Cloudflare refuses urllib's User-Agent, which only the pilot's scratch client knew.
- **Suggestions:** a cost estimate could name each request a unit of work makes (headers included); ACCESS-ROUTES §8 now records the User-Agent and the transfers endpoint's block bounds.
