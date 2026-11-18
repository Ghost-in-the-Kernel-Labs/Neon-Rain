"""The front end's record at a moment (R-059, slice (v)): what the harness has on record for a network at a moment,
read and shown, never computed. The page has no score and compares no prediction with what came after (HAR-09,
R-051): every number here is a trials line's own.

The record read (paths relative to the repository):
  * `harness/token_trials.tsv`: the token harness's lines (TKH-23), absent until its first run;
  * `harness/trials.tsv`: the equity harness's lines; not tokens, so they never apply (counted only);
  * `docs/RESULTS.md`'s T-08 and T-07 sections: the token tests on record, and the config hashes they cite;
  * `harness/token_goldens/`: the freeze's goldens, a synthetic market's, so no real token's.

Keys. A trials line is keyed by its config hash, its date (a UTC day), horizon and metric (the header line names the
columns). It names no token and no network: a run's launches are counted in its note, never listed. So no measurement
on record applies to one token; the page says NO_MEASUREMENT for the token, with NO_TOKEN_KEY, and no key is made up.
What it shows apart is the network's record at the moment: the token lines whose config hash a RESULTS section cites
(a line no section cites is a draft, TKH-23, and its network is not on record: counted, not shown), the section's
network that of its sample (`SECTIONS`). The moment is cut by day: a line dated D is on record from the end of D (UTC),
so a moment never reads a line written later that day.

Without the record (the exported viewer, `scripts/checks/viewerexport.py`, carries none of these files): `record` answers
`absent` with NOT_HERE, and the page says so in place of the panel; no file is read and nothing raises."""
from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

TOKEN_TRIALS = "harness/token_trials.tsv"
EQUITY_TRIALS = "harness/trials.tsv"
RESULTS = "docs/RESULTS.md"
GOLDENS = "harness/token_goldens/token_config_hash.json"
SECTIONS = {"T-08": "solana", "T-07": "solana"}  # both samples are pump.fun launches, Solana's universe (R-050)
HASH = re.compile(r"\b[0-9a-f]{16}\b")
NO_MEASUREMENT = "no measurement on record for this token at this moment"
NO_TOKEN_KEY = ("the record names no token: a trials line is keyed by config hash and date, and a run's launches "
                "are counted in its note, never listed")
NOT_HERE = "not in this package: the harness's record stays with the project"


def lines(path: Path) -> list[dict]:
    """A trials file's lines as dicts keyed by its header line; [] when the file is absent."""
    if not path.is_file():
        return []
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE))


def sections(text: str) -> list[dict]:
    """The RESULTS sections of `SECTIONS`: id, title (the heading's text), network and the config hashes cited."""
    found = []
    parts = re.split(r"(?m)^## ", text)
    for part in parts[1:]:
        heading, _, body = part.partition("\n")
        key = heading.split(":", 1)[0].strip()
        if key in SECTIONS:
            found.append({"id": key, "title": heading.strip(), "network": SECTIONS[key],
                          "hashes": sorted(set(HASH.findall(body)))})
    return found


def day_end(as_of: int | None) -> date | None:
    """The last UTC day whose lines are on record at `as_of` (the day before its own), None for no cut."""
    if as_of is None:
        return None
    return datetime.fromtimestamp(as_of, timezone.utc).date() - timedelta(days=1)


def on_record(line: dict, until: date | None) -> bool:
    """Whether the line was whole by the moment: no cut, or its date at or before `until` (a bad date never is)."""
    if until is None:
        return True
    try:
        return date.fromisoformat(line["date"]) <= until
    except (TypeError, ValueError):
        return False


def goldens(root: Path) -> str:
    """One sentence on the frozen goldens: the market they were made on."""
    path = root / GOLDENS
    if not path.is_file():
        return "no token goldens on record"
    manifest = json.loads(path.read_text())["config"]["data_manifest"]
    return f"the token goldens are a synthetic market's ({', '.join(f'{k} {v}' for k, v in manifest.items())}): " \
           "no real token"


def held(root: Path) -> bool:
    """Whether any file of the record is under root: none in the exported viewer."""
    return any((root / name).is_file() for name in (RESULTS, TOKEN_TRIALS, EQUITY_TRIALS, GOLDENS))


def record(root: Path, network: str, token: str, as_of: int | None = None) -> dict:
    """The record at a moment for the page: nothing for the token (NO_MEASUREMENT), and the network's token lines
    on record at `as_of` that a RESULTS section cites, with what was left out counted; `absent` with NOT_HERE when
    root holds no file of the record."""
    if not held(root):
        return {"network": network, "token": token.strip(), "as_of": as_of, "absent": True, "message": NOT_HERE}
    until = day_end(as_of)
    cited = sections((root / RESULTS).read_text()) if (root / RESULTS).is_file() else []
    by_hash = {h: s for s in cited for h in s["hashes"]}
    known = [line for line in lines(root / TOKEN_TRIALS) if on_record(line, until)]
    mine = [{**line, "section": by_hash[line["config_hash"]]["id"]} for line in known
            if line.get("config_hash") in by_hash and by_hash[line["config_hash"]]["network"] == network]
    return {
        "network": network,
        "token": token.strip(),
        "as_of": as_of,
        "absent": False,
        "lines_until": until.isoformat() if until else None,
        "token_measurements": [],
        "token_message": NO_MEASUREMENT,
        "why": NO_TOKEN_KEY,
        "network_measurements": mine,
        "network_message": None if mine else f"no measurement on record for {network} at this moment",
        "sections": [{k: s[k] for k in ("id", "title", "network")} | {"cited_hashes": len(s["hashes"])}
                     for s in cited if s["network"] == network],
        "uncited_lines": sum(line.get("config_hash") not in by_hash for line in known),
        "equity_lines": len(lines(root / EQUITY_TRIALS)),
        "goldens": goldens(root),
    }
