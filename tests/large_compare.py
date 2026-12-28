"""Verified large-fixture benchmark without allocating the fixture in RAM."""
import argparse
import ctypes
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import random
import re
import statistics
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
PATTERN = random.Random(17).randbytes(MIB)


def pattern_bytes(offset, count):
    out = bytearray()
    while len(out) < count:
        start = offset % len(PATTERN)
        take = min(len(PATTERN) - start, count - len(out))
        out += PATTERN[start:start + take]
        offset += take
    return bytes(out)


def digest_for(size):
    digest = hashlib.sha256()
    offset = 0
    while offset < size:
        count = min(4 * MIB, size - offset)
        digest.update(pattern_bytes(offset, count))
        offset += count
    return digest.hexdigest()


class Origin(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, size, cap=0, streams=0, slow_tail=False, latency_ms=0):
        super().__init__(("127.0.0.1", 0), LargeFile)
        self.size = size
        self.cap = cap
        self.slow_tail = slow_tail
        self.latency_ms = latency_ms
        self.slots = threading.BoundedSemaphore(streams) if streams else None
        self.lock = threading.Lock()
        self.first_get = None
        self.last_write = None
        self.active = self.peak = 0
        self.requests = 0
        self.bytes_sent = 0
        self.done = threading.Event()
        self.url = f"http://127.0.0.1:{self.server_port}/large.bin"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def __exit__(self, *args):
        self.shutdown()
        self.server_close()


class LargeFile(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def handle_error(self, *args):
        import sys
        if not isinstance(sys.exception(), (ConnectionError, TimeoutError, OSError)):
            super().handle_error(*args)

    def handle(self):
        try:
            super().handle()
        except (ConnectionError, TimeoutError, OSError):
            pass

    def do_GET(self):
        match = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        begin = int(match[1]) if match else 0
        end = int(match[2]) if match and match[2] else self.server.size - 1
        if begin >= self.server.size or begin > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{self.server.size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        end = min(end, self.server.size - 1)
        ranged = bool(match)
        with self.server.lock:
            self.server.requests += 1
            if self.server.first_get is None:
                self.server.first_get = time.perf_counter()
        self.send_response(206 if ranged else 200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"large-pattern-v1"')
        self.send_header("Content-Length", str(end - begin + 1))
        if ranged:
            self.send_header("Content-Range", f"bytes {begin}-{end}/{self.server.size}")
        self.end_headers()
        if self.server.slots:
            self.server.slots.acquire()
        with self.server.lock:
            self.server.active += 1
            self.server.peak = max(self.server.peak, self.server.active)
        try:
            started = time.perf_counter()
            sent = 0
            if self.server.latency_ms:
                time.sleep(self.server.latency_ms / 1000)
            for offset in range(begin, end + 1, 256 * 1024):
                block = pattern_bytes(offset, min(256 * 1024, end + 1 - offset))
                if self.server.cap:
                    deadline = started + (sent + len(block)) / self.server.cap
                    time.sleep(max(0, deadline - time.perf_counter()))
                if self.server.slow_tail and offset >= self.server.size * 99 // 100:
                    time.sleep(0.02)
                try:
                    self.wfile.write(block)
                except (ConnectionError, OSError):
                    return
                sent += len(block)
                with self.server.lock:
                    self.server.bytes_sent += len(block)
                    self.server.last_write = time.perf_counter()
        finally:
            with self.server.lock:
                self.server.active -= 1
                if self.server.active == 0:
                    self.server.done.set()
            if self.server.slots:
                self.server.slots.release()


class FILETIME(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]


class MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32), ("page_faults", ctypes.c_uint32),
        ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
        ("quota_peak_paged", ctypes.c_size_t), ("quota_paged", ctypes.c_size_t),
        ("quota_peak_nonpaged", ctypes.c_size_t), ("quota_nonpaged", ctypes.c_size_t),
        ("pagefile", ctypes.c_size_t), ("peak_pagefile", ctypes.c_size_t),
    ]


def child_metrics(pid):
    process = ctypes.windll.kernel32.OpenProcess(0x1000 | 0x0400, False, pid)
    if not process:
        return 0, 0
    try:
        counters = MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        ctypes.windll.psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb)
        created = FILETIME()
        exited = FILETIME()
        kernel = FILETIME()
        user = FILETIME()
        cpu_ms = 0
        if ctypes.windll.kernel32.GetProcessTimes(process, ctypes.byref(created), ctypes.byref(exited),
                                                   ctypes.byref(kernel), ctypes.byref(user)):
            cpu_ms = ((kernel.high << 32 | kernel.low) + (user.high << 32 | user.low)) // 10000
        return counters.peak_working_set, cpu_ms
    finally:
        ctypes.windll.kernel32.CloseHandle(process)


def idm_pids():
    try:
        output = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "(Get-Process -Name IDMan -ErrorAction SilentlyContinue).Id"],
            stderr=subprocess.DEVNULL, timeout=1,
        ).decode(errors="ignore")
        return {int(value) for value in output.split() if value.isdigit()}
    except (OSError, subprocess.SubprocessError, ValueError):
        return set()


def aggregate_metrics(pids):
    rss = cpu = 0
    for pid in pids:
        current_rss, current_cpu = child_metrics(pid)
        rss += current_rss
        cpu += current_cpu
    return rss, cpu


def verify(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def installed_idm():
    import os
    for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        if key in os.environ:
            path = Path(os.environ[key]) / "Internet Download Manager" / "IDMan.exe"
            if path.is_file():
                return path
    return None


def measure(name, exe, folder, size, digest, cap, streams, timeout, slow_tail=False, latency_ms=0):
    with Origin(size, cap, streams, slow_tail, latency_ms) as server:
        target = folder / f"large-{name.lower()}-{size}.bin"
        if name == "IDM":
            command = [str(exe), "/d", server.url, "/p", str(folder), "/f", target.name, "/n"]
        else:
            command = [str(exe), "--get", server.url, str(target), "32", digest]
        started = time.perf_counter()
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        metric_pids = {process.pid} | (idm_pids() if name == "IDM" else set())
        _, cpu_start = aggregate_metrics(metric_pids)
        peak_rss = 0
        while True:
            if name == "IDM" and int((time.perf_counter() - started) * 10) % 5 == 0:
                metric_pids |= idm_pids()
            rss, _ = aggregate_metrics(metric_pids)
            peak_rss = max(peak_rss, rss)
            elapsed = time.perf_counter() - started
            if name == "IDM":
                if server.done.is_set() and verify(target, size, digest):
                    break
            elif process.poll() is not None:
                if process.returncode != 0:
                    raise RuntimeError(f"{name} failed with exit code {process.returncode}")
                break
            if elapsed > timeout:
                raise TimeoutError(f"{name}: no verified output after {timeout:g}s, requests {server.requests}, peak {server.peak}")
            time.sleep(0.01)
        # Both Blood builds validate the supplied SHA-256 internally. Record
        # app completion separately from Python's independent disk read.
        completed = time.perf_counter() - started
        if name != "IDM" and not verify(target, size, digest):
            raise RuntimeError(f"{name} published a missing or corrupt file")
        seconds = time.perf_counter() - started
        rss, cpu_end = aggregate_metrics(metric_pids | ({process.pid} if name == "IDM" else set()))
        peak_rss = max(peak_rss, rss)
        cpu_ms = max(0, cpu_end - cpu_start)
        result = {
            "app": name, "bytes": size, "seconds": round(seconds, 4),
            "app_seconds": round(completed, 4) if name != "IDM" else None,
            "MiB_s": round(size / MIB / seconds, 2), "peak_rss_mib": round(peak_rss / MIB, 2),
            "cpu_ms": cpu_ms, "server_seconds": round((server.last_write - server.first_get), 4),
            "peak_requests": server.peak, "requests": server.requests,
            "sent_bytes": server.bytes_sent, "duplicate_bytes": max(0, server.bytes_sent - size),
            "sha256_ok": True,
        }
        target.unlink(missing_ok=True)
        print(f"{size / (1024 ** 3):g} GiB {name}: {seconds:.3f}s, {result['MiB_s']:.2f} MiB/s, "
              f"RSS {result['peak_rss_mib']:.2f} MiB, CPU {cpu_ms} ms, "
              f"peak {server.peak}, requests {server.requests}, SHA-256 OK"
              + (f", app {completed:.3f}s" if name != "IDM" else ""), flush=True)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blood", type=Path, default=ROOT / "dist" / "BloodDM.exe")
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--report", type=Path, help="Save timings and verification results as JSON")
    parser.add_argument("--idm", type=Path, default=installed_idm())
    parser.add_argument("--blood-only", action="store_true")
    parser.add_argument("--size-gib", type=float, default=1.0)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--cap-mib", type=float, default=0)
    parser.add_argument("--streams", type=int, default=0)
    parser.add_argument("--slow-tail", action="store_true")
    parser.add_argument("--latency-ms", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args()
    if args.size_gib <= 0:
        parser.error("size must be positive")
    size = int(args.size_gib * (1024 ** 3))
    digest = digest_for(size)
    apps = [("Blood", args.blood.resolve())]
    if args.previous:
        apps.append(("Previous", args.previous.resolve()))
    if not args.blood_only:
        if not args.idm or not args.idm.is_file():
            parser.error("IDM is unavailable. Use --blood-only or pass --idm PATH.")
        apps.append(("IDM", args.idm.resolve()))
    cap = int(args.cap_mib * MIB) if args.cap_mib else 0
    report = []
    with tempfile.TemporaryDirectory() as tmp:
        for run in range(args.runs):
            # Counterbalance filesystem cache and warm-up effects.
            for name, exe in (apps if run % 2 == 0 else apps[::-1]):
                report.append(measure(name, exe, Path(tmp), size, digest, cap, args.streams, args.timeout,
                                      args.slow_tail, args.latency_ms))
    if args.report:
        args.report.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print("summary", {name: {"median_s": statistics.median(x["seconds"] for x in report if x["app"] == name),
                            "median_MiB_s": statistics.median(x["MiB_s"] for x in report if x["app"] == name)}
                      for name, _ in apps})


if __name__ == "__main__":
    main()
