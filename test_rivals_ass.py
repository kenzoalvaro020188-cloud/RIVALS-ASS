"""Tes otomatis (hanya localhost): python -m unittest -v"""

import socket
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

import rivals_ass as r


def serve(status=200, delay=0.0, headers=None):
    hits = []

    class Handler(r.LocalHandler):
        def do_GET(self):
            hits.append((time.monotonic(), self.path))
            time.sleep(delay)
            try:
                self.send_response(status)
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.send_header("Content-Length", "0")
                self.end_headers()
            except OSError:
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/", hits


class RivalsTest(unittest.TestCase):
    def run_test(self, url, **kwargs):
        return r.StressTest(r.Target(url), r.Settings(**kwargs)).run()

    def server(self, **kwargs):
        server, url, hits = serve(**kwargs)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return url, hits

    def test_batas_ditolak(self):
        for bad in ({"requests": 51}, {"concurrency": 6}, {"rate": 2.1},
                    {"duration": 31}, {"rate": float("nan")}, {"requests": 0}):
            with self.assertRaises(ValueError, msg=str(bad)):
                r.Settings(**bad)

    def test_url_ditolak(self):
        for bad in ("ftp://x", "example.com", "http://user:pw@host/", "http://a b/"):
            with self.assertRaises(ValueError, msg=bad):
                r.Target(bad)

    def test_laju_dan_laporan(self):
        url, hits = self.server()
        s = self.run_test(url, requests=6, concurrency=5)
        self.assertEqual((s["total"], s["success"], len(hits)), (6, 6, 6))
        gaps = [b[0] - a[0] for a, b in zip(hits, hits[1:])]
        self.assertGreater(min(gaps), 0.45)
        self.assertLessEqual(s["rps"], 2.0)
        with tempfile.TemporaryDirectory() as folder:
            for path in r.export_reports(s, folder):
                self.assertGreater(path.stat().st_size, 100)

    def test_redirect_tidak_diikuti(self):
        url, hits = self.server(status=302, headers={"Location": "http://example.invalid/"})
        s = self.run_test(url, requests=2)
        self.assertEqual(len(hits), 2)
        self.assertIn("tidak diikuti", s["results"][0]["note"])

    def test_berhenti_saat_429(self):
        url, hits = self.server(status=429)
        self.run_test(url, requests=20, concurrency=1)
        self.assertEqual(len(hits), 1)

    def test_berhenti_saat_500(self):
        url, hits = self.server(status=500)
        self.run_test(url, requests=20, concurrency=1)
        self.assertEqual(len(hits), 3)

    def test_berhenti_saat_timeout(self):
        url, _ = self.server(delay=1.0)
        s = self.run_test(url, requests=20, concurrency=1, timeout=0.3)
        self.assertEqual((s["total"], s["failed"]), (2, 2))

    def test_koneksi_ditolak(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        s = self.run_test(f"http://127.0.0.1:{port}/", requests=20, concurrency=1)
        self.assertEqual(s["failed"], 3)

    def test_batas_durasi(self):
        url, _ = self.server(delay=5.0)
        started = time.monotonic()
        self.run_test(url, requests=50, concurrency=5, duration=2, timeout=10)
        self.assertLess(time.monotonic() - started, 3.0)


if __name__ == "__main__":
    unittest.main()
