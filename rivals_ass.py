#!/usr/bin/env python3
"""Rivals-ASS: controlled HTTP GET stress testing untuk server milik sendiri / berizin."""

import argparse
import html
import http.client
import ipaddress
import json
import math
import os
import random
import socket
import ssl
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

VERSION = "1.0.0"

# Batas keras. Tidak ada input pengguna yang boleh melewati nilai ini.
MAX_RPS = 2.0
MAX_CONCURRENCY = 5
MAX_DURATION = 3600.0
MAX_REQUESTS = 500
MAX_TIMEOUT = 100.0

# Aturan berhenti otomatis
STOP_CONSECUTIVE_FAILS = 3
STOP_CONSECUTIVE_TIMEOUTS = 2
STOP_MIN_SAMPLES = 6
STOP_FAIL_RATIO = 0.4

# Variasi User-Agent (bot/crawler dan browser umum) untuk simulasi trafik
# edukasi, mis. menguji bagaimana server/WAF membedakan bot vs browser biasa.
# Ini HANYA header identifikasi, bukan mekanisme serangan atau penyamaran IP.
BOT_USER_AGENTS = [
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; Bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    "DuckDuckBot/1.1; (+http://duckduckgo.com/duckduckbot.html)",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0 Mobile Safari/537.36",
]

BANNER = r"""
██████╗ ██╗██╗   ██╗ █████╗ ██╗     ███████╗
██╔══██╗██║██║   ██║██╔══██╗██║     ██╔════╝
██████╔╝██║██║   ██║███████║██║     ███████╗
██╔══██╗██║╚██╗ ██╔╝██╔══██║██║     ╚════██║
██║  ██║██║ ╚████╔╝ ██║  ██║███████╗███████║
╚═╝  ╚═╝╚═╝  ╚═══╝  ╚═╝  ╚═╝╚══════╝╚══════╝

"""


# ---------------------------------------------------------------- tampilan

class Color:
    RED = "\033[1;91m"
    GREEN = "\033[1;92m"
    PURPLE = "\033[38;5;141m"
    RESET = "\033[0m"
    enabled = True


def init_colors(disable=False):
    Color.enabled = not disable and "NO_COLOR" not in os.environ and sys.stdout.isatty()
    if Color.enabled and os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                Color.enabled = False
            elif not kernel32.SetConsoleMode(handle, mode.value | 0x0004):
                Color.enabled = False
        except (OSError, AttributeError):
            Color.enabled = False


def paint(text, color):
    return f"{color}{text}{Color.RESET}" if Color.enabled else text


def info(text=""):
    print(paint(text, Color.PURPLE), flush=True)


def ok(text):
    print(paint(text, Color.GREEN), flush=True)


def fail(text):
    print(paint(text, Color.RED), flush=True)


def clean(text, limit=200):
    """Buang karakter kontrol agar data dari server tidak bisa memanipulasi terminal."""
    return "".join(c for c in str(text) if c.isprintable())[:limit]


def banner():
    print(paint(BANNER, Color.RED))
    info(f"  Rivals-ASS DDoS LAB v{VERSION} — Controlled HTTP Testing Lab")
    info(f"  Batas keras: {MAX_RPS:g} req/detik | {MAX_CONCURRENCY} koneksi bersamaan | "
         f"{MAX_DURATION:g} detik | {MAX_REQUESTS} request | hanya GET")
    info("  Hanya untuk sistem milik Anda sendiri atau yang memberi izin tertulis.")
    info("  Tidak mendukung distributed flood, IP spoofing, atau serangan pelumpuh server.\n")


# ---------------------------------------------------------------- target

class Target:
    def __init__(self, url):
        url = url.strip()
        if not url or any(c.isspace() or not c.isprintable() for c in url):
            raise ValueError("URL kosong atau mengandung spasi/karakter kontrol.")
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise ValueError("URL harus diawali http:// atau https://")
        if not parts.hostname:
            raise ValueError("Hostname tidak ditemukan pada URL.")
        if parts.username or parts.password:
            raise ValueError("Kredensial di dalam URL tidak diizinkan.")
        self.url = url
        self.scheme = parts.scheme
        self.host = parts.hostname
        self.port = parts.port or (443 if parts.scheme == "https" else 80)
        path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
        if parts.query:
            path += "?" + quote(parts.query, safe="/%:@!$&'()*+,;=?-._~")
        self.path = path
        self.addresses = []

    def resolve(self):
        """Resolusi DNS sekali saja, sehingga alamat tujuan tidak berubah saat pengujian."""
        found = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)
        self.addresses = list(dict.fromkeys(item[4][0] for item in found))
        for address in self.addresses:
            ip = ipaddress.ip_address(address.split("%")[0])
            if ip.is_multicast or ip.is_unspecified or str(ip) == "255.255.255.255":
                raise ValueError(f"Alamat tujuan tidak diizinkan: {address}")
        return self.addresses

    @property
    def is_loopback(self):
        return bool(self.addresses) and all(
            ipaddress.ip_address(a.split("%")[0]).is_loopback for a in self.addresses)


# ---------------------------------------------------------------- mesin uji

class Settings:
    def __init__(self, requests=10, concurrency=2, rate=2.0, duration=100.0, timeout=5.0,
                 vary_ua=False):
        checks = (
            ("requests", requests, 1, MAX_REQUESTS),
            ("concurrency", concurrency, 1, MAX_CONCURRENCY),
            ("rate", rate, 0.1, MAX_RPS),
            ("duration", duration, 1, MAX_DURATION),
            ("timeout", timeout, 0.1, MAX_TIMEOUT),
        )
        for name, value, low, high in checks:
            if not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"{name} harus antara {low:g} dan {high:g} (diberikan: {value:g}).")
        self.requests = int(requests)
        self.concurrency = int(concurrency)
        self.rate = float(rate)
        self.duration = float(duration)
        self.timeout = float(timeout)
        self.vary_ua = bool(vary_ua)


class StressTest:
    def __init__(self, target, settings, on_result=None, on_start=None):
        self.target = target
        self.settings = settings
        self.on_result = on_result or (lambda r: None)
        self.on_start = on_start or (lambda n: None)
        self.results = []
        self.stop_reason = None
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.sent = 0
        self.consecutive_fails = 0
        self.consecutive_timeouts = 0
        self.bad_total = 0
        self.elapsed = 0.0

    def stop(self, reason):
        if not self.stop_event.is_set():
            self.stop_reason = reason
            self.stop_event.set()

    def _next_slot(self):
        """Pembatas laju global: satu-satunya jalan untuk mengirim request."""
        with self.lock:
            if self.stop_event.is_set() or self.sent >= self.settings.requests:
                return None
            slot = self.next_time
            if slot >= self.deadline:
                return None
            if self.stop_event.wait(max(0.0, slot - time.monotonic())):
                return None
            now = time.monotonic()
            if now >= self.deadline:
                return None
            self.next_time = now + 1.0 / self.settings.rate
            self.sent += 1
            self.on_start(self.sent)
            return self.sent

    def _connect(self, timeout):
        t = self.target
        if t.scheme == "https":
            conn = http.client.HTTPSConnection(
                t.host, t.port, timeout=timeout, context=ssl.create_default_context())
        else:
            conn = http.client.HTTPConnection(t.host, t.port, timeout=timeout)

        def pinned(address, timeout=None, source_address=None):
            error = OSError("tidak ada alamat tujuan")
            for ip in t.addresses:
                try:
                    return socket.create_connection((ip, address[1]), timeout, source_address)
                except OSError as exc:
                    error = exc
            raise error

        conn._create_connection = pinned
        return conn

    def _request(self, number):
        started = time.monotonic()
        limit = max(0.05, min(self.settings.timeout, self.deadline - started))
        user_agent = (random.choice(BOT_USER_AGENTS) if self.settings.vary_ua
                      else f"Rivals-ASS/{VERSION} (authorized testing)")
        result = {"number": number, "success": False, "status": None,
                  "time_ms": None, "error": None, "note": None, "user_agent": user_agent}
        conn = self._connect(limit)
        expired = threading.Event()

        def abort():
            expired.set()
            sock = conn.sock
            if sock:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

        watchdog = threading.Timer(limit, abort)
        watchdog.daemon = True
        watchdog.start()
        try:
            conn.request("GET", self.target.path, headers={
                "User-Agent": user_agent,
                "Connection": "close"})
            response = conn.getresponse()  # redirect tidak pernah diikuti
            result["success"] = True
            result["status"] = response.status
            if 300 <= response.status < 400:
                location = clean(response.getheader("Location", ""))
                result["note"] = f"redirect tidak diikuti -> {location}"
            response.close()
        except (TimeoutError, socket.timeout):
            result["error"] = "Connection Timeout"
        except ssl.SSLCertVerificationError:
            result["error"] = "Sertifikat TLS tidak valid"
        except ConnectionRefusedError:
            result["error"] = "Connection Refused"
        except (OSError, http.client.HTTPException, ValueError) as exc:
            result["error"] = ("Connection Timeout" if expired.is_set()
                               else clean(f"{type(exc).__name__}: {exc}"))
        finally:
            watchdog.cancel()
            conn.close()
        result["time_ms"] = round((time.monotonic() - started) * 1000, 1)
        return result

    def _record(self, result):
        with self.record_lock:
            self.results.append(result)
            self.on_result(result)
            status = result["status"]
            bad = not result["success"] or status >= 500 or status == 429
            self.consecutive_fails = self.consecutive_fails + 1 if bad else 0
            timed_out = result["error"] == "Connection Timeout"
            self.consecutive_timeouts = self.consecutive_timeouts + 1 if timed_out else 0
            self.bad_total += bad
            done = len(self.results)
            if status == 429:
                self.stop("Server membalas 429 Too Many Requests")
            elif self.consecutive_timeouts >= STOP_CONSECUTIVE_TIMEOUTS:
                self.stop(f"{STOP_CONSECUTIVE_TIMEOUTS} timeout berturut-turut")
            elif self.consecutive_fails >= STOP_CONSECUTIVE_FAILS:
                self.stop(f"{STOP_CONSECUTIVE_FAILS} kegagalan/error server berturut-turut")
            elif done >= STOP_MIN_SAMPLES and self.bad_total / done >= STOP_FAIL_RATIO:
                self.stop(f"Rasio kegagalan mencapai {self.bad_total}/{done}")

    def _worker(self):
        while True:
            number = self._next_slot()
            if number is None:
                return
            self._record(self._request(number))

    def run(self):
        if not self.target.addresses:
            self.target.resolve()
        self.record_lock = threading.Lock()
        start = time.monotonic()
        self.deadline = start + self.settings.duration
        self.next_time = start + 1.0 / self.settings.rate  # RPS rata-rata tidak pernah > rate
        workers = [threading.Thread(target=self._worker, daemon=True)
                   for _ in range(self.settings.concurrency)]
        for worker in workers:
            worker.start()
        try:
            while any(w.is_alive() for w in workers):
                if time.monotonic() > self.deadline + 1:
                    break
                time.sleep(0.05)
        except KeyboardInterrupt:
            self.stop("Dihentikan pengguna (Ctrl+C)")
            for worker in workers:
                worker.join(max(0.0, self.deadline - time.monotonic()) + 0.5)
        self.elapsed = time.monotonic() - start
        if not self.stop_reason:
            if self.sent >= self.settings.requests:
                self.stop_reason = "Semua request selesai"
            else:
                self.stop_reason = "Batas durasi tercapai"
        return self.summary()

    def summary(self):
        results = sorted(self.results, key=lambda r: r["number"])
        times = sorted(r["time_ms"] for r in results if r["success"])
        codes = {}
        for r in results:
            if r["status"] is not None:
                codes[str(r["status"])] = codes.get(str(r["status"]), 0) + 1
        p95 = times[math.ceil(0.95 * len(times)) - 1] if times else None
        return {
            "tool": "Rivals-ASS", "version": VERSION,
            "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
            "target": self.target.url, "resolved": self.target.addresses,
            "settings": vars(self.settings),
            "total": len(results),
            "success": sum(r["success"] for r in results),
            "failed": sum(not r["success"] for r in results),
            "status_codes": codes,
            "elapsed_s": round(self.elapsed, 2),
            "rps": round(len(results) / self.elapsed, 2) if self.elapsed else 0,
            "response_ms": {
                "min": times[0] if times else None,
                "avg": round(sum(times) / len(times), 1) if times else None,
                "p95": p95,
                "max": times[-1] if times else None},
            "stop_reason": self.stop_reason,
            "results": results,
        }


# ---------------------------------------------------------------- laporan

def export_reports(summary, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    stem = "rivals-ass_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    json_path = directory / f"{stem}.json"
    html_path = directory / f"{stem}.html"
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    def e(value):
        return html.escape("-" if value is None else str(value))

    rows = "".join(
        f"<tr><td>{r['number']}</td>"
        f"<td class='{'ok' if r['success'] else 'no'}'>{'BERHASIL' if r['success'] else 'GAGAL'}</td>"
        f"<td>{e(r['status'])}</td><td>{e(r['time_ms'])}</td>"
        f"<td>{e(r['error'] or r['note'])}</td>"
        f"<td>{e(r.get('user_agent'))}</td></tr>"
        for r in summary["results"])
    facts = [("Target", summary["target"]), ("Waktu", summary["timestamp"]),
             ("Total", summary["total"]), ("Berhasil", summary["success"]),
             ("Gagal", summary["failed"]), ("RPS", summary["rps"]),
             ("Durasi (s)", summary["elapsed_s"]),
             ("Min / Rata-rata / P95 / Maks (ms)",
              " / ".join(e(v) for v in summary["response_ms"].values())),
             ("Status code", ", ".join(f"{k}: {v}" for k, v in summary["status_codes"].items())),
             ("Alasan berhenti", summary["stop_reason"])]
    table = "".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in facts)
    html_path.write_text(f"""<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Laporan Rivals-ASS</title><style>
body{{background:#0d0b14;color:#c9b6ff;font:14px Consolas,monospace;max-width:900px;margin:auto;padding:24px}}
h1{{color:#ff4d5e}}table{{width:100%;border-collapse:collapse;margin-bottom:24px}}
th,td{{border:1px solid #33294d;padding:6px 10px;text-align:left;word-break:break-word}}
.ok{{color:#3ddc84}}.no{{color:#ff4d5e}}
</style></head><body><h1>Rivals-ASS</h1><p>Laporan Controlled Stress Test</p>
<table>{table}</table>
<table><tr><th>#</th><th>Status</th><th>HTTP</th><th>ms</th><th>Keterangan</th><th>User-Agent</th></tr>{rows}</table>
</body></html>""", encoding="utf-8")
    return json_path, html_path


# ---------------------------------------------------------------- localhost

class LocalHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"Rivals-ASS local test server: OK\n"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def start_local_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), LocalHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


# ---------------------------------------------------------------- CLI

def clear_screen():
    """Bersihkan terminal. Dipanggil setiap kali masuk ke sebuah menu."""
    os.system("cls" if os.name == "nt" else "clear")


def ask(prompt):
    return input(paint(prompt, Color.PURPLE)).strip()


def press_enter():
    try:
        input(paint("\nTekan ENTER untuk kembali ke menu...", Color.PURPLE))
    except (KeyboardInterrupt, EOFError):
        pass


def ask_int(prompt, default, low, high):
    while True:
        raw = ask(f"{prompt} [{low}-{high}, default {default}]: ")
        if not raw:
            return default
        try:
            value = int(raw)
        except ValueError:
            fail(f"Masukkan angka bulat antara {low} dan {high}.")
            continue
        if low <= value <= high:
            return value
        fail(f"Harus antara {low} dan {high}.")


def ask_float(prompt, default, low, high):
    while True:
        raw = ask(f"{prompt} [{low:g}-{high:g}, default {default:g}]: ")
        if not raw:
            return default
        try:
            value = float(raw)
        except ValueError:
            fail(f"Masukkan angka antara {low:g} dan {high:g}.")
            continue
        if low <= value <= high:
            return value
        fail(f"Harus antara {low:g} dan {high:g}.")


def ask_yes_no(prompt, default=False):
    suffix = "Y/n" if default else "y/N"
    raw = ask(f"{prompt} ({suffix}): ").strip().lower()
    if not raw:
        return default
    return raw.startswith("y")


def confirm_permission(target):
    info(f"\nTarget : {target.url}")
    info(f"Alamat : {', '.join(target.addresses)}")
    info("")
    if target.is_loopback:
        return ask("Ketik YA untuk memulai: ") == "YA"
    if not sys.stdin.isatty():
        fail("Konfirmasi untuk target non-localhost harus diketik langsung di terminal.")
        return False
    info("")
    return ask(f"Ketik hostname target ({target.host}) untuk konfirmasi: ").lower() == target.host


def show_result(r):
    ua = r.get("user_agent")
    varied_ua = ua and not ua.startswith("Rivals-ASS/")
    if r["success"]:
        ok(f"[#{r['number']}] [BERHASIL] HTTP {r['status']} | {r['time_ms']:.0f} ms")
        if varied_ua:
            info(f"      UA: {ua}")
        if r["note"]:
            info(f"      {r['note']}")
        if r["status"] == 429 or r["status"] >= 500:
            fail("      Peringatan: server menunjukkan tanda error / kelebihan beban.")
    else:
        fail(f"[#{r['number']}] [GAGAL] {r['error']} | {r['time_ms']:.0f} ms")
        if varied_ua:
            info(f"      UA: {ua}")


def show_summary(s):
    info("\n" + "=" * 54)
    info("  RINGKASAN HASIL PENGUJIAN")
    info("=" * 54)
    info(f"  Total request    : {s['total']}")
    ok(f"  Berhasil         : {s['success']}")
    fail(f"  Gagal            : {s['failed']}")
    codes = ", ".join(f"{k} x{v}" for k, v in s["status_codes"].items()) or "-"
    info(f"  Status code      : {codes}")
    info(f"  Durasi           : {s['elapsed_s']} detik")
    info(f"  RPS              : {s['rps']}")
    r = s["response_ms"]
    if r["avg"] is not None:
        info(f"  Response (ms)    : min {r['min']} | avg {r['avg']} | p95 {r['p95']} | max {r['max']}")
    info(f"  Alasan berhenti  : {s['stop_reason']}")
    info("=" * 54)


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="rivals_ass.py",
        description="Rivals-ASS DDoS LAB - controlled HTTP testing lab (menu interaktif)")
    p.add_argument("-o", "--output", default="reports", help="folder laporan (default: reports)")
    p.add_argument("--no-color", action="store_true", help="matikan warna terminal")
    return p.parse_args(argv)


# ---------------------------------------- state sesi (untuk menu Laporan)

LAST_SUMMARY = None
REPORT_DIR = "reports"


def merge_summaries(mode_label, parts):
    """Gabungkan beberapa StressTest.summary() (mis. tiap level Rate Limit Tester)
    menjadi satu objek laporan tunggal yang bisa diekspor ke JSON/HTML."""
    all_results = []
    offset = 0
    for s in parts:
        for r in s["results"]:
            rr = dict(r)
            rr["number"] = offset + rr["number"]
            all_results.append(rr)
        offset += s["total"]
    times = sorted(r["time_ms"] for r in all_results if r["success"])
    codes = {}
    for r in all_results:
        if r["status"] is not None:
            codes[str(r["status"])] = codes.get(str(r["status"]), 0) + 1
    p95 = times[math.ceil(0.95 * len(times)) - 1] if times else None
    total_elapsed = sum(s["elapsed_s"] for s in parts)
    return {
        "tool": "Rivals-ASS DDoS LAB", "version": VERSION, "mode": mode_label,
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "target": parts[0]["target"], "resolved": parts[0]["resolved"],
        "settings": parts[-1]["settings"],
        "total": len(all_results),
        "success": sum(r["success"] for r in all_results),
        "failed": sum(not r["success"] for r in all_results),
        "status_codes": codes,
        "elapsed_s": round(total_elapsed, 2),
        "rps": round(len(all_results) / total_elapsed, 2) if total_elapsed else 0,
        "response_ms": {
            "min": times[0] if times else None,
            "avg": round(sum(times) / len(times), 1) if times else None,
            "p95": p95,
            "max": times[-1] if times else None},
        "stop_reason": " | ".join(f"Level {i + 1}: {s['stop_reason']}"
                                   for i, s in enumerate(parts)),
        "results": all_results,
    }


def get_remote_target():
    """Minta URL target dari pengguna, resolve DNS, dan minta konfirmasi izin."""
    url = ask("URL target (contoh: http://contoh-server-saya.local/): ")
    target = Target(url)
    info("\nMelakukan resolusi DNS...")
    target.resolve()
    if not confirm_permission(target):
        fail("Izin tidak dikonfirmasi. Pengujian dibatalkan.")
        return None
    return target


def run_stress(target, settings, mode_label):
    global LAST_SUMMARY
    info(f"\nMode   : {mode_label}")
    info(f"Target : {target.url}")
    info(f"Request: {settings.requests} | Koneksi: {settings.concurrency} | "
         f"Laju: {settings.rate:g}/s | Durasi maks: {settings.duration:g} s\n")
    test = StressTest(target, settings, on_result=show_result,
                       on_start=lambda n: info(f"--> Mengirim request #{n}..."))
    summary = test.run()
    summary["mode"] = mode_label
    show_summary(summary)
    LAST_SUMMARY = summary
    auto_save_report(summary)
    return summary


def auto_save_report(summary):
    """Simpan laporan JSON/HTML otomatis setiap kali sebuah pengujian selesai,
    tanpa perlu konfirmasi dari pengguna."""
    try:
        json_path, html_path = export_reports(summary, REPORT_DIR)
        ok(f"\nLaporan otomatis tersimpan:")
        ok(f"  JSON : {json_path}")
        ok(f"  HTML : {html_path}")
    except OSError as exc:
        fail(f"[GAGAL] Tidak bisa menyimpan laporan otomatis: {clean(exc)}")


# ---------------------------------------- menu 1: HTTP Load Test

def menu_http_load_test():
    clear_screen()
    info("=== [1] HTTP Load Test ===")
    info(f"Laju dibatasi maksimum {MAX_RPS:g} request/detik.\n")
    try:
        target = get_remote_target()
        if target is None:
            return
        requests_n = ask_int("Jumlah request", 10, 1, MAX_REQUESTS)
        concurrency = ask_int("Koneksi bersamaan", 2, 1, MAX_CONCURRENCY)
        rate = ask_float("Laju request/detik", MAX_RPS, 0.1, MAX_RPS)
        duration = ask_float("Durasi maksimum (detik)", min(100.0, MAX_DURATION), 1, MAX_DURATION)
        timeout = ask_float("Timeout per request (detik)", 5.0, 0.1, MAX_TIMEOUT)
        vary_ua = ask_yes_no("Variasikan User-Agent (bot/crawler & browser)?", False)
        settings = Settings(requests_n, concurrency, rate, duration, timeout, vary_ua)
        run_stress(target, settings, "HTTP Load Test")
    except (KeyboardInterrupt, EOFError):
        fail("\nDibatalkan.")
    except socket.gaierror:
        fail("[GAGAL] Hostname tidak dapat di-resolve.")
    except (ValueError, OSError) as exc:
        fail(f"[GAGAL] {clean(exc)}")
    press_enter()


# ---------------------------------------- menu 2: DDoS Traffic Simulation (localhost saja)

def menu_ddos_simulation():
    clear_screen()
    info("=== [2] DDoS Traffic Simulation ===")
    info("Simulasi ini HANYA menjalankan server uji lokal di 127.0.0.1.")
    info("Tidak ada lalu lintas yang dikirim ke jaringan luar atau host lain.\n")
    server = None
    try:
        requests_n = ask_int("Jumlah request", 50, 1, MAX_REQUESTS)
        concurrency = ask_int("Koneksi bersamaan", MAX_CONCURRENCY, 1, MAX_CONCURRENCY)
        rate = ask_float("Laju request/detik", MAX_RPS, 0.1, MAX_RPS)
        duration = ask_float("Durasi maksimum (detik)", min(60.0, MAX_DURATION), 1, MAX_DURATION)
        timeout = ask_float("Timeout per request (detik)", 5.0, 0.1, MAX_TIMEOUT)
        vary_ua = ask_yes_no("Variasikan User-Agent (bot/crawler & browser)?", False)
        settings = Settings(requests_n, concurrency, rate, duration, timeout, vary_ua)
        server, url = start_local_server()
        target = Target(url)
        target.resolve()
        info(f"\nServer uji lokal berjalan di {url}")
        if not confirm_permission(target):
            fail("Izin tidak dikonfirmasi. Simulasi dibatalkan.")
            return
        run_stress(target, settings, "DDoS Traffic Simulation ")
    except (KeyboardInterrupt, EOFError):
        fail("\nDibatalkan.")
    except (ValueError, OSError) as exc:
        fail(f"[GAGAL] {clean(exc)}")
    finally:
        if server:
            server.shutdown()
            server.server_close()
    press_enter()


# ---------------------------------------- menu 3: Rate Limit Tester

def menu_rate_limit_tester():
    clear_screen()
    info("=== [3] Rate Limit Tester ===")
    info("Menaikkan jumlah koneksi bersamaan secara bertahap (1.." + str(MAX_CONCURRENCY) + ")")
    info(f"pada laju tetap {MAX_RPS:g} req/detik untuk melihat level mana server mulai")
    info("membatasi (HTTP 429) atau menunjukkan error (5xx).\n")
    try:
        target = get_remote_target()
        if target is None:
            return
        per_level = ask_int("Jumlah request per level", 5, 1, 50)
        timeout = ask_float("Timeout per request (detik)", 5.0, 0.1, MAX_TIMEOUT)
        vary_ua = ask_yes_no("Variasikan User-Agent (bot/crawler & browser)?", False)
        parts = []
        triggered_at = None
        for level in range(1, MAX_CONCURRENCY + 1):
            info(f"\n--- Level koneksi bersamaan: {level} ---")
            settings = Settings(per_level, level, MAX_RPS, min(60.0, MAX_DURATION), timeout, vary_ua)
            test = StressTest(target, settings, on_result=show_result,
                               on_start=lambda n: info(f"--> Request #{n}..."))
            summary = test.run()
            parts.append(summary)
            codes = summary["status_codes"]
            if triggered_at is None and (codes.get("429") or
                                          any(int(k) >= 500 for k in codes if k.isdigit())):
                triggered_at = level
        info("\n" + "=" * 54)
        info("  RINGKASAN RATE LIMIT TESTER")
        info("=" * 54)
        for level, s in enumerate(parts, start=1):
            codes = ", ".join(f"{k} x{v}" for k, v in s["status_codes"].items()) or "-"
            info(f"  Level {level}: {s['success']}/{s['total']} berhasil | status: {codes}")
        if triggered_at:
            fail(f"\nIndikasi rate limiting / error server mulai muncul pada level {triggered_at}.")
        else:
            ok("\nTidak ditemukan indikasi rate limiting (429) atau error server (5xx) "
               f"hingga {MAX_CONCURRENCY} koneksi bersamaan.")
        summary = merge_summaries("Rate Limit Tester", parts)
        summary["rate_limit_triggered_at_level"] = triggered_at
        global LAST_SUMMARY
        LAST_SUMMARY = summary
        auto_save_report(summary)
    except (KeyboardInterrupt, EOFError):
        fail("\nDibatalkan.")
    except socket.gaierror:
        fail("[GAGAL] Hostname tidak dapat di-resolve.")
    except (ValueError, OSError) as exc:
        fail(f"[GAGAL] {clean(exc)}")
    press_enter()


# ---------------------------------------- menu 4: Server Response Monitor

def menu_response_monitor():
    clear_screen()
    info("=== [4] Server Response Monitor ===")
    info("Mengirim satu request GET secara berkala untuk memantau waktu respons server.\n")
    try:
        target = get_remote_target()
        if target is None:
            return
        requests_n = ask_int("Jumlah pengecekan", 10, 1, MAX_REQUESTS)
        interval = ask_float("Interval antar pengecekan (detik)", 2.0, 0.5, 60.0)
        timeout = ask_float("Timeout per request (detik)", 5.0, 0.1, MAX_TIMEOUT)
        vary_ua = ask_yes_no("Variasikan User-Agent (bot/crawler & browser)?", False)
        rate = min(MAX_RPS, 1.0 / interval)
        duration = min(MAX_DURATION, requests_n * interval + timeout + 5)
        settings = Settings(requests_n, 1, rate, duration, timeout, vary_ua)
        run_stress(target, settings, "Server Response Monitor")
    except (KeyboardInterrupt, EOFError):
        fail("\nDibatalkan.")
    except socket.gaierror:
        fail("[GAGAL] Hostname tidak dapat di-resolve.")
    except (ValueError, OSError) as exc:
        fail(f"[GAGAL] {clean(exc)}")
    press_enter()


# ---------------------------------------- menu 5: JSON/HTML Report

def menu_report():
    clear_screen()
    info("=== [5] JSON/HTML Report ===")
    info("Laporan sudah otomatis tersimpan setiap pengujian selesai.")
    info("Gunakan menu ini untuk melihat ulang ringkasan terakhir atau")
    info("menyalin laporan ke folder lain.\n")
    if LAST_SUMMARY is None:
        fail("Belum ada hasil pengujian pada sesi ini.")
        info("Jalankan menu 1-4 terlebih dahulu, baru laporan bisa dibuat.")
        press_enter()
        return
    try:
        show_summary(LAST_SUMMARY)
        folder = ask(f"Salin ulang laporan ke folder [{REPORT_DIR}]: ") or REPORT_DIR
        json_path, html_path = export_reports(LAST_SUMMARY, folder)
        ok(f"\nLaporan JSON : {json_path}")
        ok(f"Laporan HTML : {html_path}")
    except OSError as exc:
        fail(f"[GAGAL] Tidak bisa menulis laporan: {clean(exc)}")
    press_enter()


# ---------------------------------------- menu utama

def show_main_menu():
    info("MENU UTAMA")
    info("  [1] HTTP Load Test")
    info("  [2] DDoS Traffic Simulation ")
    info("  [3] Rate Limit Tester")
    info("  [4] Server Response Monitor")
    info("  [5] JSON/HTML Report")
    info("  [6] Exit\n")
    return ask("Pilih menu (1-6): ")


def main(argv=None):
    global REPORT_DIR
    args = parse_args(argv)
    REPORT_DIR = args.output
    init_colors(args.no_color)
    handlers = {
        "1": menu_http_load_test,
        "2": menu_ddos_simulation,
        "3": menu_rate_limit_tester,
        "4": menu_response_monitor,
        "5": menu_report,
    }
    while True:
        clear_screen()
        banner()
        choice = show_main_menu()
        if choice == "6":
            clear_screen()
            info("Sampai jumpa.")
            return 0
        handler = handlers.get(choice)
        if handler is None:
            clear_screen()
            fail("Pilihan tidak valid.")
            press_enter()
            continue
        handler()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print()
        fail("Dibatalkan.")
        sys.exit(130)
