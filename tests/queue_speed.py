"""Time the interval from Resume all to the final visible, byte-checked result."""
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time

from transfers import BODY, Origin
from windows import ROOT, command, close, launch, row, wait

exe = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe"
count = 10
times = []
with Origin() as server:
    for repeat in range(3):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder = home / "Downloads"
            folder.mkdir()
            jobs = [dict(id=i+1, url=f"{server.url}/tiny/small-{i}.dat", folder=str(folder),
                         name=f"small-{i}.dat", state="Paused") for i in range(count)]
            (home / "queue.json").write_text(json.dumps(dict(folder=str(folder), jobs=jobs, limit=32)))
            proc = launch(exe, home)
            try:
                wait(lambda: all("Paused" in row(i) for i in range(count)))
                start = time.perf_counter()
                command(311)
                wait(lambda: all("Finished" in row(i) for i in range(count)), 30, .002)
                times.append(time.perf_counter() - start)
                for job in jobs:
                    assert (folder / job["name"]).read_bytes() == BODY[:1027]
                print(f"{count} files in {times[-1]:.3f} s", flush=True)
            finally:
                close(proc)
print(f"Median for {count} queued files {statistics.median(times):.3f} s")
