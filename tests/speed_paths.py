"""Exercise slow and stalled HTTP responses, saved partial files and batch naming via the desktop."""
import argparse
import json
from pathlib import Path
import re
import statistics
import tempfile
import time

from large_compare import LargeFile, MIB, Origin, pattern_bytes
from windows import ROOT, choose, click, close, command, ctrl, launch, row, set_text, u, wait


class Remote(LargeFile):
    def do_GET(self):
        request = self.headers.get("Range")
        with self.server.lock:
            self.server.log.append((self.path, request, self.headers.get("If-Range")))
        # Delay headers themselves. Delaying the body alone misses setup costs.
        if self.server.header_ms:
            time.sleep(self.server.header_ms / 1000)
        if self.server.stall and request == "bytes=0-":
            size = self.server.size
            self.send_response(206)
            self.send_header("ETag", '"large-pattern-v1"')
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Range", f"bytes 0-{size-1}/{size}")
            self.end_headers()
            self.wfile.write(pattern_bytes(0, MIB))
            # Pause mid-response. A replacement request can still make progress.
            self.connection.settimeout(5)
            try:
                self.connection.recv(1)
            except TimeoutError:
                for offset in range(MIB, size, MIB):
                    self.wfile.write(pattern_bytes(offset, MIB))
            self.close_connection = True
            return
        super().do_GET()


def verify_resume(requests, size, saved, allow_probe=False):
    for path in {item[0] for item in requests}:
        group = [(r, tag) for url, r, tag in requests if url == path]
        if allow_probe and group[0] == ("bytes=0-0", None):
            group = group[1:]
        ranges = []
        for request, tag in group:
            assert tag == '"large-pattern-v1"'
            match = re.fullmatch(r"bytes=(\d+)-(\d+)", request)
            assert match, request
            ranges.append((int(match[1]), int(match[2])+1))
        cursor = saved
        for start, end in sorted(ranges):
            assert start == cursor and end > start, ranges
            cursor = end
        assert cursor == size


def batch_names(exe, count=32):
    """Submit through the folder prompt, then again using the remembered destination."""
    size = 1027
    with Origin(size) as server, tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        folder = home / "Downloads"
        folder.mkdir()
        (folder / "large.bin").write_bytes(b"original")
        (folder / "large (2).bin").write_bytes(b"existing")
        proc = launch(exe, home)
        try:
            elapsed = 0
            for phase in range(2):
                command(2300)
                wait(lambda: u.IsWindowVisible(ctrl(230)))
                set_text(230, "\r\n".join(f"{server.url}?file={phase*count+i}" for i in range(count)))
                start = time.perf_counter()
                click(231)
                if phase == 0:
                    wait(lambda: u.IsWindowVisible(ctrl(194)))
                    choose(remember=True)
                total = (phase+1)*count
                wait(lambda: len(list(folder.glob("large*.bin"))) == total+2, 45, .01)
                wait(lambda: all("Finished" in row(i) for i in range(count)), 20, .01)
                elapsed += time.perf_counter()-start
                jobs = json.loads((home / "queue.json").read_text("utf8"))["jobs"]
                assert len(jobs) == total and all(job["state"] == "Finished" for job in jobs)
                assert len({job["name"].lower() for job in jobs}) == total
                assert not list(folder.glob(".blooddm-*"))
                assert (folder / "large.bin").read_bytes() == b"original"
                assert (folder / "large (2).bin").read_bytes() == b"existing"
                for i in range(1, total+2):
                    if i != 2:
                        assert (folder / f"large ({i}).bin").read_bytes() == pattern_bytes(0, size)
            ms = round(elapsed*1000)
            print("names", exe.parent.name, ms, "ms,", server.requests, "requests", flush=True)
            return ms, server.requests
        finally:
            close(proc)


def measure(exe, case, allow_probe=False):
    if case == "names":
        return batch_names(exe)
    count, size, delay, rate = {
        "headers": (1, 32*MIB, 550, 4),
        "resume": (4, 16*MIB, 90, 0),
        "stall": (1, 64*MIB, 0, 8),
        "shared": (8, 8*MIB, 70, 3),
    }[case]
    with Origin(size, cap=rate*MIB) as server, tempfile.TemporaryDirectory() as tmp:
        server.log = []
        server.header_ms = delay
        server.stall = case == "stall"
        server.RequestHandlerClass = Remote
        home = Path(tmp)
        folder = home / "Downloads"
        folder.mkdir()
        jobs = []
        for i in range(1, count+1):
            jobs.append(dict(id=i, url=f"{server.url}?file={i}", folder=str(folder),
                             name=f"{i}.dat", state="Paused"))
            if case == "resume":
                part = folder / f".blooddm-{i}.part"
                with part.open("wb") as f:
                    f.write(pattern_bytes(0, size//4))
                    f.truncate(size)
                journal = dict(id=i, tag='"large-pattern-v1"', size=size,
                               written=[size//32]*8 + [0]*24)
                part.with_suffix(".part.json").write_text(json.dumps(journal))
        (home / "queue.json").write_text(json.dumps(dict(folder=str(folder), jobs=jobs,
                                                         chosen=True, classic=True, limit=32)))
        proc = launch(exe, home)
        try:
            wait(lambda: all("Paused" in row(i) for i in range(count)))
            start = time.perf_counter()
            command(311)
            wait(lambda: all("Finished" in row(i) for i in range(count)), 45, .005)
            elapsed = round((time.perf_counter()-start)*1000)
            data = pattern_bytes(0, size)
            for job in jobs:
                assert (folder / job["name"]).read_bytes() == data
            assert not list(folder.glob(".blooddm-*"))
            if case == "resume":
                assert len({r[0] for r in server.log}) == count
                verify_resume(server.log, size, size//4, allow_probe)
            print(case, exe.parent.name, elapsed, "ms,", len(server.log), "requests", flush=True)
            return elapsed, len(server.log)
        finally:
            close(proc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builds", type=Path, nargs="*", help="List baselines first and the new build last")
    parser.add_argument("--repeat", type=int, default=1)
    scenarios = ["headers", "resume", "stall", "shared", "names"]
    parser.add_argument("--case", choices=scenarios)
    args = parser.parse_args()
    builds = [p.resolve() for p in args.builds] or [ROOT / "dist" / "BloodDM.exe"]
    for name in [args.case] if args.case else scenarios:
        samples = {exe: [] for exe in builds}
        for trial in range(args.repeat):
            offset = trial % len(builds)
            for exe in builds[offset:] + builds[:offset]:
                duration, requests = measure(exe, name, exe != builds[-1])
                samples[exe].append(duration)
                if name == "resume" and exe == builds[-1]:
                    assert requests <= 20, requests
        for exe in builds:
            print(name, exe.parent.name, "median", statistics.median(samples[exe]), "ms", flush=True)
