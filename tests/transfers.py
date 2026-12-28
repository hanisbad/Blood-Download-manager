"""Exercise the shipped executable over HTTP, with no third-party libraries."""
import argparse
from collections import Counter
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import random
import re
import socket
import statistics
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
BODY = random.Random(17).randbytes(24 * MIB + 317)
DIGEST = hashlib.sha256(BODY).hexdigest()


class Origin(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def __init__(self, streams=0):
        super().__init__(("127.0.0.1", 0), File)
        self.counts = Counter()
        self.lock = threading.Lock()
        self.requests = []
        self.active = self.peak = 0
        self.first_get = self.last_write = None
        self.slots = threading.BoundedSemaphore(streams) if streams else None
        self.version = 1
        self.url = f"http://127.0.0.1:{self.server_port}"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def __exit__(self, *args):
        self.shutdown()
        self.server_close()

    def handle_error(self, *args):
        import sys
        if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):
            super().handle_error(*args)


class File(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        mode = self.path.split("?")[0].split("/")[1]
        data = BODY if mode not in ("tiny", "zero") else BODY[:1027 if mode == "tiny" else 0]
        header = self.headers.get("Range", "")
        with self.server.lock:
            if self.command == "GET" and self.server.first_get is None:
                self.server.first_get = time.perf_counter()
            self.server.requests.append((self.path, header, self.headers.get("If-Range")))
            self.server.counts[mode] += 1
            count = self.server.counts[mode]
        if mode == "missing":
            self.send_error(404)
            return
        if mode == "redirect":
            self.send_response(302)
            self.send_header("Location", "/tiny")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if mode == "zero" and header:
            self.send_error(416)
            return
        if mode in ("plain", "truncated", "unknown", "chunked"):
            header = ""
        ranged = re.fullmatch(r"bytes=(\d+)-(\d*)", header)
        begin, end = (int(ranged[1]), int(ranged[2] or len(data) - 1)) if ranged else (0, len(data) - 1)
        end = min(end, len(data) - 1)
        if ranged and mode == "switch" and self.headers.get("If-Range"):
            begin, end, ranged = 0, len(data) - 1, None
        if ranged and (begin > end or begin >= len(data)):
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{len(data)}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(206 if ranged else 200)
        if mode in ("bench", "range"):
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Last-Modified", "Sat, 26 Sep 2015 10:00:00 GMT")
        if ranged:
            first = begin + 1 if mode == "bad" and self.headers.get("If-Range") else begin
            self.send_header("Content-Range", f"bytes {first}-{end}/{len(data)}")
        if mode == "chunked":
            self.send_header("Transfer-Encoding", "chunked")
        elif mode == "unknown":
            self.send_header("Connection", "close")
            self.close_connection = True
        else:
            self.send_header("Content-Length", str(end - begin + 1))
        if mode == "older":
            self.send_header("Last-Modified", "Sat, 26 Sep 2015 10:00:00 GMT")
        elif mode == "weak":
            self.send_header("ETag", 'W/"weak"')
        elif mode != "no-tag":
            self.send_header("ETag", f'"tag-{self.server.version}"')
        self.end_headers()
        if self.command == 'HEAD':
            return
        if end == 0:
            self.wfile.write(data[:1])
            return
        drop = mode == "truncated" or (mode == "drop" and count == 2)
        if drop:
            end = min(end, begin + 550002)
        if self.server.slots:
            self.server.slots.acquire()
        with self.server.lock:
            self.server.active += 1
            self.server.peak = max(self.server.peak, self.server.active)
        try:
            start = time.perf_counter()
            for offset in range(begin, end + 1, 65536):
                block = data[offset:min(offset + 65536, end + 1)]
                if mode in ("bench", "slow"):
                    rate = (4 if mode == "bench" else 0.4) * MIB
                    deadline = start + (offset + len(block) - begin) / rate
                    time.sleep(max(0, deadline - time.perf_counter()))
                if mode == "chunked":
                    self.wfile.write(f"{len(block):x}\r\n".encode() + block + b"\r\n")
                else:
                    self.wfile.write(block)
                self.server.last_write = time.perf_counter()
            if mode == "chunked":
                self.wfile.write(b"0\r\n\r\n")
            if drop:
                self.close_connection = True
                self.connection.shutdown(socket.SHUT_RDWR)
        finally:
            with self.server.lock:
                self.server.active -= 1
            if self.server.slots:
                self.server.slots.release()


def run(exe, server, folder, mode, limit=8, existing=False):
    dst = folder / f"test 下载 {mode}.bin"
    if existing:
        dst.write_bytes(b"preserve")
    server.peak = 0
    t = time.perf_counter()
    p = subprocess.run([exe, "--get", f"{server.url}/{mode}", dst, str(limit)],
                       capture_output=True, timeout=45)
    seconds = time.perf_counter() - t
    diagnostic = p.stdout.decode(errors="replace") + p.stderr.decode(errors="replace")
    print(f"{mode:11} cap {limit}  peak {server.peak}  {seconds:6.3f}s  "
          f"{p.returncode}  {diagnostic.strip()}", flush=True)
    if existing:
        assert p.returncode == 1 and dst.read_bytes() == b"preserve"
    elif mode in ("truncated", "missing"):
        assert p.returncode == 1 and not dst.exists(), mode
    else:
        assert p.returncode == 0 and dst.exists(), (mode, diagnostic, server.requests[-10:])
        expected = BODY[:1027] if mode in ("tiny", "redirect") else b"" if mode == "zero" else BODY
        assert dst.read_bytes() == expected, (mode, dst.stat().st_size)
    dst.unlink(missing_ok=True)
    assert not list(folder.glob("*.part*"))
    return seconds


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path, nargs="?", default=ROOT / "dist" / "BloodDM.exe")
    parser.add_argument("--bench", type=int, default=0, help="runs per mode and connection limit")
    parser.add_argument("--uncapped-only", action="store_true", help="skip the rate-limited benchmark")
    options = parser.parse_args()
    exe = options.exe.resolve()
    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if options.bench:
            print(f"{len(BODY)} bytes, sha256 {DIGEST}")
            run(exe, server, folder, "warm")
            for mode in (("range",) if options.uncapped_only else ("bench", "range")):
                print("4 MiB/s per response" if mode == "bench" else "No artificial cap")
                samples = {1: [], 8: [], 16: [], 32: []}
                for i in range(options.bench):
                    order = list(samples)
                    offset = i % len(order)
                    for limit in order[offset:] + order[:offset]:
                        samples[limit].append(run(exe, server, folder, mode, limit))
                        if mode == "bench":
                            assert 1 <= server.peak <= limit
                            assert limit == 1 or server.peak > 1
                one = statistics.median(samples[1])
                for limit, times in samples.items():
                    med = statistics.median(times)
                    print(f"{mode} cap {limit} median {med:.4f} s,"
                          f" {len(BODY)/med/MIB:.2f} MiB/s, {one/med:.2f}x single")
            return
        for mode in ("range", "tiny", "redirect", "zero", "plain", "unknown", "chunked",
                     "no-tag", "weak", "older", "bad", "switch", "drop", "missing", "truncated"):
            run(exe, server, folder, mode)
        run(exe, server, folder, "range", existing=True)
        assert server.counts["tiny"] == 2, "Each direct or redirected small file needs only one data request"
        for path in ("/weak", "/no-tag"):
            assert all(not tag for p, _, tag in server.requests if p == path)
        assert any(p == "/older" and tag == "Sat, 26 Sep 2015 10:00:00 GMT"
                   for p, _, tag in server.requests)
        # On a broken response a retry must request the same end position.
        stops = [r.split("-")[1] for p, r, tag in server.requests if p == "/drop" and tag]
        assert len(stops) > len(set(stops)), stops
        for limit in (1, 4, 8, 16, 32):
            run(exe, server, folder, "range", limit)
        print("All transfer checks passed.")


if __name__ == "__main__":
    main()
