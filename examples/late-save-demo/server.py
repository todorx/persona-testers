#!/usr/bin/env python3
"""The demo's notes server: GET /notes, POST /notes. In memory, this computer only. server.py [port]"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NOTES = ["Buy milk", "Call the bank"]


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.reply(200, NOTES)

    def do_POST(self):
        NOTES.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["text"])
        self.reply(201, NOTES)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8898), Handler).serve_forever()
