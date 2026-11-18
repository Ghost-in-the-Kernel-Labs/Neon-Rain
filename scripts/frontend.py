"""The front end (R-059): a page on this machine only, over the frames on disk.

    .venv/bin/python scripts/frontend.py --data /home/user/nr-data [--port 8765] [--locks /home/user/nr-data/avax]
        [--solana] [--live-solana] [--sol-locks /home/user/nr-data/sol]
    .venv\\Scripts\\python -X utf8 scripts\\frontend.py --data C:\\nr-data      (Windows: docs/LOCAL.md)

Serves `scripts/frontend/index.html` and JSON answers: `/api/networks`, `/api/launches?network=`,
`/api/view?network=&token=&as_of=` (`scripts/checks/frontend.py`), `/api/heatmap?network=&token=&as_of=&units=`
(the holders' cost-basis heatmap, `frontheat.py`; units `usd` or the quote's), `/api/record?network=&token=&as_of=` (the
harness's record at the moment, read from the repository, `frontrecord.py`), `/api/names?network=&name=` (the
addresses of a name: the names table, then the live folders' names, `frontnames.py`) and `/api/fetch-status`; a GET never fetches.
The live fetch (R-059 as amended, slice (iii); `scripts/checks/frontlive.py`) is two POSTs with a JSON body
`{network, token, prefix}`, refused (403) unless the Origin is this server's own address: `/api/count` (answered
when counted) and `/api/fetch` (run in a background thread, one at a time; `/api/fetch-status` says how far); R-059's
fifth amendment adds `/api/newest` (the launchpad's newest creates, `frontlive_list.py`), `/api/refresh-count` and
`/api/refresh` (a young live launch read again, `frontlive_refresh.py`), Avalanche's only. The page offers Avalanche
alone, in AVAX, unless started with `--solana` (or `--live-solana`), which shows Solana's frames and USD as before.
Avalanche: every request through R-056's limiter in `--locks`. Solana (`scripts/checks/frontlive_sol.py`, Solana's
public RPC through the Limiter in `--sol-locks`) only with `--live-solana`, off by default and turned on by the
coordinator once SOL/USD is whole and `scripts/frontend_check.py` has answered identical; off, a Solana POST answers
SOLANA_OFF. Binds 127.0.0.1;
refuses a data folder inside the repository (chain data never enters it); writes nothing but `<data>/live` (and
the shared limiter's own state in `--locks`). A lock folder not given is the fetch scripts' own (`avax_quote.LOCKS`,
`frontlive_sol.LOCKS`) when it exists on this machine, so R-056's limiter stays shared with them, else `<data>/avax` and
`<data>/sol` (`lock_folder`). On Windows the server refuses to start unless Python reads text as UTF-8 (`-X utf8`):
the repository's documents and the names table are UTF-8, and Windows' default code page is not (`text_problem`)."""
from __future__ import annotations

import argparse
import codecs
import json
import locale
import os
import sys
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import NamedTuple
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.chain import avax_quote, quote_usd  # noqa: E402
from scripts.checks import (  # noqa: E402
    avaxclient, frontend, frontheat, frontlive, frontlive_list, frontlive_refresh, frontlive_sol, frontnames, frontrecord)

PAGE = Path(__file__).with_name("frontend") / "index.html"
HOST = "127.0.0.1"
REPOSITORY_MARKS = (".git", "theGhost.md")  # what the repository has and the exported viewer never carries
BODY_MAX = 4096
Make = Callable[[], tuple[avaxclient.Client, frontlive.Guard]]
Clock = Callable[[], float]
POSTS = ("/api/count", "/api/fetch", "/api/newest", "/api/refresh-count", "/api/refresh")
AVALANCHE_ONLY = ("/api/newest", "/api/refresh-count", "/api/refresh")
SOLANA_HIDDEN = "Solana is shown only when the server is started with --solana (R-059's fifth amendment (5))"


class Route(NamedTuple):
    """One network's live fetch: a fresh (client, guard) per count or fetch, the token's check, the count, the fetch."""
    make: Make
    token: Callable[[str], str]
    count: Callable[[avaxclient.Client, frontlive.Guard, Path, str, Clock], dict]
    fetch: Callable[[avaxclient.Client, frontlive.Guard, Path, str, Clock, bool, Callable[[dict], None]], dict]
    refresh_count: Callable[[avaxclient.Client, frontlive.Guard, Path, str, Clock], dict] | None = None
    refresh: Callable[[avaxclient.Client, frontlive.Guard, Path, str, Clock, bool, Callable[[dict], None]], dict] | None = None


def avalanche_count(client: avaxclient.Client, guard: frontlive.Guard, folder: Path, token: str, clock: Clock) -> dict:
    return frontlive.count(client, avaxclient.Blocks(client), guard, folder, token)


def avalanche_fetch(client: avaxclient.Client, guard: frontlive.Guard, folder: Path, token: str, clock: Clock,
                    prefix: bool, note: Callable[[dict], None]) -> dict:
    return frontlive.fetch(client, avaxclient.Blocks(client), guard, folder, token, clock, prefix, note)


def avalanche_refresh_count(client: avaxclient.Client, guard: frontlive.Guard, folder: Path, token: str,
                            clock: Clock) -> dict:
    return frontlive_refresh.count(client, avaxclient.Blocks(client), guard, folder, token, clock)


def avalanche(make: Make) -> Route:
    return Route(make, frontlive.address, avalanche_count, avalanche_fetch, avalanche_refresh_count,
                 frontlive_refresh.fetch)


def solana(make: Make) -> Route:
    return Route(make, frontlive_sol.mint_of, frontlive_sol.count, frontlive_sol.fetch)


class Live:
    """The server's live fetches, by network (Solana's only when switched on): one fetch or refresh at a time in a
    thread; the newest launches through `lister` (a client capped at a listing's requests), when given."""

    def __init__(self, folder: Path, routes: dict[str, Route], clock: Clock,
                 lister: frontlive_list.Make | None = None) -> None:
        self.folder, self.routes, self.clock, self.lister = folder, routes, clock, lister
        self.lock = threading.Lock()
        self.status: dict = {"state": "idle"}
        self.thread: threading.Thread | None = None

    def count(self, network: str, token: str) -> dict:
        route = self.routes[network]
        client, guard = route.make()
        return route.count(client, guard, self.folder, token, self.clock)

    def count_create(self, network: str, tx: str) -> dict:
        """The count of a listed launch named by its create transaction: its receipt gives the token (one request of
        the count's)."""
        route = self.routes[network]
        client, guard = route.make()
        return route.count(client, guard, self.folder, frontlive_list.token_of_create(client, tx), self.clock)

    def refresh_count(self, network: str, token: str) -> dict:
        route = self.routes[network]
        client, guard = route.make()
        return route.refresh_count(client, guard, self.folder, token, self.clock)

    def newest(self) -> dict:
        if self.lister is None:
            raise frontlive.LiveError("no listing on this server")
        return frontlive_list.newest(self.lister, self.folder, self.clock)

    def start(self, network: str, token: str, prefix: bool, refresh: bool = False) -> dict:
        """Starts the fetch (or the refresh) in a thread; LiveError when one is running or the token is not an
        address."""
        token = self.routes[network].token(token)
        with self.lock:
            if self.status["state"] == "running":
                raise frontlive.LiveError("a live fetch is running; one at a time")
            self.status = {"state": "running", "network": network, "token": token, "prefix": prefix, "step": "count",
                           "refresh": refresh}
            self.thread = threading.Thread(target=self.run, args=(network, token, prefix, refresh), daemon=True)
            self.thread.start()
            return dict(self.status)

    def note(self, update: dict) -> None:
        with self.lock:
            self.status = {**self.status, **update}

    def run(self, network: str, token: str, prefix: bool, refresh: bool = False) -> None:
        """The fetch or refresh; its end in `status` (done, refused, stopped with the checkpoint kept, or failed)."""
        try:
            route = self.routes[network]
            client, guard = route.make()
            found = (route.refresh if refresh else route.fetch)(client, guard, self.folder, token, self.clock, prefix,
                                                                 self.note)
            self.note({"state": "done", "record": found})
        except frontlive.LiveError as error:
            self.note({"state": "refused", "error": str(error)})
        except avaxclient.FetchError as error:
            self.note({"state": "stopped", "error": f"{error}; the checkpoint is kept: fetch again to resume"})
        except Exception as error:  # noqa: BLE001 (a thread's end must reach the page, whatever it is)
            self.note({"state": "failed", "error": f"{type(error).__name__}: {error}"})

    def read(self) -> dict:
        with self.lock:
            return dict(self.status)


class BadMoment(ValueError):
    """An `as_of` that is not a Unix second."""


def moment(text: str) -> int | None:
    """`as_of` as a Unix second, None when empty; BadMoment when it is not one."""
    if text and not text.lstrip("-").isdigit():
        raise BadMoment(f"as_of {text!r} is not a Unix time in seconds")
    return int(text) if text else None


def answer(data: Path, path: str, query: dict[str, list[str]], live: Live | None = None,
           solana: bool = False) -> tuple[int, object]:
    """(status, JSON body) of one GET. Without `solana` (the server's --solana) the page offers Avalanche alone, in
    AVAX: Solana is not listed and its answers are refused."""
    def one(name: str) -> str:
        return (query.get(name) or [""])[0]
    if not solana and one("network") == "solana":
        return 404, {"error": SOLANA_HIDDEN}
    try:
        if path == "/api/networks":
            return 200, [{"key": n.key, "name": n.name, "quote": n.quote, "route": n.route, "usd": solana}
                         for n in frontend.NETWORKS if solana or n.key != "solana"]
        if path == "/api/launches":
            return 200, frontend.listing(data, one("network"))
        if path == "/api/view":
            return 200, frontend.view(data, one("network"), one("token"), moment(one("as_of")))
        if path == "/api/heatmap":
            return 200, frontheat.heatmap(data, one("network"), one("token"), moment(one("as_of")), one("units") == "usd")
        if path == "/api/record":
            key = frontend.network(one("network")).key
            return 200, frontrecord.record(ROOT, key, one("token"), moment(one("as_of")))
        if path == "/api/names":
            key = frontend.network(one("network")).key
            return 200, frontnames.lookup(data, key, one("name"), frontlive.live_names(data, key))
        if path == "/api/fetch-status":
            return 200, live.read() if live is not None else {"state": "idle"}
    except BadMoment as error:
        return 400, {"error": str(error)}
    except frontend.NotOnDisk as error:
        return 404, {"error": str(error), "not_on_disk": True}
    except frontend.ViewError as error:
        return 404, {"error": str(error)}
    return 404, {"error": f"no such path {path}"}


def post(live: Live, path: str, body: dict) -> tuple[int, object]:
    """(status, JSON body) of one POST whose Origin was checked."""
    if path not in POSTS:
        return 404, {"error": f"no such path {path}"}
    try:
        net = frontend.network(str(body.get("network", "")))
    except frontend.ViewError as error:
        return 404, {"error": str(error)}
    if net.key not in live.routes:
        return 409, {"error": frontlive.SOLANA_OFF if net.key == "solana" else f"no live fetch for {net.name}"}
    if path in AVALANCHE_ONLY and live.routes[net.key].refresh is None:
        return 409, {"error": f"the newest launches and a refresh are Avalanche's only, not {net.name}'s"}
    token = str(body.get("token", ""))
    try:
        if path == "/api/newest":
            return 200, live.newest()
        if path == "/api/count" and not token and body.get("create") and live.routes[net.key].refresh is not None:
            return 200, live.count_create(net.key, str(body["create"]))
        if path == "/api/count":
            return 200, live.count(net.key, token)
        if path == "/api/refresh-count":
            return 200, live.refresh_count(net.key, token)
        return 202, live.start(net.key, token, body.get("prefix") is True, path == "/api/refresh")
    except frontlive.LiveError as error:
        return 400, {"error": str(error)}
    except avaxclient.FetchError as error:
        return 502, {"error": f"{error}; count again to resume"}


def handler(data: Path, live: Live, solana: bool = False) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (the library's name)
            url = urlparse(self.path)
            if url.path in ("/", "/index.html"):
                self.send(200, "text/html; charset=utf-8", PAGE.read_bytes())
                return
            status, body = answer(data, url.path, parse_qs(url.query), live, solana)
            self.send(status, "application/json", json.dumps(body).encode())

        def do_POST(self) -> None:  # noqa: N802
            own = f"http://{HOST}:{self.server.server_address[1]}"
            if self.headers.get("Origin") != own:
                self.reply(403, {"error": f"refused: a live fetch is asked from this page only ({own})"})
                return
            size = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(size)) if 0 < size <= BODY_MAX else None
            except ValueError:
                body = None
            if not isinstance(body, dict):
                self.reply(400, {"error": f"a JSON object of at most {BODY_MAX} bytes is wanted"})
                return
            self.reply(*post(live, urlparse(self.path).path, body))

        def reply(self, status: int, body: object) -> None:
            self.send(status, "application/json", json.dumps(body).encode())

        def send(self, status: int, kind: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
            return  # a request is not logged; an error still is
    return Handler


def real_live(data: Path, locks: Path, sol_locks: Path, live_solana: bool = False) -> Live:
    """Live fetches through urllib, wall time, R-056's shared limiters in `locks` and the live ones in <data>/live;
    Solana's through the Limiter in `sol_locks`, only when `live_solana`."""
    folder = data / frontlive.FOLDER

    def make() -> tuple[avaxclient.Client, frontlive.Guard]:
        shared = {"rpc": avaxclient.Limiter(locks, "rpc", time.time, time.sleep),
                  "data": avaxclient.Limiter(locks, "data", time.time, time.sleep, avaxclient.DAILY_CAP)}
        return frontlive.make_client(quote_usd.transport, shared, folder, time.time, time.sleep)

    def make_solana() -> tuple[avaxclient.Client, frontlive.Guard]:
        return frontlive_sol.make_client(quote_usd.transport, sol_locks, folder, time.time, time.sleep)
    def lister(cap: int) -> tuple[avaxclient.Client, frontlive.Guard]:
        shared = {"data": avaxclient.Limiter(locks, "data", time.time, time.sleep, avaxclient.DAILY_CAP)}
        return frontlive.make_client(frontlive_list.Capped(quote_usd.transport, cap), shared, folder, time.time,
                                     time.sleep)
    routes = {"avalanche": avalanche(make)} | ({"solana": solana(make_solana)} if live_solana else {})
    return Live(folder, routes, time.time, lister)


def lock_folder(given: Path | None, fixed: Path, data: Path) -> Path:
    """`--locks` or `--sol-locks` as given; else the fetch scripts' folder `fixed` when it exists (one limiter shared
    with them, R-056), else the folder of that name under the data folder (Windows, or a machine without them)."""
    if given is not None:
        return given
    return fixed if fixed.is_dir() else data / fixed.name


def inside_repository(root: Path, data: Path) -> bool:
    """Whether `data` is root or under it while root is the repository (a mark of REPOSITORY_MARKS there). The exported
    viewer (`scripts/checks/viewerexport.py`) has none, so its own `data/` folder is allowed: it is not the repository."""
    repository = any((root / mark).exists() for mark in REPOSITORY_MARKS)
    return repository and (data == root or root in data.parents)


def text_problem(system: str, encoding: str) -> str | None:
    """Why the server will not start on Windows (`system` "nt") when text is read as `encoding`, not UTF-8; else None."""
    if system != "nt" or codecs.lookup(encoding).name == "utf-8":
        return None
    return (f"refused: this Python reads text as {encoding}, and the repository's documents and the names are UTF-8; "
            "start it in UTF-8 mode: .venv\\Scripts\\python -X utf8 scripts\\frontend.py --data <folder>")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--locks", type=Path, default=None, help=f"default {avax_quote.LOCKS} if it exists, else <data>/avax")
    parser.add_argument("--sol-locks", type=Path, default=None,
                        help=f"default {frontlive_sol.LOCKS} if it exists, else <data>/sol")
    parser.add_argument("--live-solana", action="store_true",
                        help="Solana's live fetch on (off by default; R-059: SOL/USD whole and the check identical first)")
    parser.add_argument("--solana", action="store_true",
                        help="show Solana's frames and USD units as before (default: Avalanche alone, in AVAX)")
    args = parser.parse_args(argv)
    problem = text_problem(os.name, locale.getpreferredencoding(False))
    if problem:
        print(problem, file=sys.stderr)
        return 2
    data = args.data.resolve()
    if inside_repository(ROOT, data):
        print(f"refused: {data} is inside the repository; chain data never enters it", file=sys.stderr)
        return 2
    locks = lock_folder(args.locks, avax_quote.LOCKS, data)
    sol_locks = lock_folder(args.sol_locks, frontlive_sol.LOCKS, data)
    live = real_live(data, locks, sol_locks, args.live_solana)
    server = ThreadingHTTPServer((HOST, args.port), handler(data, live, args.solana or args.live_solana))
    print(f"serving http://{HOST}:{server.server_address[1]}/ over {data}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
