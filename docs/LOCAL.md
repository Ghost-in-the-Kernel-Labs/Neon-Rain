# The viewer on your Windows machine (R-062, R-064)

For anyone with GitHub access to the organization's repositories, by hand, with no agent: the front end
(`scripts/frontend.py`, R-059: the chart, the table, the holders' cost-basis heatmap) running on your own Windows PC
over a data folder you keep outside the repository, filled from a clone of Neon-Rain-Data, where the fetched chain data
is shared (R-064, Data D-003). No Cloudflare account is needed and no RPC call is spent. Ghost can fill the same folder
from R2 with his own token instead (the section "For Ghost: the data from R2").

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

## 2. The two repositories, once

Both are private; Git for Windows asks you to sign in to GitHub in the browser the first time. Clone Neon-Rain (the
code) and Neon-Rain-Data (the data) side by side:

```powershell
cd $HOME\Documents
git clone -c core.autocrlf=false https://github.com/Ghost-in-the-Kernel-Labs/Neon-Rain.git neon-rain
git clone -c core.autocrlf=false https://github.com/Ghost-in-the-Kernel-Labs/Neon-Rain-Data.git neon-rain-data
cd neon-rain
```

`core.autocrlf=false` keeps every file byte for byte as committed. For the data clone it is required: the pull checks
each file's SHA-256, and a text file (`names\avalanche.jsonl`, `avax\exits\index.json`) given Windows line ends
would no longer match and be refused. To update later: `git pull` in both folders; pull the data again (step 4) only if
the code's pull changed `data\viewer.tsv`.

**The data clone is about 0.9 GB**: the WIKI equity prices were removed on 2026-11-19 (R-065), but a deletion
commit leaves them in the history a full clone downloads. The viewer needs only its `chain\` folder (19 MB). To fetch only that, clone it this way
instead (Git 2.27 or later; GitHub serves the filter):

```powershell
cd $HOME\Documents
git clone -c core.autocrlf=false --filter=blob:none --sparse https://github.com/Ghost-in-the-Kernel-Labs/Neon-Rain-Data.git neon-rain-data
cd neon-rain-data
git sparse-checkout set chain
cd ..\neon-rain
```

`--filter=blob:none` downloads the history without the files' contents, `--sparse` checks out only the top folder's
files, and `git sparse-checkout set chain` then downloads and checks out `chain\` alone; a later `git pull` keeps to
it. These two commands were not run against GitHub when this was written (2026-11-19): a local copy of the
repository does not serve the filter, so they could not be tried here. If they fail, use the full clone above.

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

## 4. The data folder, filled from the data clone

Anywhere **outside** both repositories, e.g. `C:\nr-data`. The pull and the viewer both refuse a folder inside the
repository (chain data never enters it, R-011), and the pull also refuses one inside the data clone. In the
`neon-rain` folder, in a PowerShell window:

```powershell
.venv\Scripts\python scripts\pull_data.py --source ..\neon-rain-data --data C:\nr-data
```

What it does: `data\viewer.tsv` in the repository lists every file the viewer reads (relative path, SHA-256, bytes;
186 files, 19.0 MB on 2026-11-18, with the exit index). Each is copied from `..\neon-rain-data\chain\<its path>` to
`C:\nr-data\<its path>`, its hash checked before it is moved into place (a file whose bytes do not hash to the list's
is refused and never written; one the clone lacks is reported as failed). A file already there with the right hash is
skipped, so after an interruption (Ctrl+C) run the same command again and it carries on. It sends no request and reads
no token. It ends with one line: files listed, fetched, already in place, failed. Exit code 0 when every file is
in place. Stop the viewer before a pull: Windows does not let a file the viewer has open be replaced.

After a `git pull` that changes `data\viewer.tsv`, `git pull` in `..\neon-rain-data` too, then pull the data again: only
the files that changed are copied. If the code's list is newer than your data clone, the changed files are refused
(their old bytes in the clone hash to the old list) until the data clone is pulled.

The past-exits panel under the heatmap (R-059's sixth amendment: history, not a forecast) reads the exit index
`avax\exits\` only; a `git pull` of both then a pull of the data brings it. Without it the panel says "no exit index on
disk"; for a launch fetched live it says "no histories for this launch's holders" and sends no request.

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
| `avax\exits\index.json`, `legs.parquet`, `entries.parquet` | the past-exits panel: what the holders did before on other launches (built in the cloud by `scripts/exits_index.py`; the raw histories are not pulled) | `frontexits.py` |
| `live\` | written by the viewer itself: launches fetched live (not in the list) | `frontlive.py` |

The two USD series are still being fetched (2026-11-18): the list holds their checkpoints as they stood when it was
written, so dollars cover only the part fetched by then (a launch past it says USD is refused; its own units still
work). The list is regenerated, by an agent in the cloud, when the series are whole, and the changed files committed
to Neon-Rain-Data at the same paths (Data D-003); then `git pull` in both and pull again.
The Solana frames are the 37 windows of the cloud's viewer folder, not yet all 183 of the universe; there is no
`names\solana.jsonl` yet.

How the list is made (for an agent): `.venv/bin/python scripts/viewer_list.py --data /home/user/nr-data --store`
(`scripts/checks/viewerlist.py`) puts every file the viewer reads in R2, then writes `data/viewer.tsv`; the list's
row in `data/MANIFEST.md` (its hash, count and size) is then updated by hand, and each changed file is copied into
Neon-Rain-Data's `chain/` at its path, hash-checked, and committed there (R-064, Data D-003).

## 5. Start it

```powershell
.venv\Scripts\python -X utf8 scripts\frontend.py --data C:\nr-data
```

Then open http://127.0.0.1:8765 in your browser. Stop it with Ctrl+C in that window (a traceback ending in
`KeyboardInterrupt` is normal). Another port: add `--port 8766`.

`-X utf8` is needed: the repository's documents and the names are UTF-8, and Windows reads text in its own code page
unless told; without it the viewer refuses to start and says so. It binds 127.0.0.1 only: nothing on your network
can reach it, so Windows' firewall has nothing to ask.

## For Ghost: the data from R2

The data is also in the project's R2 bucket, and Ghost can fill the data folder from there with his own read-only
token instead of step 4 (R-062 (6)); nobody else needs this.

### A read-only Cloudflare token, once

The bucket is `neon-rain-chain`, each file named by its SHA-256. The pull reads it with a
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

### The pull from R2

The same data folder as step 4. In the repository's folder, in a PowerShell window:

```powershell
$env:CLOUDFLARE_API_TOKEN = Read-Host "Cloudflare token"       # paste it (it shows as you paste); this window only
$env:CLOUDFLARE_ACCOUNT_ID = "<your account ID from above>"
.venv\Scripts\python scripts\pull_data.py --data C:\nr-data
```

`$env:` sets a variable for this PowerShell window alone: it is gone when the window closes, and nothing is written
to disk. Do not use `setx` (that stores it in your profile). The pull never prints the token, and replaces any echo
of it in an error with `[token]`.

It does what step 4 does, but downloads each file from R2 by its SHA-256 instead of copying it from the data clone.

## What the page does from your machine

The page offers Avalanche alone, priced in AVAX (R-059's fifth amendment (5)). Started with `--solana` it shows
Solana's frames and the USD units as before.

Beside the **Holders' cost basis** heatmap, at its right on the same price axis, the **profit column** ("now") is
the holders' cost basis at the last trade at or before the moment: red above the price line (held at a loss), green
at or below it (held at a profit), with the shares and holders of each, the unknown-basis share, the median cost
over the price and the profit bands beside it. It describes past trades; no take-profit or stop-loss level is drawn
(R-061).

Everything it shows is read from the data folder; a GET never fetches. Three things reach the internet, each only on
your press (a POST from the page itself; never a page load or a timer), and each writes only under `C:\nr-data\live`:

- **Newest launches**: the button lists the newest creates of the Arena launchpad (at most 20, each with its
  address, or its create transaction when the listing does not say the token, its age, and a name where the
  listing carries one: chain text, never the identity). At most 5 requests a listing, one listing a minute, 200
  listing requests a UTC day. Pressing a launch runs its count; the fetch is a second press.
- **A live fetch** of an Avalanche token not on disk, with the count and fetch buttons: a count at most 60 requests,
  a fetch at most 2,000.
- **Refresh**, on a live launch younger than 7 days (the page marks it "observed until <time>, window not
  complete"): counted first (at most 60), then fetched on a press, reading only the transactions that are new (the
  receipts already kept cost nothing), at most 2,000, to now or to the launch's 7 days. One refresh of a launch a
  minute. The old chart stays readable until the new one is whole; a stopped refresh leaves it as it was. A launch
  whose record reaches its 7 days is refused: "whole: nothing new in the window".

All three count in the 10,000 live requests a day and each is a line of `C:\nr-data\live\ledger.jsonl`. The rate
limiter keeps its state in `C:\nr-data\avax` (`--locks` to put it elsewhere). Solana's live fetch is off unless
started with `--live-solana`.

## Rehearsal before the interview

The day before, in the repository's folder:

1. `git pull` in both folders. If it changed `data\viewer.tsv`, stop the viewer and pull the data again (step 4);
   otherwise not.
2. Start the viewer (step 5) and open http://127.0.0.1:8765.
3. Press **Newest launches**. Pick a launch under a day old (the age is on each line).
4. Its count runs at once: the page shows the transactions and the requests. Press **Fetch**.
5. When it is done the chart and the **Holders' cost basis** heatmap are drawn, marked "live fetch, not in the
   universe" and "observed until <time>, window not complete".
6. A minute or more later, press **Refresh**, then **Fetch the new part**: the chart and the heatmap are redrawn.

A stop with 429s ("stopped: ... answered 429", or a listing "cut short"): the public endpoint is busy. Wait a
minute and press the same button again; the checkpoint is kept, so nothing read is read twice. If it stops again
during the call, show a launch already fetched (the token box lists them) or a census launch.

## What was proved and what was only simulated (2026-11-18)

Proved on Linux: the viewer's whole import path (32 files of ours) imports nothing Windows lacks and needs only
the two packages (`scripts/checks/portable.py`, `test/test_portable.py`); the lock file installs into an empty venv and
the viewer serves from it; the Windows wheel's bytes match its hash. Only simulated: Windows itself. The file lock
(`scripts/checks/filelock.py`, `msvcrt` on Windows) was tested against a fake `msvcrt` that keeps the real one's
contract; the first run on your machine is the first real one.

The pull from R2 (R-062 (6)), proved on Linux: its import path (`scripts/pull_data.py`, three files of ours) holds
nothing Windows lacks and nothing outside the viewer's lock (`test/test_pull.py`); offline against a fake bucket, every
hash is checked before a rename, a wrong one leaves the old file, an interrupted pull resumes, a folder inside the
repository is refused, and the token is sent as the bearer, never printed, and scrubbed from errors that echo it. Run
for real in the cloud on 2026-11-18 with the session's proxy token: 183 files, 18.2 MB, all fetched and checked, a
second run skipped all 183, and a viewer over that folder answered the heatmap of the most traded Avalanche launch.
Only on your machine: your own token (that `Workers R2 Storage: Read` is enough for the list and get calls, and that
the pull works with `CLOUDFLARE_ACCOUNT_ID` set) and Windows' own urllib, certificates and file renames.

The live demo (R-059's fifth amendment, 2026-11-18), proved on Linux offline against a fake chain
(`test/test_frontlive_demo.py`): the listing's caps (5 requests even with retries, one a minute, the day's 200), its
ledger line, a refresh reading only the new receipts, a whole record refused, a stopped refresh leaving the old record
and chart readable, one refresh a minute, Avalanche alone without `--solana`, and the new POSTs refused without the
page's own Origin; the new modules are on the portable import path. One real listing in the cloud (5 requests): 20
creates, the newest 5.5 hours old, and none of the listing's rows named its token, so each is counted by its create
transaction (one more request inside the count's 60). Only on your machine: a real count, fetch and refresh from your
own address, and Windows replacing a frame file the viewer has just read.

The pull from a data clone (step 4, R-064), proved on Linux (2026-11-19): offline in temporary folders
(`test/test_pull.py`), each file is copied from the clone's `chain\` and hash-checked before the rename, a file of other
bytes is refused and nothing written, a file the clone lacks fails and a second run after it arrives resumes, a
folder inside either repository is refused, and no request is sent and no token or environment variable read. Run for
real against the data clone with no token set: every file of the list arrived and checked, and a viewer over that
folder answered the heatmap of an Avalanche launch with its past exits. The sparse clone (step 2) was not run. Only
on your machine: Windows' own file copies and renames.

## A package for someone else's machine (2026-11-18)

`.venv/bin/python scripts/export_viewer.py --out DIR [--data /home/user/nr-data]` (logic `scripts/checks/viewerexport.py`)
writes the viewer alone, with none of the repository's records: its import closure, the page, `requirements-viewer.lock`
(Windows x64, Linux x86_64 and macOS arm64 and x86_64 wheels, R-062 (7)) and a README for the reader, plus, with
`--data`, Avalanche's census frames and names table checked against `data/viewer.tsv`; then `DIR.zip` and its SHA-256.
In the package the record panel says "not in this package", and its own `data/` folder is allowed (it is not the
repository). DIR must be outside the repository and new or empty.
