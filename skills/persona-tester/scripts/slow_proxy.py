#!/usr/bin/env python3
"""slow_proxy.py - hold back the answer to every save, so a tester has time to leave the screen.

    slow_proxy.py --to https://test-api.example.com [--port 8899] [--delay 8]
                  [--methods POST,PUT,PATCH,DELETE] [--match REGEX] [--log FILE]

Point a TEST build of the app at the proxy instead of its server:
    iOS Simulator     http://localhost:8899
    Android emulator  http://10.0.2.2:8899

A save is passed on at once and only its answer is held, which is what a slow server looks like to the
app. Everything else (loading lists, images) goes straight through. No certificates are needed, because the
app talks plain HTTP to this computer and the proxy talks HTTPS to the server.

One line per held request says when it was held, answered, or that the app hung up first. Those times are
the proof that a save was still running. Headers, bodies and query strings are never logged.

Use a test backend: saves really happen. It listens on this computer only. WebSockets are not supported.
Standard library only. Stop it with Ctrl-C.
"""
import argparse
import datetime
import http.client
import re
import select
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "proxy-connection",
              "te", "trailer", "transfer-encoding", "upgrade"}
UPSTREAM_TIMEOUT = 60


def die(msg):
    print("Error: " + msg, file=sys.stderr)
    sys.exit(1)


def clock():
    return datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]


def read_chunked(f):
    """The body of a request sent in chunks (Dart and OkHttp do this when they do not know the length)."""
    body = b""
    while True:
        size = int(f.readline().split(b";")[0].strip() or b"0", 16)
        if size == 0:
            while f.readline().strip():      # trailers, up to the empty line
                pass
            return body
        body += f.read(size)
        f.readline()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):            # the default log prints query strings
        pass

    def hold(self, seconds):
        """Wait. False if the app closed the connection meanwhile."""
        end = time.monotonic() + seconds
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return True
            ready, _, _ = select.select([self.connection], [], [], left)
            if ready:
                try:
                    if self.connection.recv(1, socket.MSG_PEEK) == b"":
                        return False
                except OSError:
                    return False
                time.sleep(min(left, 0.1))   # the app sent its next request early: keep holding

    def answer(self, status, headers, body):
        self.send_response_only(status)
        for k, v in headers:
            if k.lower() not in HOP_BY_HOP and k.lower() != "content-length":
                self.send_header(k, v)
        if status >= 200 and status not in (204, 304):
            length = next((v for k, v in headers if k.lower() == "content-length"), None)
            self.send_header("Content-Length", length if self.command == "HEAD" and length else str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_request(self):
        cfg = self.server.cfg
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            body = read_chunked(self.rfile)
        else:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        plain = [("Content-Type", "text/plain")]
        if self.headers.get("Upgrade", "").lower() == "websocket":
            return self.answer(501, plain, b"slow_proxy: WebSockets are not supported\n")
        path = urlsplit(self.path).path
        held = self.command in cfg.methods and (cfg.match is None or cfg.match.search(path))
        name = "%s %s" % (self.command, path)
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in HOP_BY_HOP and k.lower() not in ("host", "content-length")}
        if body or self.command in ("POST", "PUT", "PATCH"):
            headers["Content-Length"] = str(len(body))
        kind = http.client.HTTPSConnection if cfg.to.scheme == "https" else http.client.HTTPConnection
        up = kind(cfg.to.hostname, cfg.to.port, timeout=UPSTREAM_TIMEOUT)
        try:
            up.request(self.command, cfg.to.path.rstrip("/") + self.path, body=body or None, headers=headers)
            r = up.getresponse()
            status, answer_headers, answer_body = r.status, r.getheaders(), r.read()
        except (OSError, http.client.HTTPException) as e:
            cfg.say("FAILED    %s: the server did not answer (%s)" % (name, type(e).__name__))
            return self.answer(502, plain, b"slow_proxy: the server did not answer\n")
        finally:
            up.close()
        if held:
            cfg.say("HELD      %s: server said %d, app waits %g s" % (name, status, cfg.delay))
            if not self.hold(cfg.delay):
                cfg.say("HUNG UP   %s: the app stopped waiting" % name)
                self.close_connection = True
                return None
        try:
            self.answer(status, answer_headers, answer_body)
        except OSError:
            self.close_connection = True
            return None
        if held:
            cfg.say("ANSWERED  %s: %d" % (name, status))
        return None

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = handle_request


class Config:
    def __init__(self, to, delay=8.0, methods="POST,PUT,PATCH,DELETE", match=None, log=None):
        self.to = urlsplit(to)
        if self.to.scheme not in ("http", "https") or not self.to.hostname:
            die("--to must be a full address such as https://test-api.example.com")
        if not 0 <= delay <= 120:
            die("--delay must be between 0 and 120 seconds")
        self.delay = delay
        self.methods = {m.strip().upper() for m in methods.split(",") if m.strip()}
        try:
            self.match = re.compile(match) if match else None
        except re.error as e:
            die("--match is not a valid regular expression: %s" % e)
        self.log, self.lock = log, threading.Lock()

    def say(self, text):
        line = "%s  %s" % (clock(), text)
        with self.lock:
            print(line, flush=True)
            if self.log:
                with open(self.log, "a") as f:
                    f.write(line + "\n")


def make_server(cfg, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)     # this computer only
    server.cfg = cfg
    return server


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--to", required=True, help="the app's TEST server")
    ap.add_argument("--port", type=int, default=8899)
    ap.add_argument("--delay", type=float, default=8.0, help="seconds to hold each answer (default 8)")
    ap.add_argument("--methods", default="POST,PUT,PATCH,DELETE")
    ap.add_argument("--match", help="hold only paths that match this, e.g. '/notes' (leaves sign-in fast)")
    ap.add_argument("--log", help="also append the lines to this file")
    a = ap.parse_args()
    cfg = Config(a.to, a.delay, a.methods, a.match, a.log)
    try:
        server = make_server(cfg, a.port)
    except OSError as e:
        die("cannot listen on port %d: %s" % (a.port, e.strerror))
    cfg.say("READY     iOS http://localhost:%d  Android http://10.0.2.2:%d  -> %s://%s"
            % (a.port, a.port, cfg.to.scheme, cfg.to.netloc.rpartition("@")[2]))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
