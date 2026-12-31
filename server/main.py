#!/usr/bin/env python3
"""Progress map for Elden Ring, fed by the save file. Python's own library only.

    python3 server/main.py --saves <folder> [--state <folder>] [--port 8099] [--lan]

The save is only ever opened for reading, and nothing here looks at the running game. The one
place that is written to is the --state folder.
"""
import argparse
import json
import os
import queue
import shutil
import signal
import socket
import socketserver
import sys
import threading
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

from access import SECURITY_HEADERS, Access
from save import load_flag_table
from saves import ACCOUNT
from tracker import ROOT, Memory, Refused, Tracker, World, encode

WEB = os.path.join(ROOT, "web")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp"}
PICTURES = (".png", ".webp")
LARGEST_BODY = 65536
STILL_THERE = 20                    # seconds between signs of life to a page
PASSED_SOCKET = 3                   # where systemd puts it


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    request_queue_size = 64
    allow_reuse_address = os.name != "nt"       # on Windows it would let a second one share the port

    def __init__(self, tracker, access, address=None):
        super().__init__(address, Handler, bind_and_activate=False)
        self.tracker, self.access = tracker, access
        if address:
            self.server_bind()
            self.server_activate()
        else:
            self.socket.close()
            self.socket = socket.socket(fileno=PASSED_SOCKET)
            self.server_address = self.socket.getsockname()

    def handle_error(self, request, client_address):
        problem = sys.exc_info()[1]
        if not isinstance(problem, OSError):    # those are only pages being closed
            print(f"[http] {type(problem).__name__}: {problem}")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    disable_nagle_algorithm = True

    def version_string(self):
        return "er-tracker"

    def log_message(self, *_args):
        pass

    def end_headers(self):
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        super().end_headers()

    # -- answers ------------------------------------------------------------------------------

    def head(self, status, content_type, length, **more):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        for name, value in more.items():
            self.send_header(name.replace("_", "-"), value)
        if status >= 400:
            self.send_header("Connection", "close")         # what was sent along may be unread
        self.end_headers()

    def answer(self, body, content_type="application/json; charset=utf-8", status=200, **more):
        self.head(status, content_type, len(body), **more)
        if self.command != "HEAD":
            self.wfile.write(body)

    def say(self, status, text, **more):
        self.answer(text.encode(), "text/plain; charset=utf-8", status, **more)

    # -- requests -----------------------------------------------------------------------------

    def do_GET(self):
        path = self.admitted()
        if path is None:
            return
        tracker, world, access = self.server.tracker, self.server.tracker.world, self.server.access
        if path == "/api/events":
            self.stream()
        elif path == "/api/markers":
            self.answer(world.markers_json)
        elif path == "/api/texts":
            self.answer(world.texts_json)
        elif path == "/api/saves":
            self.answer(encode(tracker.saves()))
        elif path == "/api/key":            # for the QR code, so only for this PC
            if access.is_local(self.client_address[0]):
                self.answer(encode({"key": access.key}))
            else:
                self.say(403, "only on the PC itself")
        else:
            self.file(path)

    do_HEAD = do_GET

    def do_POST(self):
        path = self.admitted()
        if path is None:
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 0 < length <= LARGEST_BODY:
                raise ValueError
            wish = json.loads(self.rfile.read(length))
            if path == "/api/check":
                self.server.tracker.check(str(wish["id"]), bool(wish["on"]))
            elif path == "/api/saves":
                slot = wish.get("slot")
                self.server.tracker.pick(wish["id"], slot if isinstance(slot, int) else None)
            else:
                return self.say(404, "not found")
        except Refused as problem:
            return self.answer(encode({"error": str(problem)}), status=400)
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.say(400, "bad request")
        self.answer(b"{}")

    def admitted(self):
        """-> the path asked for, or None when the answer has already been given"""
        access = self.server.access
        try:
            url = urlsplit(self.path)
            path = unquote(url.path, errors="strict")
        except ValueError:
            path = "\0"
        refusal = (400, "bad request") if "\0" in path else access.refusal(self.command, self.headers)
        if refusal:
            return self.say(*refusal)
        key = parse_qs(url.query, keep_blank_values=True).get("key")
        if key:
            if not access.is_key(key[0]):
                return self.say(401, "wrong key")
            # Sent on to the plain address, so the key does not stay in the history.
            return self.say(302, "", Location="/", Set_Cookie=access.sign_in_cookie())
        if access.is_local(self.client_address[0]) or access.signed_in(self.headers.get("Cookie")):
            return path
        return self.say(401, "Open the link with the access key once on this device.")

    def file(self, path):
        full = os.path.normpath(os.path.join(WEB, path.lstrip("/") or "index.html"))
        if not full.startswith(WEB + os.sep):
            return self.say(403, "forbidden")
        try:
            f = open(full, "rb")
        except OSError:                     # a folder is one, too
            return self.say(404, "not found")
        with f:
            kind = os.path.splitext(full)[1].lower()
            self.head(200, TYPES.get(kind, "application/octet-stream"), os.fstat(f.fileno()).st_size,
                      Cache_Control="public, max-age=86400" if kind in PICTURES else "no-cache")
            if self.command != "HEAD":
                shutil.copyfileobj(f, self.wfile)

    def stream(self):
        """Keeps the connection and passes on every message (Server-Sent Events)."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command == "HEAD":
            return
        page = self.server.tracker.join()
        try:
            while True:
                try:
                    message = page.get(timeout=STILL_THERE)
                except queue.Empty:
                    message = b": still there\n\n"
                if message is None:
                    return
                self.wfile.write(message)
        finally:
            self.server.tracker.leave(page)


def own_address():
    """This PC's address in the local network. Connecting a UDP socket sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return None


def folder_of(save):
    """Where to look for more when a file is given: above the Steam id, if there is one."""
    folder = os.path.dirname(os.path.abspath(save))
    return os.path.dirname(folder) if ACCOUNT.fullmatch(os.path.basename(folder)) else folder


def options():
    p = argparse.ArgumentParser(description="Progress map for Elden Ring, fed by the save file.")
    p.add_argument("--saves", metavar="FOLDER", help="folder with the save files (default: %%APPDATA%%/EldenRing)")
    p.add_argument("--save", metavar="FILE", help="open this save first")
    p.add_argument("--port", type=int, default=8099)
    p.add_argument("--lan", action="store_true", help="also for other devices in the local network")
    p.add_argument("--state", metavar="FOLDER", default=os.path.join(ROOT, "state"), help="for check marks and the access key")
    p.add_argument("--data", metavar="FOLDER", default=os.path.join(ROOT, "data"), help="the extracted map data")
    p.add_argument("--poll", metavar="SECONDS", type=float, default=1, help="how often to look at the save")
    a = p.parse_args()
    a.saves = os.path.abspath(a.saves or (folder_of(a.save) if a.save else os.path.join(os.environ.get("APPDATA", ""), "EldenRing")))
    a.save = a.save and os.path.abspath(a.save)
    return a


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(line_buffering=True, errors="replace")
    a = options()
    # As the first process of a container, nothing else would react to these.
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: sys.exit(0))

    world = World(a.data)
    if not world.markers:
        print("No map data yet: run ./er-tracker extract")
    tracker = Tracker(world, Memory(a.state), load_flag_table(os.path.join(ROOT, "data", "eventflag_bst.txt")), a.saves)
    if not tracker.open_first(a.save):
        sys.exit(f"No readable Elden Ring save in {a.saves}")
    access = Access(a.state)
    passed = os.environ.get("LISTEN_FDS", "0") != "0"
    try:
        server = Server(tracker, access, None if passed else ("0.0.0.0" if a.lan else "127.0.0.1", a.port))
    except OSError as problem:
        sys.exit(f"Cannot listen on port {a.port}: {problem.strerror}")

    print(f"{len(world.markers)} markers, {len(world.flags)} of them followed in the save; {len(world.dungeons)} caves and catacombs"
          + (f"; without an entrance: {' '.join(world.no_entrance)}" if world.no_entrance else ""))
    print(f"{tracker.path}: {tracker.summary()}")
    if not passed:
        print(f"Open http://localhost:{a.port}")
        if a.lan and (address := own_address()):
            print(f"Other devices: http://{address}:{a.port}/?key={access.key}")
    threading.Thread(target=tracker.watch, args=(a.poll,), daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
