# The viewer on your Windows machine (R-062)

For Ghost, by hand, with no agent: the front end (`scripts/frontend.py`, R-059: the chart, the table, the holders'
cost-basis heatmap) running on your own Windows PC over a data folder you keep outside the repository. This is step 1.
Step 2, pulling the data from R2 with your own token, is **not yet built**: until it is, the data folder is filled by
hand (below).

Every command is PowerShell. Nothing here needs an administrator window except, perhaps, the two installs.

## 1. Python 3.12 and Git, once

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Git.Git
```

Then open a **new** PowerShell window (so both are on the PATH) and check:

```powershell
py -3.12 --version     # Python 3.12.x
git --version
```

Without winget: the 64-bit installer from python.org (3.12, "Windows installer (64-bit)"), with the `py` launcher
ticked; and Git for Windows from git-scm.com. Use 64-bit Python: the lock has the Windows x64 wheel only.

## 2. The repository, once

The repository is private; Git for Windows asks you to sign in to GitHub in the browser the first time.

```powershell
cd $HOME\Documents
git clone -c core.autocrlf=false https://github.com/Ghost-in-the-Kernel-Labs/Neon-Rain.git neon-rain
cd neon-rain
```

`core.autocrlf=false` keeps every file byte for byte as committed; the viewer would work without it, but nothing then
differs between your copy and the cloud's. To update later: `git pull` in that folder.

## 3. The packages, once (and again after a `git pull` that changes `requirements-viewer.lock`)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install --only-binary :all: --require-hashes -r requirements-viewer.lock
```

That installs two packages and nothing else: polars 2.0.0 and polars-runtime-32 2.0.0, the same versions as
`requirements.lock`, each wheel checked against its hash (pip refuses a file whose hash differs). The viewer needs no
other package; the full `requirements.lock` is the cloud sessions' and is not for this machine. No activation script
is run, so PowerShell's execution policy does not matter. If the viewer later prints a warning that your CPU lacks
instructions polars expects, tell an agent: that is a different polars runtime, a dependency question.

## 4. The data folder

Anywhere **outside** the repository, e.g. `C:\nr-data`. The viewer refuses a folder inside the repository (chain data
never enters it, R-011).

```powershell
mkdir C:\nr-data
```

What the viewer reads from it (all optional; a network with no frames says so on the page):

| Path under the data folder | What it gives | Read by |
| --- | --- | --- |
| `universe\<batch>\launches.parquet`, `swaps.parquet` | Solana's launches and trades | `scripts/checks/frontend.py` |
| `universe\<batch>\transfers.parquet`, `labels.parquet` | Solana's heatmap (labels: pools and the launchpad set apart) | `frontheat.py` |
| `avax\census\<batch>\launches.parquet`, `swaps.parquet`, `transfers.parquet`, `labels.parquet` | the same for Avalanche | `frontend.py`, `frontheat.py` |
| `quote\solusd.parquet` (or its `.ckpt`) | SOL in USD: prices and the heatmap in dollars | `frontend.py` |
| `avax\quote\avax_usd.parquet` (or its `.ckpt`) | AVAX in USD | `frontend.py` |
| `names\solana.jsonl`, `names\avalanche.jsonl` | a token found by its name | `frontnames.py` |
| `live\` | written by the viewer itself: launches fetched live | `frontlive.py` |

`<batch>` is any folder name; every batch folder is read. A view needs at least a network's `launches.parquet` and
`swaps.parquet`; the heatmap also `transfers.parquet`; dollars need the quote series. Until step 2, copy these from
where the cloud keeps them (the same layout as `/home/user/nr-data` there).

## 5. Start it

```powershell
.venv\Scripts\python -X utf8 scripts\frontend.py --data C:\nr-data
```

Then open http://127.0.0.1:8765 in your browser. Stop it with Ctrl+C in that window (a traceback ending in
`KeyboardInterrupt` is normal). Another port: add `--port 8766`.

`-X utf8` is needed: the repository's documents and the names are UTF-8, and Windows reads text in its own code page
unless told; without it the viewer refuses to start and says so. It binds 127.0.0.1 only: nothing on your network
can reach it, so Windows' firewall has nothing to ask.

## What the page does from your machine

Everything it shows is read from the data folder; a GET never fetches. The one thing that reaches the internet is a
**live fetch** of an Avalanche token not on disk, which you start with the page's count and fetch buttons: it sends
requests from your machine to Avalanche's public endpoints, under R-059's caps (a count at most 60 requests, a fetch
at most 2,000, 10,000 a day), and writes only under `C:\nr-data\live`. Its rate limiter keeps its state in
`C:\nr-data\avax` (`--locks` to put it elsewhere). Solana's live fetch is off unless started with `--live-solana`.

## What was proved and what was only simulated (2026-11-18)

Proved on Linux: the viewer's whole import path (32 files of ours) imports nothing Windows lacks and needs only
the two packages (`scripts/checks/portable.py`, `test/test_portable.py`); the lock file installs into an empty venv and
the viewer serves from it; the Windows wheel's bytes match its hash. Only simulated: Windows itself. The file lock
(`scripts/checks/filelock.py`, `msvcrt` on Windows) was tested against a fake `msvcrt` that keeps the real one's
contract; the first run on your machine is the first real one.
