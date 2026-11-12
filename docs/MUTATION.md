# Mutation: the surviving mutants, and why each is harmless

`scripts/mutation_sweep.sh`, the nightly sweep (R-048; no longer the gate), runs `mutmut` over `neonrain/` and `scripts/checks/` (`pyproject.toml`, R-015a). A mutant that survives — the code
was changed and every test still passed — means the tests do not hold that line. Each survivor gets
either a test that kills it, or one line here saying why it is harmless, and the sweep is refused
until it has one. Suite Builder does the same with Stryker.

mutmut runs only the tests that reached the mutated function (its stats run), cheapest first
(`test/conftest.py`, R-024); the gate clears `mutants/` first because mutmut keeps a cached verdict
when only the tests change. A slow check is a dear test reached by many mutants, not selection.

What the full check costs, and the knobs (R-024 c): a mutant is one `pytest.main` in a fork of a warmed process,
so a per-run cost is paid 11,591 times. `test/conftest.py` freezes the warmed heap (`gc.freeze()`) at the start of a
run under mutmut, because pytest's unraisable-exception plugin calls `gc.collect()` twice per run and each call walked
that heap for about 85 ms. `mutmut run "<module>.*"` runs one module's mutants in seconds, and
`mutmut results | grep <module>` lists its survivors. Two more costs taken out of the run (J-053): `test/conftest.py` asks
`importlib.metadata` for the installed packages once, at import, so the warm-up pays the 0.2 s walk and no forked mutant does
(it was the cost of every `supply_chain` mutant); and `pytest_add_cli_args = ["-p", "no:cacheprovider"]` leaves the cache
plugin off, since it wrote `.pytest_cache` in every failing run.

Plugins tried and left on (TODO 9): one `pytest.main` of a one-test file, 100 rounds interleaved in a warmed, frozen
process, median 37.7 ms with only the cache plugin off; each of doctest, pastebin, junitxml, stepwise, setuponly and
setupplan, logging, faulthandler, legacypath, warnings, threadexception took off it 0.1 to 1.5 ms (unraisableexception
2.2 ms, but it is the plugin that catches a mutant's leaked exception), all the safe ones together 1.5 ms: 17 s over 11,591
mutants and four workers, about 4 s of wall clock, inside the run-to-run noise. No `-p no:` beyond the cache plugin is in
`pytest_add_cli_args`; `-p no:terminal` breaks the stats run. The tokenharness mutants, profiled once with the hook above
on `neonrain.tokenharness.synthetic.*` (968 mutants, 225 s of tests, 97 % of it in eight tests that each build or label a
market the mutant changed: the biased-universe test 3.3 s a run, two mirror price paths 4 s, the layout checks of three
seeds 0.4 to 0.9 s, one seed's byte-identity 0.9 s), paid no fixture needlessly: each of those builds is the object the
assertion reads, and a cache shared across test files would credit `build` to one test only (4039c4a).

Three more costs taken out (R-024 c): (1) mutmut times a test's call only, so a test whose cost was a module fixture
(a market, three whole evaluations) looked free, ran first and paid that fixture in every mutant that reached it, about half of
all the test seconds of a run (the progress test of `test_baseline_run`: 1,973 runs of 0.3 s). The stats run now also times each
fixture's setup (`mutants/fixture-seconds.json`, written by `test/conftest.py`), and a mutant's tests are ordered by their call
plus the setup of the fixtures they ask for; the full mutation run went from 600 s to 374 s. (2) The fast loop and so the
mutants take one polars thread (`POLARS_MAX_THREADS=1`, only under `-m "not slow"`): the frames are small and the thread pool's
wake-ups were a third of the loop's wall clock; the slow set keeps polars' own threading, so it still shows the numbers do not
depend on it. (3) `supply_chain.ours` prunes the venv as it walks instead of listing it and throwing it away (2.3 s a call).
To see where a run's minutes go, add to `test/conftest.py` for one run a `pytest_runtest_logreport` hook that appends
`MUTANT_UNDER_TEST`, the test's id, the phase (setup or call), its seconds and its outcome to a file outside the repository, and sum by test.

A mutant reported in a file nobody touched, which the next run kills with nothing changed, was a race, not a survivor
(J-055). The four workers kept their `tmp_path` folders under one `/tmp/pytest-of-<user>`; pytest's end-of-session cleanup
of it raised `FileNotFoundError` out of `pytest.main` when another worker, starting, had just replaced its `pytest-current`
link. mutmut records an exception out of a mutant's run as exit 255, which it calls a timeout whatever the tests said, and
the sweep refuses a timeout like a survivor, and prints it as "unexplained timeout" (each mutant with its own status). `test/conftest.py` now gives each mutant's run a temporary root of its own
(`PYTEST_DEBUG_TEMPROOT`, removed when the run ends). A "timeout" on a mutant whose tests take milliseconds is not a hang:
rerun it by name (`mutmut run "<name>"`); a hang stays a timeout.

A function a test file wraps in a cache must not be one
under `source_paths`, or a mutant of it would be answered from the cache. To show a survivor equivalent, brute-force the mutated line over
the function's stated domain and quote the range checked in its row. A new top-level folder the tests import (as
`scripts/probe/` and `scripts/fetch/`) must be added to `also_copy` in `pyproject.toml`.

A survivor in a file you did not touch is still yours: `scripts/mutation_sweep.sh` refuses it all
the same, so kill it with a test or explain it here.

This file is the audit trail for a maintainer who does not read Python by eye: a short file means
the tests hold the code, and a long one means they do not.

| Id | File : line | The mutation | Why it is harmless | Date |
| --- | --- | --- | --- | --- |
| `scripts.checks.results.x_cell__mutmut_2` | scripts/checks/results.py : `cell` | joins matching cells with "XX XX" instead of " " | Equivalent under every reachable input: the patterns read from the joined text (a ± with [min, max], an NR-F-nn, a config hash) never span two cells, and no separator text can form one. | 2026-10-22 |
| `scripts.checks.glossary.x_uses__mutmut_6` | scripts/checks/glossary.py : `uses` | blanks a code span with "XX XX" instead of " " | Equivalent under every reachable input: the filler only has to keep the words on either side of a span apart, and "XX" is no enforced alias, so no filler text can form one. Revisit if an alias containing XX is ever enforced. | 2026-10-22 |
| `neonrain.harness.trials.x_config_hash__mutmut_30` | neonrain/harness/trials.py : `config_hash` | passes allow_nan=None instead of False to json.dumps | Equivalent under every reachable input: json.dumps reads the flag only as `not allow_nan`, and `not None` is `not False`, so NaN and infinity are still refused (tested). | 2026-10-23 |
| `neonrain.harness.goldens.x_dumped__mutmut_5` | neonrain/harness/goldens.py : `dumped` | passes allow_nan=None instead of False to json.dumps | Equivalent under every reachable input: json.dumps reads the flag only as `not allow_nan`, and `not None` is `not False`; the same mutant of `trials.config_hash` is explained above. | 2026-10-23 |
| `neonrain.harness.goldens.x_metric_values__mutmut_12` | neonrain/harness/goldens.py : `metric_values` | spells the excluded column "ic" as "XXicXX" in the name filter | Equivalent under every reachable input: a cell's `ic` is then listed among the scalar names, but the next line assigns `found["ic"]` again from the IC's mean, so the entry that stood there is replaced before anyone reads it. | 2026-10-23 |
| `neonrain.harness.goldens.x_metric_values__mutmut_13` | neonrain/harness/goldens.py : `metric_values` | spells the excluded column "ic" as "IC" in the name filter | Equivalent under every reachable input, for the reason of the mutant above: `found["ic"]` is assigned afterwards from the IC's mean. | 2026-10-23 |

| `neonrain.universe.calendar.x_easter__mutmut_16` | neonrain/universe/calendar.py : `easter` | adds 9 instead of 8 to the century in the Gregorian correction `g` | Equivalent under every reachable input: `g` differs only when the century is 16 (or 41), where `h = (b - g + 1) // 3` is 5 either way; checked for every year from 1583 to 9999, and the sessions only ask for years from 1998. | 2026-10-24 |
| `neonrain.universe.calendar.x_easter__mutmut_26` | neonrain/universe/calendar.py : `easter` | subtracts 15 instead of adding it before `% 30` | Equivalent under every reachable input: -15 and +15 are the same residue mod 30. | 2026-10-24 |
| `neonrain.universe.calendar.x_easter__mutmut_59` | neonrain/universe/calendar.py : `easter` | divides by 452 instead of 451 in the correction `n` | Equivalent for every year below 3165 (checked from 1583 by brute force, and the first year it differs is 3165); the module claims years from 1998 and the tests cross-check 1583 to 2600 against Oudin's algorithm. | 2026-10-24 |
| `neonrain.universe.calendar.x_easter__mutmut_66` | neonrain/universe/calendar.py : `easter` | subtracts 8 * n instead of 7 * n in the month only | Equivalent under every reachable input: when `n` is 1 the sum is far enough from a multiple of 31 that the month is the same; checked for every year from 1583 to 9999 (the day keeps 7 * n and is tested). | 2026-10-24 |
| `neonrain.universe.calendar.x_sessions__mutmut_11` | neonrain/universe/calendar.py : `sessions` | collects the closures of one year past `last_year` | Equivalent under every reachable input: those dates are after the last day of the span, which is never listed, so a closure there removes nothing. | 2026-10-24 |
| `neonrain.universe.membership.x_universe__mutmut_16` | neonrain/universe/membership.py : `universe` | sorts the dates descending instead of ascending before the per-date cut | Equivalent under every reachable input: the cut takes the first rows of each date's own group, whose order is by median and ticker alone, and the result is sorted by date and ticker at the end. | 2026-10-24 |
| `neonrain.universe.membership.x_universe__mutmut_31` | neonrain/universe/membership.py : `universe` | leaves `maintain_order` at its default in the grouping | Equivalent under every reachable input: the groups may come in any order, rows keep their order inside a group, and the result is sorted by date and ticker at the end. | 2026-10-24 |
| `neonrain.universe.membership.x_universe__mutmut_34` | neonrain/universe/membership.py : `universe` | passes `maintain_order=False` to the grouping | Equivalent under every reachable input: the same as the mutant above (groups in any order, the final sort restores the order). | 2026-10-24 |
| `neonrain.features.volatility.x_of_lookback__mutmut_4` | neonrain/features/volatility.py : `of_lookback` | passes `min_samples=None` to `rolling_std` | Equivalent under every reachable input: polars reads None as the window size, which is what `lookback` is. | 2026-10-26 |
| `neonrain.features.volatility.x_of_lookback__mutmut_7` | neonrain/features/volatility.py : `of_lookback` | leaves out `min_samples` | Equivalent under every reachable input: polars' default is the window size, which is what `lookback` is. | 2026-10-26 |
| `neonrain.features.volatility.x_of_lookback__mutmut_8` | neonrain/features/volatility.py : `of_lookback` | leaves out `ddof` | Equivalent under every reachable input: polars' default `ddof` is 1, which is what `DDOF` is; `DDOF` is a module constant, which mutmut does not mutate; its value is held by the test of the divisor (the 0, 1, 3, 3, 6, 10 series). | 2026-10-26 |
| `neonrain.features.volume.x_of_lookback__mutmut_4` | neonrain/features/volume.py : `of_lookback` | passes `min_samples=None` to `rolling_mean` | Equivalent under every reachable input: polars reads None as the window size, which is what `lookback` is. | 2026-10-26 |
| `neonrain.features.volume.x_of_lookback__mutmut_6` | neonrain/features/volume.py : `of_lookback` | leaves out `min_samples` | Equivalent under every reachable input: polars' default is the window size, which is what `lookback` is. | 2026-10-26 |
| `neonrain.features.indicators.x_of_ratio__mutmut_4` | neonrain/features/indicators.py : `of_ratio` | passes `min_samples=None` to `rolling_mean` | Equivalent under every reachable input: polars reads None as the window size, which is what `window` is. Checked for window 1 to 69 on a 100-value series: the three forms (`min_samples=window`, `None`, left out) give equal series. | 2026-10-26 |
| `neonrain.features.indicators.x_of_ratio__mutmut_6` | neonrain/features/indicators.py : `of_ratio` | leaves out `min_samples` | Equivalent under every reachable input: polars' default is the window size, which is what `window` is (the same check, windows 1 to 69). | 2026-10-26 |
| `neonrain.features.indicators.x_indicators__mutmut_11` | neonrain/features/indicators.py : `indicators` | leaves out the `CLOSE` argument of `positioned` | Equivalent: `positioned`'s `column` defaults to "close", which is what `CLOSE` is; `CLOSE` is a module constant, which mutmut does not mutate, and the family reads only that column, so a test cannot tell the two calls apart. | 2026-10-26 |

## Exempt from mutation

Code marked `# pragma: no mutate start` … `end`, each region listed here with what holds it instead
(`test/test_mutation.py` refuses a pragma in a file not listed). Ghost's alone to grant.

| File | Region | What holds it instead | Granted |
| --- | --- | --- | --- |
| `neonrain/harness/goldens.py` | `compute` | It runs every harness module, so any test of it reruns for every mutant of every module (a 20-minute full check). Its output is the goldens, compared byte for byte by `test/test_the_freeze.py` (slow, before every push): a mutant that changes it fails there. | Ghost, 2026-10-23 (J-032) |

## What counts as harmless

Only these. Anything else gets a test.

- **Equivalent under every reachable input**: the mutated line computes the same thing for every
  value the function can be called with, and a type hint or a validated precondition proves it.
- **Unreachable defensive code**: a branch kept for a failure the system is built to prevent, with
  the invariant that prevents it named. (These are suspicious: if it cannot happen, consider
  deleting it; if it can, write the test.)
- **Logging, formatting or a message string** with no effect on a number or a control decision.
  A mutation to a *reported* number is never harmless — those are the project's output.

A performance-only difference is not harmless; it is untested behaviour with a plausible excuse.

An argument whose mutant survives because it cannot matter (a `maintain_order` on a dict read by key, J-080) is
dropped from the code, not explained here. `scripts/fetch/` and `scripts/baseline_run.py` are tested but not
mutated: `pyproject.toml` copies them for the tests only.
| `neonrain.universe.prices.x_load__mutmut_45` | neonrain/universe/prices.py : `load` | `first < day` instead of `first <= day` in the empty-session test | Equivalent under every reachable input: `first` is the smallest date with a row, so it is in `seen` and `day not in seen` is already false for it. | 2026-10-25 |
| `neonrain.universe.prices.x_load__mutmut_46` | neonrain/universe/prices.py : `load` | `day < last` instead of `day <= last` in the empty-session test | Equivalent under every reachable input: `last` is the largest date with a row, so it is in `seen` and `day not in seen` is already false for it. | 2026-10-25 |
| `neonrain.baselines.momentum.x_window_returns__mutmut_3` | neonrain/baselines/momentum.py : `window_returns` | `schema=None` for the calendar's places frame | Equivalent under every reachable input: polars infers Date and Int64 from a calendar of dates and a range, which is never empty here (a market has sessions, `check_market`). | 2026-10-29 |
| `neonrain.baselines.momentum.x_window_returns__mutmut_5` | neonrain/baselines/momentum.py : `window_returns` | the places frame's `schema` left out | Equivalent under every reachable input: polars infers Date and Int64 from a calendar of dates and a range, which is never empty here (a market has sessions, `check_market`). | 2026-10-29 |
| `neonrain.baselines.momentum.x_rank_scores__mutmut_4` | neonrain/baselines/momentum.py : `rank_scores` | `schema=None` for the calendar's places frame | Equivalent under every reachable input: polars infers Date and Int64 from a calendar of dates and a range, which is never empty here (a market has sessions, `check_market`). | 2026-10-29 |
| `neonrain.baselines.momentum.x_rank_scores__mutmut_6` | neonrain/baselines/momentum.py : `rank_scores` | the places frame's `schema` left out | Equivalent under every reachable input: polars infers Date and Int64 from a calendar of dates and a range, which is never empty here (a market has sessions, `check_market`). | 2026-10-29 |
| `neonrain.baselines.momentum.x_rank_scores__mutmut_66` | neonrain/baselines/momentum.py : `rank_scores` | `rank(descending=descending)` with the method `"average"` left out | Equivalent: polars' default method for `rank` is `"average"`, the one the call names. | 2026-10-29 |
| `neonrain.baselines.momentum.x_window_returns__mutmut_66` | neonrain/baselines/momentum.py : `window_returns` | `sort(None, "pos")` instead of `sort("ticker", "pos")` | Equivalent: the next step shifts within `over("ticker")`, which reads each ticker's rows in frame order, so only `pos`'s order within a ticker matters and sorting by `pos` alone gives it. | 2026-10-29 |
| `neonrain.baselines.momentum.x_window_returns__mutmut_68` | neonrain/baselines/momentum.py : `window_returns` | `sort("pos")` instead of `sort("ticker", "pos")` | Equivalent: the next step shifts within `over("ticker")`, which reads each ticker's rows in frame order, so only `pos`'s order within a ticker matters and sorting by `pos` alone gives it. | 2026-10-29 |
| `neonrain.baselines.tree.x_fit__mutmut_3` | neonrain/baselines/tree.py : `fit` | `rounds = None` in place of popping `num_boost_round` from the params | Equivalent: the pop is not taken, so `num_boost_round` stays in the params, where LightGBM reads it as an alias of `num_iterations` and uses it in place of the `num_boost_round=` argument (it logs a warning saying so); the same number of rounds is fitted. | 2026-10-29 |
| `neonrain.baselines.checkpoint.x_npy__mutmut_4` | neonrain/baselines/checkpoint.py : `npy` | passes allow_pickle=None instead of False to np.save | Equivalent under every reachable input: np.save reads the flag only as a truth value, and `not None` is `not False`. | 2026-10-29 |
| `neonrain.baselines.checkpoint.x_npy__mutmut_7` | neonrain/baselines/checkpoint.py : `npy` | leaves allow_pickle out of np.save | Equivalent under every reachable input: the default is False. | 2026-10-29 |
| `neonrain.baselines.checkpoint.x_npy__mutmut_12` | neonrain/baselines/checkpoint.py : `npy` | passes allow_pickle=True to np.save | Equivalent under every reachable input: the array is float64, which np.save writes as the same bytes with or without pickling allowed (an object array, the only one the flag changes, is never given); the reading side's flag is held by a test. | 2026-10-29 |
| `neonrain.baselines.checkpoint.x_decode_cell__mutmut_3` | neonrain/baselines/checkpoint.py : `decode_cell` | passes allow_pickle=None instead of False to np.load | Equivalent under every reachable input: np.load reads the flag only as a truth value, and `not None` is `not False` (a pickled member is refused, tested). | 2026-10-29 |
| `neonrain.baselines.checkpoint.x_decode_cell__mutmut_5` | neonrain/baselines/checkpoint.py : `decode_cell` | leaves allow_pickle out of np.load | Equivalent under every reachable input: the default is False (a pickled member is refused, tested). | 2026-10-29 |
| `neonrain.baselines.checkpoint.x_encode__mutmut_30` | neonrain/baselines/checkpoint.py : `encode` | leaves the compression out of zipfile.ZipFile | Equivalent under every reachable input: the default, ZIP_STORED, is the value given. | 2026-10-29 |
| `scripts.checks.baseline_results.x_dumped__mutmut_5` | scripts/checks/baseline_results.py : `dumped` | passes allow_nan=None instead of False to json.dumps | Equivalent under every reachable input: json.dumps reads the flag only as a truth value, and `not None` is `not False` (a NaN is refused either way, tested). | 2026-10-30 |
| `neonrain.tokenharness.market.x_check_swaps__mutmut_31` | neonrain/tokenharness/market.py : `check_swaps` | marks a swap's known venue with `pl.lit(False)` instead of `pl.lit(True)` in the `venue_known` column | Equivalent under every reachable input: the column is read only as `pl.col("venue_known").is_null()`, true exactly for a swap the left join found no venue for; a literal is never null, whether True or False, so the rule fires on the same rows. | 2026-11-12 |
| `neonrain.tokenharness.market.xǁLedgerǁ__init____mutmut_2` | neonrain/tokenharness/market.py : `Ledger.__init__` | starts `self.next` at None instead of 0 | Equivalent under every reachable input: `next` is read only as the slice start in `self.rows[self.next:end]` (and assigned `end` right after), and `rows[None:end]` is `rows[0:end]`; no other line reads it. | 2026-11-12 |
| `neonrain.tokenharness.scoring.x_cell_rules__mutmut_15` | neonrain/tokenharness/scoring.py : `cell_rules` | passes `None` instead of `False` as `strict` of `good_scalar("p_bot_now", ...)` | Equivalent under every reachable input: `strict` is read only as the condition of `if strict else`, and `None` and `False` are both falsy, so the closed interval [0, 1] is chosen either way. | 2026-11-12 |
| `neonrain.tokenharness.scoring.x_cell_rules__mutmut_51` | neonrain/tokenharness/scoring.py : `cell_rules` | passes `None` instead of `False` as `distribution` of `good_vector("sell_top", ...)` | Equivalent under every reachable input: `distribution` is read only in two conditions (`if distribution else` and `if distribution:`), and `None` and `False` are both falsy, so the selling-vector range [0, 1] is chosen and the sum test skipped either way. | 2026-11-12 |
| `neonrain.tokenharness.scoring.x_cell_rules__mutmut_64` | neonrain/tokenharness/scoring.py : `cell_rules` | passes `None` instead of `False` as `distribution` of `good_vector("sell_bot", ...)` | Equivalent under every reachable input: `distribution` is read only in two conditions (`if distribution else` and `if distribution:`), and `None` and `False` are both falsy, so the selling-vector range [0, 1] is chosen and the sum test skipped either way. | 2026-11-12 |
| `neonrain.tokenharness.scoring.x_cell_rules__mutmut_6` | neonrain/tokenharness/scoring.py : `cell_rules` | passes `None` instead of `False` as `strict` of `good_scalar("p_top_now", ...)` | Equivalent under every reachable input: `strict` is read only as the condition of `if strict else`, and `None` and `False` are both falsy, so the closed interval [0, 1] is chosen either way. | 2026-11-12 |
| `neonrain.tokenharness.scoring.x_good_vector__mutmut_26` | neonrain/tokenharness/scoring.py : `good_vector` | tests the distribution's sum with `< SUM_TOLERANCE` instead of `<= SUM_TOLERANCE` | Equivalent under every reachable input: the test is on `abs(sum - 1)`, a difference of two doubles with the sum near 1, so a multiple of 2^-53 (the sum's own spacing is at most 2^-52); the double nearest 1e-9 is not a multiple of 2^-53 (1e-9 × 2^53 = 9007199.254740993, not an integer), so the difference never equals `SUM_TOLERANCE` and `<` and `<=` agree on every value. | 2026-11-12 |
| `neonrain.tokenharness.synthetic.x_build__mutmut_102` | neonrain/tokenharness/synthetic.py : `build` | builds the quote frame with `orient=None` instead of `orient="row"` | Equivalent under every reachable input: polars 2.0.0 infers a list of tuples as row-oriented when the schema has as many columns as a tuple has elements and the schema's length differs from the number of rows (`_sequence_of_tuple_to_pydf`); the quote schema has 3 columns and `quote_rows` gives at least 61 rows a chain (from `start - 3600` to the latest observation end, every 60 s, and every launch is observed for at least `age` after `start`), so the rows never number 3 and the inference is always "row". | 2026-11-12 |
| `neonrain.tokenharness.synthetic.x_build__mutmut_105` | neonrain/tokenharness/synthetic.py : `build` | builds the quote frame without the `orient` argument | Equivalent under every reachable input: the argument's default is `None`, the same as `x_build__mutmut_102`, whose argument holds for the same reason (the row count is never the schema's 3, so polars infers "row"). | 2026-11-12 |
| `neonrain.tokenharness.synthetic.x_participants__mutmut_4` | neonrain/tokenharness/synthetic.py : `participants` | passes `replace=None` to `rng.choice` instead of `replace=False` | Equivalent under every reachable input: numpy's `Generator.choice` takes `replace` as a C `bint`, so `None` is `False`; it draws the same indices, leaves the generator in the same state, and raises the same ValueError when `size` exceeds the population (checked for sizes 0 to 29 on one seed, and for size 9 of 5). | 2026-11-12 |
| `neonrain.tokenharness.synthetic.x_simulate__mutmut_108` | neonrain/tokenharness/synthetic.py : `simulate` | `if kind == "timeout"` instead of `!= "timeout"`, so a non-timeout clock never advances | Not a survivor but a real hang: `simulate` loops forever. `test/test_tkh_synthetic_sim.py`'s bounded run (a Run that raises past 100 events) kills it in milliseconds when mutmut reaches it first; when a dearer test that builds a whole market runs first, that test hangs and mutmut records a timeout (seen in one sweep of two, under load). Killed either way. | 2026-11-12 |
| `neonrain.tokenharness.synthetic.x_simulate__mutmut_38` | neonrain/tokenharness/synthetic.py : `simulate` | gives the snipe `step` call `None` for its `chunk` argument instead of 0.0 | Equivalent under every reachable input: the call's kind is "buy", and `step`'s buy branch never reads `chunk` (only the deployer branch, kind "dev", does), so any value of it gives the same events and draws. | 2026-11-12 |
| `neonrain.tokenharness.synthetic.x_simulate__mutmut_52` | neonrain/tokenharness/synthetic.py : `simulate` | gives the snipe `step` call 1.0 for its `chunk` argument instead of 0.0 | Equivalent under every reachable input: the call's kind is "buy", and `step`'s buy branch never reads `chunk` (only the deployer branch, kind "dev", does), so any value of it gives the same events and draws. | 2026-11-12 |
| `neonrain.tokenharness.synthetic.x_stamped__mutmut_67` | neonrain/tokenharness/synthetic.py : `stamped` | starts `index` at 1 instead of 0 in `places, index = [], 0` | Equivalent under every reachable input: `index` is read only in `index = index + 1 if n and heights[n - 1] == height else 0`, and on the loop's first pass n is 0, so the condition is false and the else branch gives 0 without reading the initial value; every later pass reads a value that loop wrote. | 2026-11-12 |
| `neonrain.tokenharness.trials.x_config_hash__mutmut_30` | neonrain/tokenharness/trials.py : `config_hash` | passes allow_nan=None instead of False to json.dumps | Equivalent under every reachable input: json.dumps reads the flag only as a truth value, and `not None` is `not False`, so NaN and infinity are still refused (tested; checked with a NaN under allow_nan=None: ValueError); the same mutant of `neonrain.harness.trials.config_hash` is explained above. | 2026-11-12 |
| `neonrain.tokenharness.trials.x_write_run__mutmut_12` | neonrain/tokenharness/trials.py : `write_run` | names the scratch copy "XXtrials.tsvXX" instead of "trials.tsv" | Equivalent under every reachable input: the copy lives in a temporary folder of its own, and `append_trial` only reads and appends to the path it is given (no suffix or name is read, no message names it), so any file name behaves the same; the copy is deleted with the folder. | 2026-11-12 |
| `neonrain.tokenharness.trials.x_write_run__mutmut_13` | neonrain/tokenharness/trials.py : `write_run` | names the scratch copy "TRIALS.TSV" instead of "trials.tsv" | Equivalent under every reachable input, for the reason of the mutant above: the scratch file's name is never read. | 2026-11-12 |
