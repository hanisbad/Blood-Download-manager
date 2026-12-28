"""Compare installed IDM and Blood against the same local, verifiable file."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import statistics
import subprocess
import tempfile
import time

from transfers import BODY, DIGEST, MIB, Origin, ROOT


def installed_idm():
    for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        if key in os.environ:
            path = Path(os.environ[key]) / "Internet Download Manager" / "IDMan.exe"
            if path.is_file():
                return path
    return None


def ready(file):
    try:
        if file.stat().st_size == len(BODY):
            with file.open("rb") as stream:
                return hashlib.file_digest(stream, "sha256").hexdigest() == DIGEST
    except (FileNotFoundError, PermissionError):
        pass
    return False


def measure(name, exe, folder, profile, cap, timeout, streams):
    # Isolate late retries and connection counters by using a fresh port per run.
    with Origin(streams) as server:
        file = folder / ("speed-" + secrets.token_hex(6) + ".bin")
        url = f"{server.url}/{profile}/{file.name}"
        if name == "IDM":
            cmd = [exe, "/d", url, "/p", folder, "/f", file.name, "/n"]
        else:
            cmd = [exe, "--get", url, file, str(cap)]
        start = time.perf_counter()
        app = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # IDM can hand off the URL and exit. A preallocated file is not completion.
        # Timestamp the first successful check *before* reading the file for hashing.
        while True:
            seconds = time.perf_counter() - start
            if ready(file):
                break
            if app.poll() and name != "IDM":
                raise RuntimeError(f"{name} failed with exit code {app.returncode}")
            if seconds > timeout:
                raise TimeoutError(f"{name}: no verified output after {timeout:g}s, "
                                   f"{len(server.requests)} HTTP requests, peak {server.peak}. "
                                   "Check for setup, download or security prompts.")
            time.sleep(.003)
        if name != "IDM" and app.wait(timeout=5):
            raise RuntimeError(f"{name} exited with an error")
        result = dict(app=name, seconds=round(seconds, 5),
                      MiB_s=round(len(BODY) / MIB / seconds, 3),
                      server_seconds=round(server.last_write - server.first_get, 5),
                      peak=server.peak, requests=len(server.requests), sha256_ok=True)
        print(f"{profile} {name}: {seconds:.4f}s  {result['MiB_s']:.2f} MiB/s  "
              f"{server.peak} peak responses  SHA-256 OK", flush=True)
        file.unlink(missing_ok=True)
        return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blood", type=Path, default=ROOT / "dist" / "BloodDM.exe")
    p.add_argument("--previous", type=Path, help="Also run the previous Blood build")
    p.add_argument("--cap", type=int, choices=range(1, 33), default=32)
    idm = p.add_mutually_exclusive_group()
    idm.add_argument("--idm", type=Path, default=installed_idm())
    idm.add_argument("--blood-only", action="store_true")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--streams", type=int, default=0,
                   help="Limit simultaneous response bodies server-side (0 = no limit)")
    p.add_argument("--timeout", type=float, default=35)
    p.add_argument("--profile", choices=("range", "bench", "both"), default="both",
                   help="range = unrestricted, bench = 4 MiB/s per response")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.runs < 1:
        p.error("At least one run is required")
    apps = {"Blood": args.blood.resolve()}
    if args.previous:
        apps["Previous"] = args.previous.resolve()
    if not args.blood_only:
        if not args.idm or not args.idm.is_file():
            p.error("Install IDM first, give --idm PATH, or explicitly select --blood-only.")
        apps["IDM"] = args.idm.resolve()
    report = dict(bytes=len(BODY), sha256=DIGEST, blood_cap=args.cap, server_stream_limit=args.streams,
                  runs=args.runs, profiles={})
    with tempfile.TemporaryDirectory() as tmp:
        for profile in (["bench", "range"] if args.profile == "both" else [args.profile]):
            trials = []
            for i in range(args.runs):
                order = list(apps)
                if i % 2:
                    order.reverse()
                for name in order:
                    trial = measure(name, apps[name], Path(tmp), profile, args.cap, args.timeout, args.streams)
                    trials.append(trial)
            median = {name: statistics.median(t["MiB_s"] for t in trials if t["app"] == name)
                      for name in apps}
            print(f"{profile} median MiB/s {median}", flush=True)
            report["profiles"][profile] = dict(median_MiB_s=median, trials=trials)
            if args.output:
                args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
