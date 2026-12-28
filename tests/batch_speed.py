"""Time the same desktop workloads on one or more builds. Verify every output."""
import argparse
import json
from pathlib import Path
import statistics
import tempfile
import time

from large_compare import Origin, pattern_bytes, MIB
from windows import ROOT, close, command, launch, row, wait


def measure(exe, count, size, delay, connections):
    with Origin(size, latency_ms=delay) as server, tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        folder = home / "Downloads"
        folder.mkdir()
        jobs = [dict(id=i+1, url=f"{server.url}?file={i}", folder=str(folder),
                     name=f"{i}.dat", state="Paused") for i in range(count)]
        (home / "queue.json").write_text(json.dumps(dict(folder=str(folder), jobs=jobs,
                                                         chosen=True, classic=True, limit=connections)))
        proc = launch(exe, home)
        try:
            wait(lambda: all("Paused" in row(i) for i in range(count)))
            start = time.perf_counter()
            command(311)
            wait(lambda: all("Finished" in row(i) for i in range(count)), 70, .003)
            elapsed = time.perf_counter() - start
            data = pattern_bytes(0, size)
            for job in jobs:
                assert (folder / job["name"]).read_bytes() == data
            return round(1000 * elapsed), server.peak, server.requests
        finally:
            close(proc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builds", type=Path, nargs="*")
    parser.add_argument("--single", action="store_true", help="Only time the 64 MiB single-file case")
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    builds = [exe.resolve() for exe in args.builds] or [ROOT / "dist" / "BloodDM.exe"]
    workloads = [(12, MIB, 125, 1), (20, 1027, 0, 32), (8, 8*MIB, 0, 32), (1, 64*MIB, 0, 32)]
    for scenario in workloads[-1:] if args.single else workloads:
        samples = {exe: [] for exe in builds}
        for repeat in range(args.repeat):
            offset = repeat % len(builds)
            for exe in builds[offset:] + builds[:offset]:
                result = measure(exe, *scenario)
                samples[exe].append(result[0])
                print(exe.parent.name, scenario, "ms / peak / requests", result, flush=True)
        for exe in builds:
            print(exe.parent.name, scenario, "median ms", statistics.median(samples[exe]), flush=True)
