"""The front end (R-059): a page on this machine only, over the frames on disk.

    .venv/bin/python scripts/frontend.py --data /home/user/nr-data [--port 8765]

Serves `scripts/frontend/index.html` and three JSON answers, `/api/networks`, `/api/launches?network=` and
`/api/view?network=&token=&as_of=` (`scripts/checks/frontend.py`). Binds 127.0.0.1; refuses a data folder inside the
repository (chain data never enters it); fetches nothing and writes nothing."""
from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.checks import frontend  # noqa: E402

PAGE = Path(__file__).with_name("frontend") / "index.html"
HOST = "127.0.0.1"


def answer(data: Path, path: str, query: dict[str, list[str]]) -> tuple[int, object]:
    """(status, JSON body) of one API request."""
    def one(name: str) -> str:
        return (query.get(name) or [""])[0]
    try:
        if path == "/api/networks":
            return 200, [{"key": n.key, "name": n.name, "quote": n.quote, "route": n.route} for n in frontend.NETWORKS]
        if path == "/api/launches":
            return 200, frontend.listing(data, one("network"))
        if path == "/api/view":
            as_of = one("as_of")
            if as_of and not as_of.lstrip("-").isdigit():
                return 400, {"error": f"as_of {as_of!r} is not a Unix time in seconds"}
            return 200, frontend.view(data, one("network"), one("token"), int(as_of) if as_of else None)
    except frontend.ViewError as error:
        return 404, {"error": str(error)}
    return 404, {"error": f"no such path {path}"}


def handler(data: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (the library's name)
            url = urlparse(self.path)
            if url.path in ("/", "/index.html"):
                self.send(200, "text/html; charset=utf-8", PAGE.read_bytes())
                return
            status, body = answer(data, url.path, parse_qs(url.query))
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


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    data = args.data.resolve()
    if data == ROOT or ROOT in data.parents:
        print(f"refused: {data} is inside the repository; chain data never enters it", file=sys.stderr)
        return 2
    server = ThreadingHTTPServer((HOST, args.port), handler(data))
    print(f"serving http://{HOST}:{args.port}/ over {data}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
