#!/usr/bin/env python3
"""Tiny local helper for director_tracker.html.

Run it from the folder that holds director_tracker.html:
    python3 serve.py          (on Windows:  python serve.py)

It serves the tracker at http://localhost:8765/ and keeps goal.json in this
same folder up to date as you type. Only this computer can reach it, it serves
just the tracker page and goal.json, and it writes nothing else.
Stop it with Ctrl+C.
"""
import json
import os
import shutil
import sys
import tempfile
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = "director_tracker.html"
DATA = "goal.json"
PORT = int(os.environ.get("PORT", "8765"))
MAX_BYTES = 5 * 1024 * 1024
ALLOWED_GET = {"/" + PAGE, "/" + DATA}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=HERE, **kwargs)

    def end_headers(self):
        self.send_header("X-Goal-Server", "1")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _host_ok(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in ("localhost", "127.0.0.1")

    def _route(self):
        path = self.path.split("?", 1)[0]
        return "/" + PAGE if path in ("", "/") else path

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        self.path = self._route()
        if self.path not in ALLOWED_GET:
            return self.send_error(404)
        super().do_GET()

    def do_HEAD(self):
        if not self._host_ok():
            return self.send_error(403)
        self.path = self._route()
        if self.path not in ALLOWED_GET:
            return self.send_error(404)
        super().do_HEAD()

    def do_PUT(self):
        if not self._host_ok() or self._route() != "/" + DATA:
            return self.send_error(403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > MAX_BYTES:
            return self.send_error(413)
        body = self.rfile.read(n)
        try:
            obj = json.loads(body)
        except ValueError:
            return self.send_error(400, "not JSON")
        if not isinstance(obj, dict) or not isinstance(obj.get("days"), dict):
            return self.send_error(400, "not tracker data")
        target = os.path.join(HERE, DATA)
        if os.path.exists(target):
            shutil.copyfile(target, os.path.join(HERE, "goal.prev.json"))  # one step of undo
        fd, tmp = tempfile.mkstemp(dir=HERE, prefix=".goal-", suffix=".tmp")
        with os.fdopen(fd, "wb") as f:
            f.write(body)
        os.replace(tmp, target)
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


def main():
    if not os.path.exists(os.path.join(HERE, PAGE)):
        sys.exit(f"Put serve.py in the same folder as {PAGE} and run it again.")
    server = None
    for port in range(PORT, PORT + 10):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        sys.exit("No free port between %d and %d." % (PORT, PORT + 9))
    url = "http://localhost:%d/" % server.server_address[1]
    print("Tracker running at", url)
    print("Saving to", os.path.join(HERE, DATA))
    print("Keep this window open while you use the tracker. Ctrl+C to stop.")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
