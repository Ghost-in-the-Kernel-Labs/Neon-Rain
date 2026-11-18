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

Last review: 5d9a380 (2026-11-16, the review of eleven debriefs, J-124: verdicts in the journal, entries wiped)

## Entries

### 2026-11-16 R-057 (5)'s scoped mutation sweep (Claude Opus, strong tier)
- **Task:** run the scope's mutants (neonrain.actors, scripts.checks.t08*, neonrain.chain.labels), kill or explain each survivor.
- **Opened:** CLAUDE.md, theGhost.md R-057, docs/MUTATION.md, pyproject.toml [tool.mutmut], scripts/mutation_sweep.sh, scripts/survivors.py, scripts/checks/mutation.py, mutmut's `__main__.py` (filtering, stats), the scope's seven source files and their tests, test/test_tkh_imports.py, test/conftest.py, neonrain/tokenharness/market.py (`strictly_earlier`, `check_swaps`), docs/JOURNAL.md, this file.
- **Complaints:** every `mutmut run` (scoped or full) stops at "failed to collect stats. runner returned 1" with no reason shown: `test_tkh_imports.py`'s index_text case reads source text, and mutmut's trampolines push its "Copied from" line out of the six lines it reads, so the stats run fails; the scoped glob was blamed first. MUTATION.md says how to explain a survivor but not that the code a slow test alone reaches is "no tests" under mutmut (slow tests are deselected), which is half of this scope. J-080's "drop a no-op argument, do not explain it" collides with a worker brief that forbids touching the scope's source.
- **Suggestions:** MUTATION.md: a line that a stats-run failure is a failing test in `mutants/` (run pytest there to see it), and the `PYTEST_ADDOPTS=--deselect` workaround until the test is fixed; a line on "no tests" mutants and what to do with code only a slow test reaches.

### 2026-11-16 R-057 (5)'s sweep, second pass on the coordinator's rulings (Claude Opus, strong tier)
- **Task:** fix the histories' unstable sort, the sweep's deselect, drop position_at's no-op argument, and fast tests for every "no tests" mutant of the scope.
- **Opened:** scripts/checks/t08.py, t08_real.py, t08_lines.py, t08_probe.py, t08_synthetic.py, neonrain/actors/costbasis.py, neonrain/tokenharness/targets.py (`grid`), trials.py (`write_run`), scoring.py (`Climatology`), market.py (`Holdings`, `Ledger.at`), price.py (`launches`), synthetic.py (creation times), historyfetch.py, labelpass.py, scripts/mutation_sweep.sh, docs/MUTATION.md, test/test_t08*.py, scripts/metrics.py's output.
- **Complaints:** a fast pin of `t08.run` needs a market small enough to run in each mutant (about 3 s here) yet over MIN_EDGE_CELLS; nothing says which is the smallest that works, so it was found by trying. The 400-line ceiling counts test files, which the fast loop said only after the tests were written.
- **Suggestions:** MUTATION.md could carry the "brute-force the mutated code itself" recipe (`MUTANT_UNDER_TEST=<name>` with `PYTHONPATH=.` inside `mutants/`, a digest against the clean run, a killed mutant as control), which made every equivalence here checkable.

### 2026-11-16 Avalanche's step 7: R2, manifest rows, measured cost, counts (Claude Opus, strong tier)
- **Task:** TODO 10.8 step 7: the labelling pass if one exists, the histories to R2, the two manifest rows, NR-F-18's cost by measured counts, R-056 (1)'s counts and R-051's floors.
- **Opened:** CLAUDE.md, TODO.md 10.8, theGhost.md R-056 and R-057, data/MANIFEST.md, docs/HANDOFF.md, docs/ROADMAP.md §6 (Avalanche), docs/FINDINGS.md NR-F-15, NR-F-18 to NR-F-20, neonrain/chain/labels.py, ends.py, arena.py (`frames`), evm.py (`liquidity_counts`), scripts/chain/label.py, r2.py, scripts/checks/labelpass.py, avaxcensus.py, avaxframes.py, avaxhistory.py, historyfetch.py (its index), launchfetch.py (`read_index`), r2store.py, neonrain/tokenharness/split.py, docs/TOKENHARNESS.md TKH-13, TKH-14, TKH-21.
- **Complaints:** no routing row names the Avalanche fetch (the phase 10 row names Solana's scripts only); where 10.1's counts are recorded is in TODO's Check line, not in a row. The run logs keep only a command's final summary, so a resumed fetch's earlier requests are lost from them.
- **Suggestions:** a row (or the phase 10 row) naming `scripts/checks/avax*.py` and `scripts/chain/avax_*.py`; the fetch commands could append each invocation's summary with a timestamp, so a resumed run's cost sums from its log.

### 2026-11-16 R-058 (5)(ii): Avalanche's mint rule, the batch reader, the label command's chain (Claude Opus, strong tier)
- **Task:** record R-058, build its step (ii) offline (the pure mint rule, the batch reader beside `read_windows`, `--chain avalanche`, month counts by creation month), count the catch on the 8 stored batches, the scoped mutation of the rule's module.
- **Opened:** CLAUDE.md, theGhost.md R-055 to R-057, docs/decisions.md, TODO.md 10.8, neonrain/chain/labels.py, arena.py, scripts/checks/labelpass.py, avaxframes.py, launchfetch.py (`SCHEMAS`, `read_index`), t08_real.py (`verify`), scripts/chain/label.py, avax_census.py, avax_quote.py, test/test_chain_labels.py, test_labelpass.py, tkh_frames.py, docs/MUTATION.md, scripts/mutation_sweep.sh, docs/rules/done.md, docs/JOURNAL.md, this file.
- **Complaints:** the ruling's "outside the migration's transaction" cannot be read from the frames, which carry no transaction hash (only arena's docstring and the pool venue's `start` say where the migration is); a builder learns that only by reading arena.py whole. `labelpass.create_buyers`' `index // 1000` is Solana's index convention, stated only in labelpass's constant, so whether `label` is chain-neutral is not said anywhere a builder of another chain would look. The phase 10 routing row still names no Avalanche file.
- **Suggestions:** TKH-03 or arena's docstring could state each chain's `index` convention in one table (Solana: transaction x 1000 plus place; Avalanche: the block's log index), and the frames' known gaps (no transaction hash); a routing row for Avalanche's scripts (as the previous entry asked).

### 2026-11-16 R-058's amendment: Avalanche's create buyers by create block (Claude Opus, strong tier)
- **Task:** record the ruling tier's amendment to R-058 (the migration's reading; Avalanche's create buyers), build `labelpass.create_block_buyers` with its chain dispatch and the two counts, count them on the stored batches, the scoped mutation.
- **Opened:** CLAUDE.md, theGhost.md R-053, R-054, R-057, R-058, TODO.md 10.8, scripts/checks/labelpass.py, launchfetch.py (`SCHEMAS`), neonrain/chain/arena.py (`swap_row`, `curve_swaps`, `frames`), scripts/chain/label.py, test/test_labelpass.py, test_label_avalanche.py, tkh_frames.py, docs/MUTATION.md, scripts/mutation_sweep.sh, docs/rules/done.md, docs/JOURNAL.md, this file.
- **Complaints:** how an amendment is recorded (a dated "Amended" bullet after Why, the Source line naming it with its J id) is learned only by reading two earlier entries; theGhost.md's header says who may write but not the amendment's form. This log's last entry (R-058 (5)(ii)) is written twice, with a stray copy of the entry before it between them.
- **Suggestions:** one line in theGhost.md's header on the amendment form; the next review removes the duplicate entry.

### 2026-11-16 Tithe commit after R-058's amendment (Claude Opus, strong tier)
- **Task:** the tithe commit due after seven (steps 1, 3, 5): one routing fix, and the duplicate J-129 debrief the previous entry reports.
- **Opened:** CLAUDE.md, docs/rules/tithe.md, docs/AGENT.md, this file, docs/MUTATION.md (J-125's suggestions: acted on earlier), scripts/metrics.py, scripts/checks/metrics.py (`routing_files`, `measure`), scripts/checks/agent_table.py (`verdict`).
- **Complaints:** the duplicate J-129 debrief is not in the log on `main` or any branch (each commit's log holds each entry once; ffcd35d added it once), so the previous entry's report was of an uncommitted copy. tithe.md step 5 says "commit nothing" while the tithe commit's brief and the guard ask for a commit. Where the routing table's 5-file ceiling counts (the Start here cell only) is said in `routing_files`' docstring, not in AGT-04.
- **Suggestions:** tithe.md step 5: "commit nothing" for a pass, the tithe commit's commit made by its brief's branch. AGT-04 could say a row's ceiling counts its Start here cell.

### 2026-11-16 The labelling pass's survivors, with ends and rugs (Claude Opus, strong tier)
- **Task:** kill or explain every surviving mutant of `scripts/checks/labelpass.py`, `neonrain/chain/ends.py` and `rugs.py` before the pass's real run.
- **Opened:** CLAUDE.md, docs/MUTATION.md, scripts/mutation_sweep.sh, scripts/survivors.py, scripts/checks/mutation.py, theGhost.md R-057 (5), docs/journal J-125 to J-127, the three source files, test/test_labelpass.py, test_label_avalanche.py, test_chain_ends.py, test_chain_rugs.py, tkh_frames.py, launchfetch.py, r2store.py, neonrain/tokenharness/market.py (`event_rules`), docs/TOKENHARNESS.md (place, TKH-02), docs/JOURNAL.md, this file.
- **Complaints:** whether a file was in an earlier sweep's scope is only in theGhost.md's R-057 (5) text and in the absence of MUTATION.md rows; nothing lists the scopes run. `scripts/survivors.py` on a scoped run's results prints every other module's rows as stale, burying the one line that matters (`unexplained: 0`). Polars swallowing a "error" warnings filter cost a run.
- **Suggestions:** MUTATION.md: a short table of the scopes swept (files, commit, journal id); `survivors.py --only <prefix>` for a scoped run; a line that polars' warnings are tested by recording them.

### 2026-11-16 rugs' step-back guard (Claude Opus, strong tier)
- **Task:** stop the rugs run, naming the launch, when a launch's print times step back in (height, index) order; tests, scoped mutation, a journal note.
- **Opened:** CLAUDE.md, neonrain/chain/rugs.py, neonrain/chain/ends.py (`PLACE`, `qualifying_swaps`' sort), test/test_chain_rugs.py, test/test_chain_edges.py, test/tkh_frames.py, docs/TOKENHARNESS.md (TKH-02), docs/MUTATION.md (the rugs rows, the scoped-run lines), scripts/mutation_sweep.sh, docs/rules/done.md, docs/JOURNAL.md, J-131, TODO.md, this file.
- **Complaints:** the brief's "the mutation row for rugs" has no single home: MUTATION.md holds survivors only, and a scoped run's per-module counts live in the journal; `survivors.py` on a scoped run still lists every other module as stale. Nothing says whether adding a function shifts mutmut's numbering of explained mutants (it does not: names are per function), which is the first worry before touching an explained module.
- **Suggestions:** MUTATION.md: a line that mutant names are numbered per function, so a new function leaves the existing explanations' names standing; the `survivors.py --only <prefix>` of the last debrief.

### 2026-11-16 R-058 (4): Avalanche's history decoder, stopped at the rows (Claude Opus, strong tier)
- **Task:** build the decoder from Avalanche's history rows to the wallet's trades, or report what the rows lack.
- **Opened:** CLAUDE.md, theGhost.md R-057 and R-058, scripts/checks/t08_real.py (`read_histories`, `history`), t08.py (`past_positions`), historyfetch.py, avaxhistory.py, neonrain/chain/arena.py (its docstring), the local histories.jsonl and census batches (read-only, counts), docs/JOURNAL.md, this file.
- **Complaints:** avaxhistory.py says the rows are "kept whole" but not what the Data API's transaction listing holds (no logs; transfers and internal calls only where the wallet is a party), which decides whether a decoder is possible; that was learnt only by scanning the file. T-08's `HISTORY` drops `quote_amount` while `historyfetch.TRADES` carries it, so "the shape T-08's past positions take" has two readings.
- **Suggestions:** avaxhistory.py's docstring: one line naming what a stored row lacks (logs, others' legs); `t08_real.HISTORY`'s comment: that the quote is not read by past positions.

### 2026-11-16 R-058 (4): Avalanche's history decoder, built on the second amendment (Claude Opus, strong tier)
- **Task:** record the ruling tier's answer to J-133, check its unchecked point, build and mutate the decoder, count it over the local histories.
- **Opened:** theGhost.md R-058, scripts/checks/t08.py (`past_positions`, `MIN_PAST`), t08_real.py (`summary`, `past_counts`), neonrain/chain/arena.py (`read_transfers`, the constants), evm.py (`party`), docs/modules.json, docs/MUTATION.md, scripts/mutation_sweep.sh, TODO.md 10.8, test/test_chain_labels.py, docs/journal.
- **Complaints:** my own J-133 wrote "an internal call to it" for a count taken as "to or from"; the ruling tier quoted the number and the words, which then disagreed, and only the decoder's run showed it. Nothing names which command (v) means by "the committed command": `t08_real.summary` reads Solana's window folders, not an Avalanche checkpoint.
- **Suggestions:** a measurement handed to the ruling tier should carry the exact predicate beside each count (the scratch script's condition); TODO (v) could name the command and the reader it needs on Avalanche.

### 2026-11-16 R-058's third amendment: the readings and Avalanche's histories reader (Claude Opus, strong tier)
- **Task:** record the amendment, change the burn mark, rerun the census match, build the readings and the reader, mutate.
- **Opened:** theGhost.md R-058, neonrain/chain/arena_history.py, scripts/checks/t08_real.py (`read_histories`, `entries`, `verify`, `Histories`), t08.py (`first_buys`), avaxhistory.py, launchfetch.py (`read_index`), data/MANIFEST.md (the histories' row), scripts/chain/avax_histories.py, test/test_t08_real.py, test/tkh_frames.py, docs/MUTATION.md.
- **Complaints:** where the histories' parts sit is written only in MANIFEST's row ("cut at line ends into `histories_00.jsonl` to `histories_06.jsonl`"), with no script that cuts them or reads them, so the reader's layout was taken from the local folder. A mutant run started while docs are mid-edit fails its stats run on the journal index, with only "runner returned 1" to say so.
- **Suggestions:** the cut into parts could be a committed command beside `avax_histories.py`, naming `parts/`; MUTATION.md's stats-run line could name the journal index as the usual culprit after a journal edit.

### 2026-11-16 (5)(v)'s Avalanche path in `scripts/t08.py real` (Claude Opus, strong tier)
- **Task:** an Avalanche dry assembly behind `real --chain avalanche`, tested on hand-built inputs, mutated, Solana unchanged.
- **Opened:** scripts/t08.py, scripts/checks/t08_real.py (`assemble`, `real_inputs`, `market`, `readiness`), labelpass.py (`read_batches`, `read_quote`, `CatchError`), avaxt08.py, test/test_t08_real.py (`cli`), test/test_label_avalanche.py (the batch fixtures), test/tkh_frames.py, test/test_readability.py.
- **Complaints:** the readability rules (no `*args` in a helper) are only in test_readability.py; a mutmut stats run fails on them with "runner returned 1" and nothing else, so the cause was found by running the suite inside `mutants/`.
- **Suggestions:** the coding rules test_readability.py holds could be listed in one line of docs/AGENT.md or MUTATION.md's stats-run note.

### 2026-11-17 Front end slice (iii), Solana, offline (Claude Opus, strong tier)
- **Task:** a public-route live fetch for one pump.fun mint, the server's `--live-solana` switch, and the equality check as a command, no request sent.
- **Opened:** theGhost.md R-059, scripts/checks/frontlive.py, frontend.py, frontnames.py, launchfetch.py, quoteusd.py, avaxclient.py, neonrain/chain/pump.py, scripts/frontend.py and its page, test/test_frontlive.py, test_frontend.py, test_frontnames.py, test_launchfetch.py, test_chain_pump.py, test_quoteusd_public.py, docs/ACCESS-ROUTES.md §7, docs/journal/J-141-150.md.
- **Complaints:** that `getTransaction` lacks Helius's `transactionIndex` (which `pump` keys every row by) and that `getSignaturesForAddress` carries it is written only in ACCESS-ROUTES §7's prose and a fake's field; nothing near `pump.py` says which RPC shapes it accepts.
- **Suggestions:** one line in `pump.py`'s docstring: a public-route row is `getTransaction`'s result plus its signature's `transactionIndex` (`frontlive_sol.transaction`).

### 2026-11-18 The viewer on Windows, step 1 (Claude Opus, strong tier)
- **Task:** make `scripts/frontend.py` start on Windows, a test that holds it, a viewer-only lock, `docs/LOCAL.md`.
- **Opened:** CLAUDE.md, docs/rules/dependencies.md, docs/rules/done.md, scripts/frontend.py, scripts/checks/{avaxclient,frontlive,frontend,frontheat,frontnames,frontrecord,imports,modules,supply_chain}.py, scripts/chain/avax_quote.py, requirements.lock, docs/SUPPLY-CHAIN.md, theGhost.md (R-003, R-059), docs/AGENT.md, docs/JOURNAL.md.
- **Complaints:** no routing row covers the front end or a script's portability, so the path was found by importing the viewer and listing sys.modules. CLAUDE.md sits one word under its armed target, so a new document cannot get a row there without cutting another.
- **Suggestions:** a row for the front end (`scripts/frontend.py`, `scripts/checks/frontend.py`, `docs/LOCAL.md`, R-059, R-062) when the next tithe frees words.


### 2026-11-18 R-062 step 2: the viewer's data pull (Claude Opus, strong tier)
- **Task:** `scripts/pull_data.py` from a committed list of hashes, with Ghost's own token in `scripts/chain/r2.py`.
- **Opened:** CLAUDE.md, docs/LOCAL.md, scripts/chain/r2.py, scripts/checks/{r2store,portable,filelock,frontend,frontheat,frontnames,frontrecord,metrics,manifest}.py, scripts/frontend.py, test/test_{portable,r2store}.py, data/MANIFEST.md, docs/modules.json, pyproject.toml, theGhost.md (R-062), docs/JOURNAL.md.
- **Complaints:** that a file under `data/` needs a MANIFEST row was found only in `scripts/checks/metrics.py` (`unlisted_datasets`); that `/home/user/nr-data/universe/` is a partial copy of `sol/windows` is written nowhere.
- **Suggestions:** one line in data/MANIFEST.md's preamble: every file in `data/` has a row. A note in HANDOFF on which folder of nr-data is the viewer's Solana universe.

### 2026-11-18 Tithe: the front end's routing row (Claude Opus, coordinator)
- **Task:** the eighth commit's tithe: one improvement, the row two debriefs of 2026-11-18 asked for.
- **Opened:** docs/rules/tithe.md, CLAUDE.md, docs/NAVIGATION-LOG.md.
- **Complaints:** CLAUDE.md sits at its word cap, so a row costs a trim elsewhere; the coordinator's rule that each worker gets its own worktree (J-148) lives only in the journal.
- **Suggestions:** at the next review, a line in `docs/rules/coordinator.md`: a worker gets its own `git worktree`, and a commit names its files (J-148).

### 2026-11-18 R-059's fifth amendment: the live demo (Claude Opus, strong tier)
- **Task:** the newest launches, a young launch's refresh, Avalanche alone in AVAX, LOCAL.md's rehearsal.
- **Opened:** CLAUDE.md, theGhost.md (R-059 and its amendments), scripts/checks/{frontlive,avaxcensus,avaxclient,frontend,frontheat,launchfetch,filelock,portable}.py, scripts/frontend.py, scripts/frontend/index.html, neonrain/chain/{arena,arena_history,evm}.py, test/{avax_fake,test_frontlive,test_frontend,test_avax_census,test_chain_arena}.py, docs/LOCAL.md, docs/JOURNAL.md, TODO.md.
- **Complaints:** what the Data API's launchpad transactions carry (that a create's row names no token) is written nowhere; arena_history's docstring hints legs are only the address's own, which was the clue. Solana's server answers were tested without naming the page's network set, so hiding Solana broke three other files' tests.
- **Suggestions:** a line in avaxcensus's docstring on what a create row holds (a method and a transaction, no token). The front-end row could name `test/avax_fake.py` and `test/test_frontlive.py` as the fakes to model on.

### 2026-11-18 The viewer's standalone package; macOS in the viewer's lock (Claude Opus, strong tier)
- **Task:** `scripts/export_viewer.py`: the viewer's closure, page, lock and a reviewer's README, with the Avalanche sample; then the macOS wheels.
- **Opened:** CLAUDE.md, scripts/checks/portable.py, scripts/frontend.py, scripts/checks/frontrecord.py, scripts/frontend/index.html, scripts/checks/frontheat.py, docs/LOCAL.md, data/viewer.tsv, docs/ROADMAP.md §0 and §2, docs/rules/dependencies.md, docs/SUPPLY-CHAIN.md, theGhost.md R-062, requirements(-viewer).lock, test/test_frontrecord.py, test/test_portable.py, docs/JOURNAL.md, this file.
- **Complaints:** that `requirements.lock` already holds every platform's wheel hash (so a platform added to the viewer's lock needs no guard change) is said only in J-152's journal entry; the brief assumed otherwise. The viewer's "data folder inside the repository" refusal was written as "inside the script's own root", which only showed up when the package's own `data/` was refused. dependencies.md says where a new dependency's reason goes, not where a platform added to an existing lock is recorded.
- **Suggestions:** SUPPLY-CHAIN's lock line could say "uv's lock holds every PyPI file's hash" in so many words; dependencies.md a line: a wheel of a locked version for another platform is an amendment of the lock's decision, hash-checked, not an update.

### 2026-11-18 Slice (ix): the profit column beside the heatmap (Claude Opus, strong tier)
- **Task:** a one-moment vertical view of the holders' cost basis at the last trade, its numbers, the R-061 sentence.
- **Opened:** CLAUDE.md, theGhost.md (R-059 and its amendments, R-061), scripts/checks/frontheat.py, neonrain/actors/costbasis.py, scripts/frontend.py, scripts/frontend/index.html, scripts/checks/portable.py, test/test_frontheat.py, docs/modules.json, pyproject.toml, docs/rules/done.md, docs/LOCAL.md, TODO.md, docs/JOURNAL.md, this file.
- **Complaints:** R-059's Held by did not list `frontheat.py` or its test, so "add your files" first meant finding where the heatmap was held. Where Playwright and its browsers are on the box (`/opt/node22/lib/node_modules/playwright`, `/opt/pw-browsers`) is written nowhere in the repository.
- **Suggestions:** the front-end row could name `neonrain/actors/costbasis.py` (every heatmap number is its rules); a line in docs/AGENT.md on how to take a page's screenshot here.

### 2026-11-18 Slice (x): the past exits of the holders (Claude Opus, strong tier)
- **Task:** R-059's sixth amendment: the exit index CLI, the reader, the panel, R2 and the viewer list.
- **Opened:** CLAUDE.md, theGhost.md R-059, the feasibility study's scripts (scratchpad), neonrain/chain/arena_history.py, arena.py, neonrain/actors/costbasis.py, scripts/checks/{frontheat,frontcolumn,frontend,viewerlist,portable,avaxhistory,manifest}.py, scripts/frontend.py, scripts/frontend/index.html, scripts/viewer_list.py, scripts/chain/r2.py, data/MANIFEST.md, data/viewer.tsv, docs/MUTATION.md, pyproject.toml, docs/LOCAL.md, docs/rules/done.md, docs/JOURNAL.md, TODO.md, test/test_frontheat.py, test/test_viewerlist.py.
- **Complaints:** the history line's layout (which keys a row carries, that internal transactions are there) is in no docstring; it was read off a real line. `portable.closure` is the only import-closure walker that takes an entry point, which a test of "nothing imports X" needs; finding it took a search.
- **Suggestions:** avaxhistory's docstring could list a stored row's keys; `imports.py` or `portable.py` could say in its docstring that `closure` serves any entry point.

### 2026-11-19 R-064: the viewer's data mirrored in Neon-Rain-Data, the pull from a clone (Claude Opus, strong tier)
- **Task:** mirror `data/viewer.tsv`'s files into Neon-Rain-Data's `chain/` with D-003 and D-004, `pull_data.py --source`, `docs/LOCAL.md`'s two-clone path, R-064, the proof from the clone.
- **Opened:** CLAUDE.md, both CLAUDE.md, README.md and theGhost.md of Neon-Rain-Data, data/viewer.tsv, scripts/pull_data.py, scripts/checks/pull.py, r2store.py (`get`), portable.py, test/test_pull.py, docs/LOCAL.md, theGhost.md R-016, R-041, R-044, R-056, R-062, R-063, data/MANIFEST.md, scripts/checks/ghost.py, docs/JOURNAL.md, scripts/frontend.py (`--help`, the heatmap route).
- **Complaints:** no row names the viewer's data pull or its list (`pull_data.py`, `viewerlist.py`, `data/viewer.tsv`): the front-end row names `docs/LOCAL.md`, which names them, one step away. The data repository's "never edit a file in place" said nothing of a file whose path is fixed by a list (a growing checkpoint). `r2.py get` fails with a bare traceback when the destination's folder does not exist. Nothing warns that a blob-less clone from a local path loops on lazy fetches, which made the sparse route untestable here.
- **Suggestions:** add `scripts/pull_data.py`, `scripts/checks/pull.py` and `data/viewer.tsv` to the front-end row; `r2.py get` could make the destination's folder or refuse in one line; a refresh step for the mirror in `scripts/viewer_list.py` (copy each changed file into a Neon-Rain-Data clone, hash-checked) would make D-003 (f) one command.

### 2026-11-19 Tithe: a commit names its files (Claude Opus, coordinator)
- **Task:** the eighth commit's tithe: one improvement, the line the tithe of 2026-11-18 asked for.
- **Opened:** docs/rules/tithe.md, docs/rules/coordinator.md, docs/NAVIGATION-LOG.md.
- **Complaints:** none new.
- **Suggestions:** none.

### 2026-11-18 The labelling pass, the manifest rows, NR-F-15 final, the dry assembly (Claude Opus, strong tier)
- **Task:** HANDOFF step 3 up to `t08.py real` without `--run`.
- **Opened:** CLAUDE.md, docs/HANDOFF.md, scripts/chain/label.py, scripts/checks/labelpass.py, scripts/t08.py, scripts/checks/t08_real.py, theGhost.md (R-050, R-057), TODO.md, docs/DONE.md, docs/FINDINGS.md, data/MANIFEST.md, docs/ACCESS-ROUTES.md, docs/MUTATION.md, docs/journal (J-129, J-159 to J-162), docs/JOURNAL.md, docs/rules/done.md.
- **Complaints:** the label pass and the dry assembly disagree on what "the series covers the universe" means: the pass marks the launches past the series' end `no_usd_price` and goes on, the assembly refuses on any launch past it, priced or not; nothing said so until the run. The mutation scope is named three ways (R-057 (5) as modules, HANDOFF as fa2e191, MUTATION.md not at all), so the file list for the diff had to be built by hand. R-050's and the journal's dates (2026-11-19) are a day ahead of the session's clock and the logs (2026-11-18 UTC).
- **Suggestions:** a line in MUTATION.md listing T-08's scope as paths; one sentence in `t08_real.py`'s docstring (or R-052 (B) 11) on whether unpriced launches count against the series' end.

### 2026-11-18 The series' end ruled: the extension, the pass rerun, the dry assembly, the t08 sweep (Claude Opus, strong tier)
- **Task:** the ruling tier's ruling on J-163's refusal: extend SOL/USD to a kept row, rerun the pass, record, the dry assembly, the scoped sweep of `scripts.checks.t08*`.
- **Opened:** the ruling (scratch), scripts/chain/quote_usd.py, scripts/checks/quoteusd.py (`fetch`, `grid`), theGhost.md (R-050, R-052), docs/MUTATION.md, scripts/mutation_sweep.sh, scripts/survivors.py, test/test_portable.py, test/test_pull.py, the documents of J-163.
- **Complaints:** the scoped sweep stopped at "failed to collect stats" for a cause MUTATION.md names (a test failing inside `mutants/`) but a second time over: two viewer-lock tests added after J-125 fail on any mutated tree, and `mutation_sweep.sh` was not told; only running pytest inside `mutants/` showed them. `survivors.py` fed one module's results reports every other module's lines as stale, which reads like a finding and is not.
- **Suggestions:** the viewer-lock checks (`portable.problems`) could ignore an `import mutmut` line, or the sweep's deselect list could live in one place (pyproject's `pytest_add_cli_args`) that a scoped run by hand also gets; `survivors.py` could take a module prefix and judge stale lines only inside it.

### 2026-11-18 T-08's incomplete transfers: R-057's amendment, the rule, the dry assembly, the sweep (Claude Opus, strong tier)
- **Task:** record R-057's amendment of 2026-11-18 and NR-F-22; build the rule that leaves a launch with incomplete transfers out whole, its counts and notes; the dry assembly with the ledger check and the phantom bound; tests; the scoped sweep; the records.
- **Opened:** CLAUDE.md, the ruling (scratch), the investigation's scripts (scratch), scripts/checks/t08_real.py, t08.py, t08_lines.py, scripts/t08.py, neonrain/tokenharness/market.py (`Ledger`, `settle`), targets.py (`grid`, `launch_labels`), price.py, trials.py (`note`), test/test_t08_real.py, test_t08_real_assembly.py, test_t08_synthetic.py, test_t08_pins.py, t08_small.py, scripts/checks/readability.py, docs/MUTATION.md, scripts/mutation_sweep.sh, docs/journal/J-161-170.md, theGhost.md (R-057, R-050), docs/FINDINGS.md, docs/RESULTS.md, TODO.md, docs/HANDOFF.md, docs/JOURNAL.md, docs/rules/done.md, docs/modules.json, pyproject.toml.
- **Complaints:** "the cells the run builds" is nowhere one function: `targets.launch_labels` picks them inline (price, then quote), so a predicate over them repeats three lines of selection, and only the dry assembly's full `targets.labels` proves the two agree. The existing test fixture of `t08_real` had an incomplete launch (a transfer out of a curve that was never minted to), which nothing had read until a rule did. The brief's "a new t08_*.py added to also_copy" contradicts R-053's third amendment item 2 (scripts/checks is a mutated source, not copied); the amendment was found only by reading theGhost.md.
- **Suggestions:** a harness helper naming a launch's kept cells would let a predicate call it instead of copying the selection (a TKH-28 change, so for the ruling tier); MUTATION.md could carry the scoped run's three deselects as one copyable line until `mutation_sweep.sh` has them.

### 2026-11-18 T-08 widened: the amendments, every holder window, the phantom control (Claude Opus, strong tier)
- **Task:** record the ruling's four amendments, fetch the other 137 holder windows, the dry assembly on 183, `LSS_holder_own_moved`, the scoped sweep.
- **Opened:** CLAUDE.md, the ruling (scratch), theGhost.md (R-045, R-051, R-053, R-057), docs/JOURNAL.md, docs/journal/J-161-170.md, docs/RESULTS.md ("T-08"), scripts/chain/histories.py, scripts/checks/historyfetch.py, neonrain/chain/windows.py, scripts/checks/t08.py, t08_lines.py, t08_real.py, t08_incomplete.py, test/test_t08_pins.py, test_t08_synthetic.py, t08_small.py, test_historyfetch.py, test_chain_windows.py, docs/TOKENHARNESS.md (Precisions), docs/MUTATION.md, scripts/mutation_sweep.sh, pyproject.toml, TODO.md, docs/HANDOFF.md, data/MANIFEST.md, this file.
- **Complaints:** the brief's "Precision 13" was already T-07's; only reading the Precisions list showed it. R-052 (C)'s text lives in R-053 (7), not in R-052, so "R-052 (C) item 9" had no obvious home. `/home/user/nr-data/sol/histories` had no `index.tsv` (it lives beside it as `histories_index.tsv`), so a `--store` rerun would have refetched the 46 windows; nothing says to copy it back first. `t08_real.entries` refuses any window outside `holder_window`, so widening the fetch's command alone would have broken the assembly.
- **Suggestions:** data/MANIFEST.md's histories row could say "copy `histories_index.tsv` to `histories/index.tsv` before a resume"; the TOKENHARNESS Precisions list could carry a one-line index of numbers and owners (11, 12, 14: T-08; 13: T-07).
