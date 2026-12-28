"""Measure an empty queue, from CreateProcess through a responding, visible window."""
import ctypes as c
from ctypes import wintypes as wt
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

from windows import ROOT, close, ctrl, u, window

exe = (Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe").resolve()
count = int(sys.argv[2]) if len(sys.argv) > 2 else 11
assert not window(), "Close the isolated test window"
k = c.WinDLL("kernel32")
k.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, c.c_void_p, wt.DWORD]


class Memory(c.Structure):
    _fields_ = [("cb", wt.DWORD), ("faults", wt.DWORD), ("peak", c.c_size_t),
                ("working_set", c.c_size_t), ("pool", c.c_size_t * 6), ("private", c.c_size_t)]


def run(root, binary):
    env = dict(os.environ, BLOOD_DM_HOME=str(root))
    start = time.perf_counter_ns()
    proc = subprocess.Popen([binary], env=env)
    try:
        while True:
            w = window()
            if (w and u.IsWindowVisible(w) and ctrl(121) and
                    (u.IsWindowVisible(ctrl(301)) or u.IsWindowVisible(ctrl(104)))):
                u.SendMessageW(w, 0, 0, 0)
                break
            if time.perf_counter_ns() - start > 4_000_000_000:
                raise RuntimeError(f"No window, exit={proc.poll()}")
            time.sleep(0.0005)
        ms = (time.perf_counter_ns() - start) / 1e6
        time.sleep(.19)
        stats = Memory()
        stats.cb = c.sizeof(stats)
        assert k.K32GetProcessMemoryInfo(proc._handle, c.byref(stats), stats.cb)
        return ms, stats.working_set / 1048576, stats.private / 1048576
    finally:
        if proc.poll() is None:
            close(proc)


with tempfile.TemporaryDirectory(prefix="blood-startup-") as tmp:
    base = Path(tmp)
    builds = [exe]
    if len(sys.argv) > 3:
        builds.append(Path(sys.argv[3]).resolve())
    assert count > 0 and len(set(builds)) == len(builds)
    results = {binary: [] for binary in builds}
    def launch_once(binary):
        (base / "queue.json").write_text(json.dumps(dict(folder=str(base), chosen=True, neutral=False, classic=True)))
        return run(base,binary)
    for binary in builds:
        print(binary.name, "warm-up %.2f ms, %.2f MiB resident, %.2f MiB private" % launch_once(binary))
    for i in range(count):
        for binary in (builds if i%2 == 0 else reversed(builds)):
            results[binary].append(launch_once(binary))
    for binary, values in results.items():
        times = [v[0] for v in values]
        print(binary.name, "launch times (ms)", ", ".join(f"{t:.2f}" for t in times))
        print("Median %.2f ms, p95 %.2f ms, median working set %.2f MiB, private %.2f MiB, exe %d bytes" %
              (statistics.median(times), sorted(times)[math.ceil(.95 * count) - 1],
               statistics.median(v[1] for v in values), statistics.median(v[2] for v in values), binary.stat().st_size))
