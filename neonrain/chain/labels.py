"""The `contract` label of pump.fun's minted addresses (R-057 (1)): structural, known at a launch's creation.

On pump.fun, any address that receives a mint of a launch (a transfer with `from_id` null, TKH-03) and is not that
launch's curve account (its venue of kind `curve`) is labelled `contract`, one of TKH-03's classes; TKH-04 then
leaves it out of the holders and of `Q`, and reports it as `share_contract`. The rule reads no behaviour over time
(labels carry no stamp, so the future would enter denominators) and names no address, so a successor of the one
found (NR-F-20's "vault") is caught as well. Callers give pump.fun rows only: `pump.LaunchStream.result` for a new
fetch and `scripts.checks.labelpass.read_windows` for stored windows (the R2 files are not rewritten).

Avalanche's launchpad (`unpaired_mints`, R-058 (1)): there a mint to a buyer is a curve buy's token leg, never a grant
of supply, so R-057 (1)'s rule does not apply. A mint's recipient is caught only when no curve swap shares the mint's
key (chain, launch, height, index; `neonrain.chain.arena` gives a curve swap its mint's place) and the mint is outside
the migration's transaction. The frames carry no transaction hash, so the migration's transaction is read as the
mints of the launch's pool venue's `start` second (arena's: the migration block's second); a mint of another
transaction in that second is not caught (R-058 names this). A catch is never labelled: the caller refuses the pass
and the catch returns to the ruling tier with its counts (`caught_unpaired`); Avalanche's labels are arena's own.
Pure: rows in, rows out; no clock, no network, no polars.
"""
from collections.abc import Iterable

CONTRACT = "contract"


def minted(transfers: Iterable[dict], venues: Iterable[dict]) -> list[tuple[str, str, str]]:
    """(chain, launch_id, address) of every mint to an address other than its launch's curve, in the transfers' order;
    ValueError on a mint of a launch with no curve venue (never a guess)."""
    curves = {(v["chain"], v["launch_id"]): v["venue_id"] for v in venues if v["kind"] == "curve"}
    found = []
    for row in transfers:
        if row["from_id"] is not None or row["to_id"] is None:
            continue
        key = (row["chain"], row["launch_id"])
        if key not in curves:
            raise ValueError(f"a mint of launch {row['launch_id']} with no curve venue: the contract rule cannot read it")
        if row["to_id"] != curves[key]:
            found.append((row["chain"], row["launch_id"], row["to_id"]))
    return found


def mint_labels(transfers: Iterable[dict], venues: Iterable[dict]) -> list[dict]:
    """The label rows (`chain`, `address`, `class` `contract`) of the minted addresses, each once, first seen first."""
    addresses = dict.fromkeys((chain, address) for chain, _, address in minted(transfers, venues))
    return [{"chain": chain, "address": address, "class": CONTRACT} for chain, address in addresses]


def by_launches(found: Iterable[tuple[str, str, str]]) -> dict[str, int]:
    """Each address of (chain, launch_id, address) triples with the number of distinct launches it is in."""
    launches: dict[str, set[str]] = {}
    for _, launch, address in found:
        launches.setdefault(address, set()).add(launch)
    return {address: len(seen) for address, seen in launches.items()}


def caught(transfers: Iterable[dict], venues: Iterable[dict]) -> dict[str, int]:
    """Each labelled address with the number of distinct launches it was minted in (R-057 (1): the catch's report)."""
    return by_launches(minted(transfers, venues))


# Decision: R-058 (1)
def unpaired_mints(transfers: Iterable[dict], swaps: Iterable[dict], venues: Iterable[dict]) -> list[tuple[str, str, str]]:
    """Avalanche: (chain, launch_id, address) of every mint that no curve swap of its launch shares the key of and
    that is not in its launch's migration second, in the transfers' order; ValueError on a mint of a launch with no
    curve venue (never a guess)."""
    curves = {(v["chain"], v["launch_id"]): v["venue_id"] for v in venues if v["kind"] == "curve"}
    migrated = {(v["chain"], v["launch_id"]): v["start"] for v in venues if v["kind"] == "pool"}
    paired = {(s["chain"], s["launch_id"], s["height"], s["index"]) for s in swaps
              if curves.get((s["chain"], s["launch_id"])) == s["venue_id"]}
    found = []
    for row in transfers:
        if row["from_id"] is not None or row["to_id"] is None:
            continue
        key = (row["chain"], row["launch_id"])
        if key not in curves:
            raise ValueError(f"a mint of launch {row['launch_id']} with no curve venue: the mint rule cannot read it")
        if (*key, row["height"], row["index"]) not in paired and migrated.get(key) != row["time"]:
            found.append((*key, row["to_id"]))
    return found


def caught_unpaired(transfers: Iterable[dict], swaps: Iterable[dict], venues: Iterable[dict]) -> dict[str, int]:
    """R-058 (1)'s catch for the ruling tier: each caught address with the number of distinct launches it is in."""
    return by_launches(unpaired_mints(transfers, swaps, venues))
