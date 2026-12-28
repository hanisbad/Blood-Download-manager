"""Exercise retry-after, range recovery and optional SHA-256 verification."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import random
import re
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
BODY = random.Random(17).randbytes(4 * 1024 * 1024 + 73)
DIGEST = hashlib.sha256(BODY).hexdigest()


class Origin(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, *args):
        import sys
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(*args)

    def __init__(self, fail_at, status):
        super().__init__(("127.0.0.1", 0), Handler)
        self.fail_at = fail_at
        self.status = status
        self.count = 0
        self.lock = threading.Lock()
        self.url = f"http://127.0.0.1:{self.server_port}/file.bin"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def __exit__(self, *args):
        self.shutdown()
        self.server_close()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def do_GET(self):
        with self.server.lock:
            self.server.count += 1
            count = self.server.count
        if count == self.server.fail_at:
            self.send_response(self.server.status)
            self.send_header("Retry-After", "1" if self.server.status == 429 else "0")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        match = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        begin = int(match[1]) if match else 0
        end = int(match[2]) if match and match[2] else len(BODY) - 1
        if begin >= len(BODY) or begin > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{len(BODY)}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        end = min(end, len(BODY) - 1)
        ranged = bool(match)
        self.send_response(206 if ranged else 200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"retry-fixture"')
        self.send_header("Content-Length", str(end - begin + 1))
        if ranged:
            self.send_header("Content-Range", f"bytes {begin}-{end}/{len(BODY)}")
        self.end_headers()
        self.wfile.write(BODY[begin:end + 1])


def run(exe, fail_at, status, checksum=DIGEST):
    with Origin(fail_at, status) as server, tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / f"retry-{status}.bin"
        started = time.perf_counter()
        proc = subprocess.run(
            [str(exe), "--get", server.url, str(target), "8", checksum],
            capture_output=True,
            timeout=30,
        )
        elapsed = time.perf_counter() - started
        output = (proc.stdout + proc.stderr).decode(errors="replace").strip()
        assert proc.returncode == 0, output
        assert target.read_bytes() == BODY
        assert server.count >= fail_at + 1
        print(f"status {status}, requests {server.count}, elapsed {elapsed:.3f}s, {output}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path, nargs="?", default=ROOT / "dist" / "BloodDM.exe")
    options = parser.parse_args()
    exe = options.exe.resolve()
    run(exe, 1, 429)
    run(exe, 2, 503)
    with Origin(0, 503) as server, tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "bad-hash.bin"
        proc = subprocess.run(
            [str(exe), "--get", server.url, str(target), "8", "0" * 64],
            capture_output=True,
            timeout=30,
        )
        output = (proc.stdout + proc.stderr).decode(errors="replace").strip()
        assert proc.returncode == 1 and not target.exists(), output
        assert not list(Path(tmp).glob("*.part*"))
        print(f"checksum rejection, {output}")
    print(f"retry and integrity checks passed, sha256 {DIGEST}")


if __name__ == "__main__":
    main()
