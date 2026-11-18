# Neon Rain viewer

A viewer for tokens launched on the Arena launchpad on Avalanche's C-Chain. It runs on your own machine, reads
chain data from a folder you choose, and draws for one launch its price, its trades and the holders' cost-basis
heatmap. Prices are in AVAX.

## What it is not

It makes no prediction and gives no score. Every number on the page is read from the chain data or computed
directly from it; the page's "Prediction" panel says there is none. The heatmap describes past trades.

## The holders' cost-basis heatmap, and how to read it

Time runs across, from the launch's create to the end of its observed window (or to the moment you choose with
"As of"). Price per token runs down, on log-spaced bins. Each cell is the share of the known-basis held supply
whose holder's average cost falls in that price bin at that time. The price line is drawn over it.

- **Cost** is the average-cost method: a holder's average cost is what its decoded buys cost over the tokens they
  bought, less what it sold at that average.
- **Unknown basis.** Tokens that reached a holder other than by a decoded swap (a transfer in, a mint) are never
  priced at zero and never spread over the cells; their share of held supply is the strip above the map.
- **Not holders.** Pool, router and launchpad addresses are labelled, left out of the map and listed apart.
- **No look-ahead.** Each column shows every holder's state at that column's end second: no column reads a later
  trade, and the price axis spans only the trades up to the last column drawn.
- **Reading it.** Mass above the price line is supply held at a loss (holders underwater); mass below it is supply
  held at a profit. The line under the map says, at the last column, what share of the known-basis supply was
  underwater. Hovering a cell gives its time, price bin and share.

The holders shown are those of the launch's first 7 days as fetched, not today's holders.

## Install (Python 3.12, once)

The lock pins two packages, polars and polars-runtime-32, each wheel checked against its SHA-256 hash: Windows
x64, Linux x86_64 and macOS (Apple silicon and Intel). Nothing else is installed.

Windows (PowerShell), in this folder:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install --only-binary :all: --require-hashes -r requirements-viewer.lock
```

macOS or Linux, in this folder:

```sh
python3.12 -m venv .venv
.venv/bin/pip install --only-binary :all: --require-hashes -r requirements-viewer.lock
```

## Run

Windows:

```powershell
.venv\Scripts\python -X utf8 scripts\frontend.py --data <data folder>
```

macOS or Linux:

```sh
.venv/bin/python -X utf8 scripts/frontend.py --data <data folder>
```

Then open http://127.0.0.1:8765 (another port: `--port 8766`). It binds 127.0.0.1 only. Stop it with Ctrl+C.
`-X utf8` is required on Windows (the viewer refuses to start without it) and harmless elsewhere.

The data folder can be any folder you can write to; the viewer writes only under `<data folder>/live` and keeps
its rate limiter's state in `<data folder>/avax` (`--locks <folder>` to put it elsewhere).
{sample}
## Your own token

Two ways in, each starting from an empty or a filled data folder:

1. **Newest launches**: lists the launchpad's newest creates, with each one's age. Pick one: its count runs at
   once (how many transactions and requests the fetch would take). Press **Fetch**. When it is done the chart and
   the **Holders' cost basis** heatmap are drawn, marked "live fetch" and, for a launch younger than 7 days,
   "observed until <time>, window not complete". Later, **Refresh** reads it again to now, fetching only the
   transactions that are new, then **Fetch the new part**.
2. **An address**: paste an Arena launchpad token's address in the token box, press **Show**, then **Count**, then
   **Fetch**.

## Limits

- **The window**: a launch's first 7 days. A launch whose record reaches its 7 days is whole; Refresh refuses it.
- **Caps, enforced by the viewer**: a count at most 60 requests; a fetch at most 2,000; a listing of newest
  launches at most 5 requests, one listing a minute and 200 listing requests a UTC day; one refresh of a launch a
  minute; 10,000 live requests a day in all. Each request is a line of `<data folder>/live/ledger.jsonl`.
- **What your machine calls**, and only on a press (a page load never fetches): Avalanche's public Data API
  (`glacier-api.avax.network`) and the public C-Chain RPC (`api.avax.network`). No key, no account.
- **On a 429** ("stopped: ... answered 429", or a listing "cut short"): the public endpoint is busy. The viewer
  already backs off and retries; when it stops, wait a minute and press the same button again. The checkpoint is
  kept, so nothing read is read twice.

## The method behind it

The viewer is the visible part of a research project that asks whether holders' behaviour (each holder's cost
basis, and what that holder did on comparable tokens) says anything about where a small token's price tops or
bottoms, beyond what the chart says. It is run as a test, not as a product:

- **The harness first.** The evaluation harness is adversarially tested and frozen, its outputs held by golden
  files, before any model is fitted.
- **Out of time.** Tests are scored on later periods and held-out token groups, never on what a model was fitted
  on; every number carries its trial count and its spread across folds and groups.
- **The kill criterion before the run.** Each test's pass and fail lines are written down before it runs.
- **A null result is a finding.** That a wallet's own history adds nothing over its cohort, or that holder data
  adds nothing over a volatility-scaled barrier, would be written up as a result.

No model is built yet. The heatmap is descriptive: it is the data the later tests will use, drawn.

## Licence

Shared for evaluation only; all rights reserved.
