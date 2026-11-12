# Handoff: what to work on next, and what is waiting on whom

Read `CLAUDE.md` first, then this. `TODO.md` is the chain in order; `docs/DONE.md` is what is
finished. This file says what the next session should actually do, and what it must not assume.

## Where the project stands (2026-11-01)

Phases 0 to 3 are done (`docs/DONE.md`). Phase 3 ran the four baselines on WIKI, both periods apart (R-026):
zero, momentum, reversal and the LightGBM tree (J-071 to J-083). Their goldens are held by hash (R-036), and
`docs/RESULTS.md` has the first table. **The tree is the bar:** IC +0.014 to +0.032, positive at every horizon in both
periods. No baseline has a DSR above 0.12 (NR-F-11). Tithe pass 3 closed the phase (J-084, J-085).

Phase 4 is open: the network is the multilayer perceptron (R-037), and Ghost approved the CPU-only PyTorch wheel.
Two postures from Suite Builder are in force: dependencies are read before they come in (R-038, adopted, J-087), and
tokens are spent at the cheapest tier the gate can check (R-039, built 2026-11-05, J-091: `scripts/token_score.py`,
`docs/rules/tiers.md`, `docs/rules/brief.md`, `docs/rules/coordinator.md`).

## The next session, in order (R-039: a fresh coordinator starts here, not from the last conversation)

0. **PRIORITY 0 — evaluate and build `vision.md` into the project plan, before the existing TODO chain.**
   **Where it stands (2026-11-12):** step 1, the evaluation, is `docs/VISION-EVALUATION.md`; Ghost's answers
   are its §10. Step 3 in part: R-041 is in force and `docs/ROADMAP.md` is rewritten (the equity direction
   ends; phases 8 to 17). Next is roadmap phase 8, its 8.5 (glossary) and 8.6 (TODO, CLAUDE.md's rows and this
   file rewritten to the roadmap); until 8.6, the items below that name phase 4 or phases 5 to 7 are closed.
   Read the root `vision.md` alongside R-040 and ROADMAP §6's on-chain O1–O4 plan. Treat the vision as the
   detailed intended meaning of O3b: wallet-specific sell points and loss breakpoints inferred from
   comparable-token histories, projected from each holder's target-token cost basis, and aggregated by
   the holder's share of supply into upside/downside price-pressure bars.
   
   Critically evaluate the definitions and unresolved questions in `vision.md`; do not silently invent
   answers for similarity, cost basis, breakpoint aggregation, supply denominator, cumulative bar
   semantics, or probability calibration. Bring decisions that belong to Ghost to Ghost. Then reconcile
   the vision with R-040 and ROADMAP §6, update the roadmap/glossary/decision record as warranted, and
   create the concrete, checked TODO item(s) needed to design and build the approved O3b work. This is
   the next planning/build task and takes priority over resuming the existing numbered TODO items below.
   Explicitly record whether the existing phase-4 and O1/O2 dependencies remain in force; do not assume
   this document alone authorizes skipping them.


1. **Done (2026-11-05, J-091):** both `download.pytorch.org` and `api.osv.dev` answer (200).
2. **Done (2026-11-05, J-091):** R-039 built, and amended by Ghost (the coordinator is the strong tier; the gate runs
   before a commit; parallel workers are gated together). Score an item with `.venv/bin/python scripts/token_score.py`
   before starting its worker (`docs/rules/coordinator.md`).
3. **TODO 4.0** (no new dependency): `model=` first in each trials note, and the feature table fetched in one command.
4. **PyTorch through R-038** (both hosts answer, step 1): the CPU wheel from `download.pytorch.org` (scoped to torch alone),
   reviewed the large-bundle way. That index has no PEP 740 attestations, so say so in the record. The reputation
   searcher's agent file (web search only, pinned) is written then. Ghost has approved the new dependency; the review's
   findings go to Ghost before the lock changes.
5. **Phase 4's TODO items** 4.1 to 4.5 from ROADMAP §6 (4.1 is R-037, done), then the network.
6. **Then the on-chain direction** (R-040, ROADMAP §6 "After phase 4"): phase O1, the probe, comes after phase 4's
   result. Phases 5 to 7 wait behind it, their order Ghost's call then. Its first acts are a licence check of the chain
   data for commercial use (`neon-rain-data`, D-001), and the decision of this repository or a sibling.

## Starting a session cold

**Who does a task (J-027, R-039):** each new task is scored (`scripts/token_score.py`) and goes to a fresh
worker at the cheapest tier its score allows, briefed from `docs/rules/brief.md`; the coordinator (the strong tier,
`docs/rules/coordinator.md`) reviews the diff, runs the gate before the commit, writes the journal entry and pushes. The agent debriefs in `docs/NAVIGATION-LOG.md`; about every ten commits
its entries are reviewed, as its header says.

Clone, then `CLAUDE.md`'s commands (the venv) and its two rules (commits authored as Ghost). Ghost
reads the commit count as velocity, so a session's work lands as several commits, each a deliverable
that stands alone.

Four things about this environment, each measured, not assumed (NR-F-01):

1. **There is no CI and no local machine** (R-003). `scripts/precommit.sh` run in the session is the
   only gate. If a `.github/workflows/` file ever appears, that is an intrusion: change nothing and
   report it.
2. **Only PyPI, GitHub and the hosts Ghost allows are reachable.** He allowed `data.nasdaq.com` and
   its S3 download host for WIKI (J-042); every other price and news host is refused by the proxy,
   as are GitHub Releases, Git LFS uploads and REST writes; the Hugging Face Hub was open from one
   session and not another (J-008). A dataset is fetched once, staged in `neon-rain-data` with its
   hash on the manifest, and read from there (R-006).
3. **`pip install` may be refused by the session's own policy classifier** even for PyPI, which is
   open (J-004). If it is, say so and ask Ghost to approve it rather than working around it.
4. **A scratch branch `probe-plain`** is Ghost's to delete; the proxy refuses branch deletion.

---

## For the coordinator: phase 1, the harness — what holds now that it is built

`docs/HARNESS.md` is the specification; build to it, and when it is not precise enough to implement,
**make the document precise rather than deciding in code** (every step so far found gaps: J-013 to
J-018). Nothing under `neonrain/models/` or `neonrain/baselines/` exists yet; 1.6 has passed, so phases 3 and 4 may begin it (R-002).

- **HAR-12's stamp check exists** (`market.check_stamps`, J-029): 1.6's planted-leak test calls it.
  The news cutoff's time of day is undecided (phase 5, NL-04); until a run gives one, a news stamp
  is refused, not guessed at.
- **A DSR's `N` is `trials_so_far + 1`** from the trials file (HAR-09), counting every earlier line
  of the same metric at any horizon (J-026).
- **1.7 has written the goldens** (J-032). A golden recorded while the harness changes records a bug
  as the expected answer, so a harness change now needs every golden identical or a decision (HAR-14).
- **The portfolio is scored on every universe row, never only labelled rows** (HAR-07, J-018).
- **A run of mutmut timeouts** means a fork problem first (J-013; `pyproject.toml`).

## For Ghost: waiting on you

0. **The stop hook** (the network is done: both hosts answer, 2026-11-05, J-091). The stop hook
   `~/.claude/stop-hook-git-check.sh` fires at every turn's end while reviewed work is still uncommitted on purpose;
   each firing costs a full turn (R-039 §5). It is yours to teach, since agents never edit a hook.
1. **Delete the `probe-plain` branch** on GitHub.
2. **Approve `pip install` if the classifier blocks it**, or say how you would rather it be done.
3. **Phase 5's news feed is blocked on you** (NR-F-01): a dataset with publish timestamps, obtained
   where there is network access and pushed to `neon-rain-data`. FNSPID on Hugging Face is the
   leading candidate — 15M+ timestamped items with tickers — and its license is yours to check
   before it enters: CC BY-NC is fine for research and a portfolio (R-016(d)). Phases 1 to 4 do not wait on this.
4. **The calibration set, phase 5.3**: 200 news stories hand-labelled by you (bullish / bearish /
   neutral, and which ticker), which is what the scorer's own accuracy is measured against. You are
   the first reviewer here as you are on Katana.
5. **R-022 and R-030 still name models in their Decision text** (R-039 wants tiers there): rewording a Decision is
   yours or needs your word in the session (theGhost.md's header), so J-091 added only a See-also to R-039 on each.
   Say "reword them by tier" and an agent does it, mapping each model to its tier by `docs/rules/tiers.md`.

## Waiting on a run

Nothing. The baselines' runs are done and committed, and the tree run is resumable by horizon (J-081). The
measurement that changes the plan next is the network's run against the tree (4.3).

## Trials: questions to be settled by running something, not by arguing

Each gets a journal entry of class `trial` naming the trial, its result and the decision it produced.

- **T-01 (phase 1.6)** Does the zero-edge strategy's deflated Sharpe sit inside its noise band
  across 100 seeds? If not, the harness is optimistic and nothing built on it means anything.
- **T-02 (phase 3)** Do the published cross-sectional baselines (12-1 momentum, short-term reversal)
  show any edge at all on this universe after 10 bps? A flat result here is informative: it means
  the data or the universe cannot show what the literature found, and that must be understood
  before a network is trained on it.
- **T-03 (phase 4)** Does the network beat the tree at any horizon out of sample? R-009 blocks
  breadth until it does.
- **T-04 (phase 5.3)** Does the pinned Haiku scorer agree with Ghost's hand labels better than
  FinBERT does? If not, the cheaper non-LLM scorer is the feature and R-008's design loses its
  reason.
- **T-05 (phase 6.2)** Does news help the 3- and 5-day horizons and not the 63-day one, as F-04
  predicts? The prediction is written in `docs/RESULTS.md` before the run.

## What to distrust

A number that looks like success. If a result surprises you by being good, distrust the harness
before reporting it, say so, and stop (`docs/GHOST-IN-THE-KERNEL.md`).
