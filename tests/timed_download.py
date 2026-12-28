"""Time one real Windows transfer in a disposable profile. The URL stays out of the report."""
import argparse
import ctypes as c
from ctypes import wintypes as wt
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urlsplit

from windows import click, close, command, ctrl, enter, launch_folio as launch, text, u, wait


class Counters(c.Structure):
    _fields_ = [(name, c.c_ulonglong) for name in ("reads", "writes", "other", "read", "written", "misc")]


get_io = c.WinDLL("kernel32", use_last_error=True).GetProcessIoCounters
get_io.argtypes = [wt.HANDLE, c.POINTER(Counters)]
get_io.restype = wt.BOOL


def written(proc):
    value = Counters()
    if not get_io(int(proc._handle), c.byref(value)):
        raise c.WinError(c.get_last_error())
    return value.written


def run(exe, link, seconds, expected_size, prefix, cap=32):
    with tempfile.TemporaryDirectory(prefix="blood-timed-") as tmp:
        root = Path(tmp)
        folder = root / "Downloads"
        folder.mkdir()
        queue = root / "queue.json"
        queue.write_text(json.dumps(dict(folder=str(folder), chosen=True, neutral=True, waves=True,
                                         motion_chosen=True, limit=cap, speed_kb=0)), encoding="utf8")
        proc = launch(exe, root)
        try:
            enter(link)
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            assert Path(text(190)).parent.resolve() == folder
            t0 = datetime.now(timezone.utc).isoformat(timespec="seconds")
            base = written(proc)
            start = time.perf_counter()
            click(194)
            samples = []
            for i in range(1, seconds + 1):
                time.sleep(max(0, start + i - time.perf_counter()))
                if i == seconds:
                    command(116)  # Pause through the same queue action as the UI.
                    stopped = time.perf_counter()
                status, progress = text(125), text(124)
                if "failed" in status:
                    raise RuntimeError(f"Download failed: {progress}")
                if "finished" in status:
                    raise RuntimeError("File finished before the time limit")
                lanes = re.search(r"(\d+) active part", progress)
                samples.append(dict(at=i, process_write_bytes=written(proc)-base,
                                    active=int(lanes[1]) if lanes else 0, progress=progress))
                if i % 5 == 0:
                    print(f"{i}s  {progress}   {samples[-1]['process_write_bytes']} process write bytes", flush=True)
            wait(lambda: text(125) == "1 paused", timeout=25)
            ack = time.perf_counter()
            job = json.loads(queue.read_text(encoding="utf8"))["jobs"][0]
            assert job["state"] == "Paused"
            partial = folder / f".blooddm-{job['id']}.part"
            marker = partial.with_suffix(".part.json")
            if marker.is_file():
                j = json.loads(marker.read_text(encoding="utf8"))
                assert j["size"] == partial.stat().st_size == job["total"]
                count = sum(j["written"])
                assert job["done"] == count
                kind = "SHA-256 anchored ranges" if j["tag"].startswith("sha256:") else "HTTP validated ranges"
            elif job["total"] and job["done"]:
                count = job["done"]
                kind = "meter"
            else:
                count = partial.stat().st_size
                kind = "sequential file"
            with partial.open("rb") as f:
                prefix_sha = hashlib.sha256(f.read(8192)).hexdigest()
            if prefix:
                assert prefix.lower() == prefix_sha, "Unexpected first 8192 bytes"
            if expected_size:
                assert job["total"] in (0, expected_size)
                assert 0 < count < expected_size and count <= samples[-1]["process_write_bytes"] + 2**20
            assert abs(stopped-start-seconds) < .15
            report = dict(utc=t0, binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                          host=urlsplit(link).hostname, limit=cap, speed_limit_kb=0,
                          prefix_sha256=prefix_sha, expected_size=expected_size,
                          elapsed_s=round(stopped-start, 4), stop_ack_ms=round((ack-stopped)*1000, 1),
                          payload_bytes=count, accounting=kind, MB_per_second=round(count/(stopped-start)/1e6, 4),
                          max_active_observed=max(s["active"] for s in samples), samples=samples)
        finally:
            if proc.poll() is None:
                close(proc)
    assert not root.exists()
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("exe", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--seconds", type=int, default=30)
    p.add_argument("--limit", type=int, default=32, choices=(1, 4, 8, 16, 32))
    p.add_argument("--size", type=int)
    p.add_argument("--prefix-sha256")
    args = p.parse_args()
    assert 1 <= args.seconds <= 300
    result = run(args.exe.resolve(), os.environ["BLOOD_TEST_URL"], args.seconds, args.size, args.prefix_sha256, args.limit)
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    print({k:v for k,v in result.items() if k != "samples"}, "Temporary files removed.")
