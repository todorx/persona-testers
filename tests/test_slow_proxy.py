import contextlib
import http.client
import importlib.util
import io
import os
import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "slow_proxy", os.path.join(ROOT, "skills", "persona-tester", "scripts", "slow_proxy.py"))
slow_proxy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(slow_proxy)


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def any(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.seen.append((time.monotonic(), self.command, self.path, dict(self.headers), body))
        if self.path == "/empty":
            self.send_response(204)
            self.end_headers()
            return
        self.send_response(201 if self.command == "POST" else 200)
        self.send_header("Set-Cookie", "a=1")
        self.send_header("Set-Cookie", "b=2")
        self.send_header("Content-Length", "2")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b"ok")

    do_GET = do_HEAD = do_POST = do_DELETE = any


class SlowProxy(unittest.TestCase):
    DELAY = 0.4

    def start(self, server):
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def setUp(self):
        self.up = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        self.up.seen = []
        self.up_port = self.start(self.up)
        self.port = self.proxy()

    def proxy(self, base="", **kw):
        self.lines = []
        cfg = slow_proxy.Config("http://127.0.0.1:%d%s" % (self.up_port, base), delay=self.DELAY, **kw)
        cfg.say = self.lines.append
        return self.start(slow_proxy.make_server(cfg, 0))

    def ask(self, method, path, port=None, **kw):
        c = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=5)
        self.addCleanup(c.close)
        t = time.monotonic()
        c.request(method, path, **kw)
        r = c.getresponse()
        return r, r.read(), time.monotonic() - t

    def test_a_save_reaches_the_server_at_once_and_only_the_answer_waits(self):
        start = time.monotonic()
        r, body, took = self.ask("POST", "/notes?token=secret", body=b"hello", headers={"Authorization": "Bearer x"})
        self.assertEqual((r.status, body), (201, b"ok"))
        self.assertGreaterEqual(took, self.DELAY)
        when, _, path, headers, sent = self.up.seen[0]
        self.assertLess(when - start, self.DELAY)
        self.assertEqual((path, sent, headers["Authorization"]), ("/notes?token=secret", b"hello", "Bearer x"))
        self.assertEqual(headers["Host"], "127.0.0.1:%d" % self.up_port)
        self.assertEqual(r.headers.get_all("Set-Cookie"), ["a=1", "b=2"])
        self.assertEqual([line.split()[0] for line in self.lines], ["HELD", "ANSWERED"])
        self.assertNotIn("secret", " ".join(self.lines))

    def test_loading_is_not_slowed(self):
        _, body, took = self.ask("GET", "/notes")
        self.assertEqual(body, b"ok")
        self.assertLess(took, self.DELAY)
        self.assertEqual(self.lines, [])

    def test_match_leaves_other_saves_fast(self):
        port = self.proxy(match="/notes")
        self.assertLess(self.ask("POST", "/login", port)[2], self.DELAY)
        self.assertGreaterEqual(self.ask("POST", "/notes", port)[2], self.DELAY)

    def test_a_base_path_is_kept(self):
        self.ask("GET", "/notes", self.proxy(base="/v1/"))
        self.assertEqual(self.up.seen[0][2], "/v1/notes")

    def test_chunked_bodies_arrive_whole(self):
        self.ask("POST", "/notes", body=iter([b"hel", b"lo"]), headers={"Transfer-Encoding": "chunked"},
                 encode_chunked=True)
        self.assertEqual(self.up.seen[0][4], b"hello")

    def test_answers_without_a_body(self):
        self.assertEqual(self.ask("HEAD", "/notes")[1], b"")
        r, body, _ = self.ask("DELETE", "/empty")
        self.assertEqual((r.status, body, r.headers["Content-Length"]), (204, b"", None))

    def test_an_app_that_stops_waiting_is_noticed(self):
        s = socket.create_connection(("127.0.0.1", self.port))
        s.sendall(b"POST /notes HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\n\r\n")
        time.sleep(self.DELAY / 4)
        s.close()
        time.sleep(self.DELAY)
        self.assertEqual([line.split()[0] for line in self.lines], ["HELD", "HUNG"])

    def test_a_dead_server_is_a_clear_502(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            dead = s.getsockname()[1]
        cfg = slow_proxy.Config("http://127.0.0.1:%d" % dead)
        cfg.say = self.lines.append
        r, body, _ = self.ask("POST", "/notes", self.start(slow_proxy.make_server(cfg, 0)))
        self.assertEqual(r.status, 502)
        self.assertIn(b"slow_proxy", body)

    def test_it_listens_on_this_computer_only_and_checks_its_options(self):
        server = slow_proxy.make_server(slow_proxy.Config("http://x"), 0)
        self.addCleanup(server.server_close)
        self.assertEqual(server.server_address[0], "127.0.0.1")
        for args in ({"to": "example.com"}, {"to": "http://x", "delay": -1}, {"to": "http://x", "match": "("}):
            with self.subTest(args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                slow_proxy.Config(**args)


if __name__ == "__main__":
    unittest.main()
