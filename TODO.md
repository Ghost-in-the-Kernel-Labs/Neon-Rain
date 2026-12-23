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
maps them to R-040's O1 to O4). The chains: Solana first, then Avalanche's C-Chain, then Ethereum, through one EVM adapter (R-055).


## Phase 9: the crypto harness, adversarially tested and frozen

Nothing that fits anything to data, baseline or model begins until 9.6 passes (R-002). Phase 9 read no real data,
so it ran while 8.2 and 8.3 waited (R-042); phase 8's Check is met, and phase 10 follows 9.8.


## Phase 10: the universe, the falsifying test and the aggregate probe

Solana, by R-045's design and R-047: patience first. Nothing here changes the frozen token harness (R-002); each
trial's expectation is written in `docs/RESULTS.md` before its run.
T-07's power probe and real run (10.5 is in DONE) are tracked in `docs/RESULTS.md`'s "T-07"; the real run waits
on the SOL/USD series.

### 10.4 Does a wallet's own history predict its selling? (T-08)

Plan: `docs/ROADMAP.md` §6, 10.4; R-047, NR-F-13.
Waits: Ghost, 2026-12-22: T-08 ran and reads "weak"; the second probe gives power 7 of 10 (NR-F-23); what follows is Ghost's.
Check: the kill criterion written before the run; the run, its
trials lines and the expectation set against it. If (b) adds nothing, per-wallet psychology is closed as a finding.
The real-data assembler is built (`scripts/checks/t08_real.py`, `scripts/t08.py real`, J-122); its dry assembly
refused on the missing labels and the partial SOL/USD series, as R-052 (B) 11 asks. Both exist now (2026-11-18, J-163);
it refused on the series' end, and after the ruling and the extension it exits 0 (step 7, J-164).
R-057's order (the ruling tier, 2026-11-16):
- [x] 1. R-057 recorded; the `contract` label rule (`neonrain/chain/labels.py`): over 183 windows one address, 1,166
  launches (J-123).
- [x] 2. `t08_real.entries` leaves out a labelled address (`labelled_address` 290): capped 6,997 (6,932 scored on 561
  launches), uncapped 2,219; the contract's swap share (0.102) and latest age (69,263 s) in the summary.
- [x] 3. The manifest's five keys under `--run` (exit 2 otherwise), window files checked against their index hashes;
  `data/MANIFEST.md`'s Solana rows.
- [x] 4. Precision 11's sentence naming the real run's settings; R-057 cited at `REAL_SPANS`; the pin test.
- [x] 5. The dated corrections (R-053, NR-F-16, NR-F-20, RESULTS "T-08", `t08_synthetic.py`, `t08_real.py`).
- [x] 6. The labelling pass when the SOL/USD series is whole (then the series' and labels' manifest hashes).
  Its run is also the step-back check of every Solana window (J-132): `rugs.in_place_order` stops it, naming the launch,
  if a print's raw time steps back in (height, index) order; a stop goes to the ruling tier (sort by time, or `running_time`).
  Run 2026-11-18, exit 0, no stop: 4,608 priced, 56 `no_usd_price` (window day_182); hashes in `data/MANIFEST.md` (J-163).
- [x] 7. The dry assembly for the counts of record (the uncapped median of record). Refused 2026-11-18 on the series'
  end (J-163); the ruling tier's ruling of 2026-11-18 (J-164; R-050's and R-052's amendments of that date): option 1
  (`short_series` over the priced launches only) refused, the guard would be emptied; the series extended by R-050's
  rule, one point at a time, to the first kept row (2 points, row at 1794427817), the pass rerun (4,664 priced, 0
  `no_usd_price`). The dry assembly on the new files exits 0; its market summary, the counts of record: uncapped 2,219
  entries, 1,796 scored on 232 launches, 1,733 wallets, **median past 20.0**; capped 6,997, 6,932 scored on 561
  launches, median past 43.0; `labelled_address` 290 (J-164).
- [x] 8. The scoped mutation sweep (`neonrain.actors.*`, `scripts.checks.t08*`, `neonrain.chain.labels`) on that commit.
  The ruling of 2026-11-18 (J-164), condition 2: the diff argument alone does not meet it, since the tests that kill
  `scripts.checks.t08*`'s mutants changed after the sweep (ea5f2eb shared the run's unpatched rows among four tests of
  `test_t08_pins.py`; 129f356 split that file into `test/t08_small.py` and `test/test_t08_rows.py`), so the mutants of
  `scripts.checks.t08*` are re-run on the run's commit, passing as R-057 (5) defines it; `neonrain.actors.*` (code and
  tests unchanged) and `neonrain.chain.labels` (142 of 142, J-129) stand on the record. **Passed 2026-11-18 (J-164)** on 4b78ec4's code: 2,545 mutants, 2,500
  killed, 45 explained, 0 open, no timeout; two portability tests that fail on any mutated tree (`test_portable`'s and
  `test_pull`'s viewer-lock checks: mutmut's trampolines import `mutmut`) deselected for the run. `scripts/mutation_sweep.sh`
  deselects only J-125's case, so the nightly sweep stops at its stats run until they are added (the coordinator's call).
- [x] 9. `--run` once, with the five manifest keys. **Run 2026-12-22 (J-171, J-172): "weak"** (S 0.0686 ± 0.0759 over
  groups, `LSD_holder_own` 0.1253 ± 0.0570; RESULTS "T-08", "The run"). What follows here is how it got there.
  Condition 3 (J-164): the five keys carry the new `quote_usd` (`c8bd6934…`) and `launches_labelled` (`a8f76a59…`), on a
  commit that differs from the swept commit in documents only.
  **Stopped 2026-11-18** before writing anything: TKH-04 refused a launch whose transfers are incomplete (NR-F-22). The
  ruling tier's option A (R-057's amendment of 2026-11-18, J-165): `t08_real.market` leaves such a launch out whole
  (`scripts/checks/t08_incomplete.py`); the dry assembly gives 19 launches and 52 entries (20 uncapped, 32 capped, 4
  launches), uncapped scored launches 228, every kept ledger built with no refusal, the phantom bound 0.592 of rows and
  0.289 of launches (RESULTS "T-08", the note of 2026-11-18). Before `--run`: the amendment's tests (done), the dry
  counts (done), the scoped sweep of `scripts.checks.t08*` (**passed 2026-11-18** on 4d49e57's code, 9b79eb7's: 2,957 mutants, 2,908 killed, 49 explained, no timeout, J-165), then `--run` once on a commit that differs from it in documents only, its notes
  carrying `incomplete_transfers=19` and `incomplete_entries=52`. Open for the coordinator: the uncapped scored rows
  outside a launch's last window come from 45 launches, under R-051's 80 (RESULTS' note). Refetching by token-account
  histories waits for Ghost, recommended before phase 12.
  **Widened before the run, 2026-11-18 (J-166, J-167; R-045, R-051, R-052 (C) 9, R-057 as amended that date):** the 45
  launches of scored rows under Precision 11 (iv) are under R-051's 80, so the holder windows widen to all 183. Done:
  the amendments and RESULTS' note; `HOLDER_WINDOW_EVERY` 1 (`histories.py fetch --windows holder` takes every window,
  `t08_real.entries` accepts them); `LSS_holder_own_moved` (Precision 14, the ruling's "13") built, seeds 0 to 2
  unmoved. **Blocked:** the fetch of the other 137 windows stopped at once on Helius's "max usage reached" (429), 0
  windows added; it resumes by `index.tsv` when Helius answers (Ghost's credits). Then: the new `histories_index` and
  its MANIFEST row; the dry assembly on 183 windows (the (iv) count is `phantom.of_launches`; under 80, no run, back to
  the ruling tier; "exactly 19" incomplete launches must hold); the scoped sweep again if code changed; `--run` once.

### 10.6 What a top looked like

Plan: `docs/ROADMAP.md` §6, 10.6.
The tool is built (2026-12-22, J-176): `scripts/checks/tops.py`, its definitions fixed in its docstring, and
`scripts/probe/tops.py`, run on the real design slice 2026-12-22 (J-179): NR-F-25. What "overwhelming" is stays Ghost's.
Check: a measurement on the design slice only, written as a finding.

### 10.7 Tithe pass 10

Plan: `docs/rules/tithe.md`.
Check: as the rules say.

### 10.8 Avalanche's extractor and census (R-055, R-056)

Plan: `docs/ROADMAP.md` §6, "Avalanche's C-Chain"; R-056. Order: R-056 (1) runs it now, beside 10.1 to 10.7 (its own
chain, no trial, model or score on its frames before T-08's criterion line on Solana is written); its steps in order:
- [x] 1. The ruling recorded (R-056); (A)'s manifest design (bounds, holder rule, the % 4 column) and (B)'s design in
  ROADMAP §6, before any fetch.
- [x] 2. Offline decoders with unit tests on hand-built fixtures (`neonrain/chain/evm.py`, `neonrain/chain/arena.py`).
- [x] 3. The pilot, at most about 2,000 requests; its checks in ROADMAP §6; a failing check returns to the ruling tier.
  Run 2026-11-16 (1,913 requests): no check failed once the decoders' creation fee and the hook's cut were fixed
  (NR-F-19); the census restated at about 27,000 requests and every holder's history (about 23,000).
- [ ] 4. The AVAX/USD quote series, once its pilot check passes.
- [x] 5. The census: creates, transfers, curve receipts, pool logs. 617 launches, no id missing or repeated, 5 migrated,
  0 liquidity removals; 8 batches in R2 (NR-F-21).
- [x] 6. Holders' histories, by the holder rule fixed in the manifest: `all` (3,355 entries, 6,710 requests at most, under
  40,000); 5,998 Data API requests, 2,174 capped; in R2.
  Steps 4 to 6's commands built and tested offline, with a smoke run (J-121): `scripts/chain/avax_quote.py`,
  `avax_census.py` (`fetch`, then `frames`), `avax_histories.py` (`count`, then `fetch`), logic in `scripts/checks/avax*.py`,
  one limiter per host in `/home/user/nr-data/avax/`; the full runs are the coordinator's, in that order.
- [ ] 7. Labelling, R2 objects, `data/MANIFEST.md` rows; NR-F-18's cost replaced by the measured counts.
  Done 2026-11-16: the R2 objects (census index `16df54be…`, histories index `911bfe4b…`), both manifest rows, NR-F-18's
  cost measured, the descriptive counts and R-051's floors counted on launches (NR-F-21: no trial, undecided, not a
  null). The labelling (dead, alive, end kinds) waits on the AVAX/USD series; the ruling it waited on is R-058.
  R-058 (5)'s order, all of it filler: nothing outranks T-08's Solana line (R-057's steps 6 to 9 first), and no
  Avalanche work delays them or shares a session's gate with them:
  - [ ] (i) Finish the AVAX/USD series (step 4; running).
  - [x] (ii) R-058 (1)'s mint rule (`labels.unpaired_mints`, mutated and tested), the batch reader beside `read_windows`
    (`labelpass.read_batches`: each file against the census index's hash; any catch refused with its counts), the
    `--chain avalanche` argument of `scripts/chain/label.py` (exit 3, nothing written, on a catch or a launch with no
    USD price) and month counts by creation month; offline, on hand-built fixtures (J-129). The catch on the 8 stored
    batches: 0. Both questions it left were ruled (R-058's amendment of 2026-11-16): the migration's block second
    stands for the 8 stored batches (6,392 mints, 6,382 paired, 10 exempted = 5 migrations x 2); any new or rewritten
    batch repeats that count before its pass, and an exempted mint not one of a migration's two returns to the ruling
    tier.
  - [x] (ii b) Avalanche's create buyers (R-058's amendment, item 2): `labelpass.create_block_buyers`, the holders of
    the launch's curve buys at the create's height (a superset of the create transaction's buyers, exact when that
    block has no later-transaction buy), chosen by chain in `label` (`buyers_by_chain`); Solana's `create_buyers`,
    `rugs` and `ends` unchanged; tested on hand-built fixtures (`test/test_create_block.py`) and mutated (J-130).
    `month_counts.json` carries `create_block` (launches with any create-block buy, with more than one create-block
    buyer) and the Markdown says it. On the 8 stored batches: 90 of 617 launches with a create-block buy, 0 with more
    than one buyer. The exact reading waits for a batch rebuild carrying the create transaction's log range (not
    ordered).
  - [x] (iii) The labelling pass once, when the series covers every launch's created to observed_until (0
    `no_usd_price`, else it returns to the ruling tier); first the migration count of R-058's amendment item 1
    recorded with the pass; dead and alive counts, and `create_block`'s two counts, as a dated amendment to NR-F-21,
    rugs on Avalanche stated "insider set by create block"; the manifest rows.
    A stop in `rugs.in_place_order` (a raw time stepping back, J-132) goes to the ruling tier.
    Run 2026-12-07 (J-170), exit 0: the mint count 6,392 / 6,382 paired / 10 exempted (5 migrations x 2) / 0
    unpaired; 617 priced, 613 dead, 4 alive, 17 rugs (insider set by create block), create block 90 and 0; NR-F-21's
    amendment, the `avalanche-quote-usd` and `avalanche-labels` manifest rows.
  - [x] (iv) The decoder (R-058 (4)): history rows to the wallet's trades, pure, offline, in `neonrain/chain`, fixtures
    and mutation; no refetch; a stored row lacking what a trade needs returns to the ruling tier. Ghost may rule it out.
    The rows carry no logs (J-133); built as R-058's second amendment reads it: `arena_history.decode`, a trade the
    wallet's mint or burn in a successful transaction sent to the launchpad or with an internal call to it, quote
    null, unmarked legs counted (`test/test_chain_arena_history.py`, mutated; J-134). On the local histories: 62,092
    trades (39,529 buys, 22,563 sells); left out 7,491 unmarked mints, 6,881 unmarked burns (446 at a census swap's
    key), 12,056 PoolManager legs. (v) reads twice, the bracket of the amendment's item 5.
    The third amendment (J-135): a burn is marked also by the launchpad paying the wallet; restated, 62,930 trades
    (39,529 buys, 23,401 sells), 6,043 unmarked burns, the census match rerun 31,661 match, 0 differ. The readings
    lower, middle and upper (`decode`'s `reading`), and the reader: `scripts/checks/avaxt08.py` (`read_histories`
    to `t08_real.Histories`, each file against the index's hash; `entries` under the holder rule's choice).
  - [x] (v) The scored-row count by the committed command, no model, as a further amendment (R-058 (3): the floors
    read on scored rows). Under 80 launches, or a group with no cell at 10: "undecided" recorded and step 7 closes.
    On Avalanche (R-058's third amendment, item 2): the lower and upper readings are the bounds, the middle is
    reported and decides nothing; both under 80 "undecided", otherwise back to the ruling tier. The command, built
    (J-136), run once the labelling pass and the AVAX/USD series are whole, once per reading:
    `scripts/t08.py real --chain avalanche --census DIR --census-index FILE --histories DIR --quote FILE --labels
    FILE --reading lower|middle|upper` (`avaxt08.assemble`; `--run` refused on Avalanche).
    Run 2026-12-07 (J-170): uncapped launches lower 190, middle 213, upper 278; both bounds at or over 80, so
    returned to the ruling tier (R-058's third amendment, item 5); step 7 stays open on that ruling.
Check: the census's counts in `docs/FINDINGS.md` (launches, dead, alive, migrated, liquidity removals, missing ids),
the frames passing `check_token_market`, and the manifest rows with the holder rule written before the first history.

### 10.9 On a live token, do its holders tell a turn beyond how busy it is? (T-15, R-066)

Plan: `docs/RESULTS.md` "T-15", its rule written 2026-12-22 before any code; before 10.7.
1. Done 2026-12-22 (J-181): the code (`scripts/checks/t15*.py`, `scripts/t15.py`), its mutation sweep, the dry assembly, the
   power probe (top 8 of 10, bottom 0 of 10; it allows the run).
2. Done 2026-12-23 (J-182): the run, once. Turn top "adds something" (a candidate), turn bottom "adds nothing" with no power.
3. T-16, the confirmation (R-067; RESULTS "T-16", its rule and cost written 2026-12-23): (a) done 2026-12-23 (J-184): the code: the frozen fit, age in twenty bins, the new
   windows' command with its credit stop, the power emulation rebuilt as a tested probe; the sweep. (b) Done: Ghost's word for the fetch (228,350 credits, J-185).
   (c) Done 2026-12-23 (J-186): the fetch, the quote, the labels, the dry assembly (1,099 launches). (d) Done 2026-12-23 (J-187): the run, once: **confirmed** (S 0.048; NR-F-27). (e) **Ghost's: what is built on it** (the exit warning in the viewer; which feature carries it; whether it can be traded).
Check: the readings as "T-15" and "T-16" word them; the probe's power written beside it.

## Later: the front end (Ghost's order, 2026-11-16)

- [ ] 1. A UI front end. A dropdown selects the network and its RPC; then a token is entered by name or address,
  and the page builds the token's graph and its data output. Historical views as well: a past moment chosen, so a
  prediction made there can be checked against what came after, to see whether the prediction holds a meaningful
  signal. Not designed yet. To settle before building: what it shows before the network exists (phase 15, R-009);
  that a historical check is a measurement through the frozen harness, never a new trial by eye (HAR-09, R-051);
  which networks it offers (the routes R-050 and R-056 allow); its packages, each with a reason and Ghost's approval
  (`docs/rules/dependencies.md`); and that nothing it fetches or caches enters the repository. Settled by R-059.
  - [x] (i) The first slice (J-138): `scripts/frontend.py --data /home/user/nr-data` serves a page on 127.0.0.1: the
    network, a launch id, a moment; the price graph (log scale, quote per token) cut at the moment with what came after
    in grey, the counts, the newest 500 trades; no prediction. Logic in `scripts/checks/frontend.py`.
  - [x] (ii) Prices in USD (J-139): a units switch; a trade's USD price is the last series row at or before it (the
    harness's rule), from the whole series when written, else the fetch's checkpoint so far, continuity-checked; a
    row more than an hour old is no price, and the page counts the trades not covered yet.
  - [x] (iii) A token not on disk, Avalanche: done (J-141): counted, then fetched live on a press through R-056's limiter
    into `<data>/live` (`scripts/checks/frontlive.py`), marked live and truncated when so.
  - [ ] (iii) A token not on disk, Solana: built offline (J-145), switch off; to turn on: SOL/USD whole, then
    `.venv/bin/python scripts/frontend_check.py --solana MINT --data /home/user/nr-data --scratch DIR` identical
    (MINT a small launch of the universe older than seven days, DIR outside the repository and the data folder),
    then `scripts/frontend.py --live-solana`.
  - [x] (iv) A token by name, Avalanche: done (J-143): the launchpad's two create methods decoded
    (`scripts/checks/frontnames.py`), the census's names read once through R-056's limiter into
    `<data>/names/avalanche.jsonl` (`scripts/names.py`), a live count keeping its launch's name in its own live
    folder (J-144); the page's token
    field takes a name and offers every matching address (case ignored; text only, never the identity).
  - [ ] (iv) Names, Solana: the pump.fun create decoder and the table code built offline (J-143); no request until
    SOL/USD is whole, then counted first (R-059 as amended).
  - [x] (v) The harness's record at a moment (J-142): read, never computed (`scripts/checks/frontrecord.py`); the
    record names no token, so the page says "no measurement on record for this token at this moment" and shows
    apart the network's token trials lines a RESULTS section cites, whole by the moment's day (none yet).
  - [ ] (vi) The prediction, once phase 15 has a model.
  - [x] (vii) The holders' cost-basis heatmap (J-149; R-059's third amendment, (3)): `/api/heatmap`
    (`scripts/checks/frontheat.py`), a panel under the chart: per time column the share of the known-basis held
    supply by `avg_cost` on log price bins, the price line over it, the unknown-basis strip, the labelled addresses
    apart; cut at the moment; AVAX unless the USD series prices every buy; a picture of the data, no prediction.
  - [x] (viii) The live demo (J-155; R-059's fifth amendment): a "Newest launches" button (`/api/newest`,
    `scripts/checks/frontlive_list.py`: 5 requests a listing, one a minute, 200 a day, a ledger line); a pick runs the
    count (by its create transaction when the listing names no token); a young live launch marked "window not
    complete" and refreshed (`/api/refresh-count`, `/api/refresh`, `scripts/checks/frontlive_refresh.py`: only new
    receipts cost, one a minute, the old record whole until the new one is); Avalanche alone in AVAX unless
    `--solana`. To prove on Ghost's machine: a real count, fetch and refresh (docs/LOCAL.md's rehearsal).
  - [x] (ix) The profit column (J-157; R-059's third amendment, (3); Ghost, 2026-11-18, "a vertical heatmap mode"):
    `scripts/checks/frontcolumn.py`, in `/api/heatmap`'s `column`, drawn at the heatmap's right on its price axis:
    at the last trade by the moment, the known-basis supply by `avg_cost`, the price line, in profit and underwater
    (shares, holders), the unknown-basis share apart, the supply-weighted median cost over the price, the profit bands.
    Ghost's take-profit and stop-loss levels are R-061's forecast: (vi), after phase 15, not this slice.
  - [x] (x) The past exits of the holders (J-158; R-059's sixth amendment): `scripts/exits_index.py` builds
    `<data>/avax/exits/` from the Avalanche histories (`scripts/checks/exitsindex.py`; in R2 and `data/viewer.tsv`);
    `/api/heatmap`'s `exits` (`scripts/checks/frontexits.py`, the reader: each holder's own entry, the AVAX side of
    its curve trades, closed at 90% to 100% sold): the holders with a closed exit and their coverage, round trips apart,
    at 20 holders or more the quantiles of each holder's median multiple and of its exits; text only, history, not a
    forecast; nothing on the price axis.
