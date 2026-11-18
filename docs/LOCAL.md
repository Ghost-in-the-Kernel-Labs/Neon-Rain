# The viewer on your Windows machine (R-062)

For Ghost, by hand, with no agent: the front end (`scripts/frontend.py`, R-059: the chart, the table, the holders'
cost-basis heatmap) running on your own Windows PC over a data folder you keep outside the repository, filled from R2
with your own read-only Cloudflare token (R-062 (6)).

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

## 4. A read-only Cloudflare token, once

The data is in the project's R2 bucket (`neon-rain-chain`), each file named by its SHA-256. The pull reads it with a
Cloudflare **API token** of your own that can read R2 and do nothing else. It calls two things only: list the bucket's
objects and get one object, through `api.cloudflare.com`; it never writes or deletes.

In the Cloudflare dashboard (dash.cloudflare.com):

1. Your account ID (32 hexadecimal characters): on the account's home page press Ctrl+K, type `Copy account ID` and
   pick it; or **Workers & Pages** > **Account Details** > the copy button beside **Account ID**.
2. **My Profile** (top right) > **API Tokens** > **Create Token** > **Create Custom Token** ("Get started").
3. Name: `neon-rain viewer read`.
4. Permissions: one row, **Account** | **Workers R2 Storage** | **Read**. Nothing else: no Edit, no Zone row.
5. Account Resources: **Include** | your account.
6. Optional: Client IP Address Filtering (your home address) and a TTL (an end date); both only narrow it.
7. **Continue to summary**: it should read "Workers R2 Storage:Read" on your account, nothing more. **Create Token**.
8. Copy the token now: it is shown once. Keep it in your password manager. Never put it in a file in the repository,
   in a script, or in a chat with an agent.

(The **R2** page's own "Manage API tokens" makes S3 keys, which this pull does not use: make the token as above.)

To check the token before a pull (it answers `"status": "active"`):

```powershell
$env:CLOUDFLARE_API_TOKEN = Read-Host "Cloudflare token"
curl.exe -s https://api.cloudflare.com/client/v4/user/tokens/verify -H "Authorization: Bearer $env:CLOUDFLARE_API_TOKEN"
```

## 5. The data folder, filled from R2

Anywhere **outside** the repository, e.g. `C:\nr-data`. The pull and the viewer both refuse a folder inside the
repository (chain data never enters it, R-011). In the repository's folder, in a PowerShell window:

```powershell
$env:CLOUDFLARE_API_TOKEN = Read-Host "Cloudflare token"       # paste it (it shows as you paste); this window only
$env:CLOUDFLARE_ACCOUNT_ID = "<your account ID from step 4>"
.venv\Scripts\python scripts\pull_data.py --data C:\nr-data
```

`$env:` sets a variable for this PowerShell window alone: it is gone when the window closes, and nothing is written
to disk. Do not use `setx` (that stores it in your profile). The pull never prints the token, and replaces any echo
of it in an error with `[token]`.

What it does: `data\viewer.tsv` in the repository lists every file the viewer reads (relative path, SHA-256, bytes;
183 files, 18.2 MB on 2026-11-18). Each is downloaded to `C:\nr-data\<its path>`, its hash checked before it is
moved into place (a file whose bytes do not hash to the list's is refused and never written). A file already there
with the right hash is skipped, so after an interruption (Ctrl+C, a dropped connection) run the same command again and
it carries on. It ends with one line: files listed, fetched, already in place, failed. Exit code 0 when every file is
in place. Stop the viewer before a pull: Windows does not let a file the viewer has open be replaced.

After a `git pull` that changes `data\viewer.tsv`, pull the data again: only the files that changed are fetched.

What the list holds, and what the viewer reads from the folder (all optional; a network with no frames says so on
the page):

| Path under the data folder | What it gives | Read by |
| --- | --- | --- |
| `universe\<batch>\launches.parquet`, `swaps.parquet` | Solana's launches and trades | `scripts/checks/frontend.py` |
| `universe\<batch>\transfers.parquet`, `labels.parquet` | Solana's heatmap (labels: pools and the launchpad set apart) | `frontheat.py` |
| `avax\census\<batch>\launches.parquet`, `swaps.parquet`, `transfers.parquet`, `labels.parquet` | the same for Avalanche | `frontend.py`, `frontheat.py` |
| `quote\solusd.parquet` (or its `.ckpt`) | SOL in USD: prices and the heatmap in dollars | `frontend.py` |
| `avax\quote\avax_usd.parquet` (or its `.ckpt`) | AVAX in USD | `frontend.py` |
| `names\solana.jsonl`, `names\avalanche.jsonl` | a token found by its name | `frontnames.py` |
| `live\` | written by the viewer itself: launches fetched live (not in the list) | `frontlive.py` |

The two USD series are still being fetched (2026-11-18): the list holds their checkpoints as they stood when it was
written, so dollars cover only the part fetched by then (a launch past it says USD is refused; its own units still
work). The list is regenerated, by an agent in the cloud, when the series are whole; then `git pull` and pull again.
The Solana frames are the 37 windows of the cloud's viewer folder, not yet all 183 of the universe; there is no
`names\solana.jsonl` yet.

How the list is made (for an agent): `.venv/bin/python scripts/viewer_list.py --data /home/user/nr-data --store`
(`scripts/checks/viewerlist.py`) puts every file the viewer reads in R2, then writes `data/viewer.tsv`; the list's
row in `data/MANIFEST.md` (its hash, count and size) is then updated by hand.

## 6. Start it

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

The pull (step 5, R-062 (6)), proved on Linux: its import path (`scripts/pull_data.py`, three files of ours) holds
nothing Windows lacks and nothing outside the viewer's lock (`test/test_pull.py`); offline against a fake bucket, every
hash is checked before a rename, a wrong one leaves the old file, an interrupted pull resumes, a folder inside the
repository is refused, and the token is sent as the bearer, never printed, and scrubbed from errors that echo it. Run
for real in the cloud on 2026-11-18 with the session's proxy token: 183 files, 18.2 MB, all fetched and checked, a
second run skipped all 183, and a viewer over that folder answered the heatmap of the most traded Avalanche launch.
Only on your machine: your own token (that `Workers R2 Storage: Read` is enough for the list and get calls, and that
the pull works with `CLOUDFLARE_ACCOUNT_ID` set) and Windows' own urllib, certificates and file renames.
