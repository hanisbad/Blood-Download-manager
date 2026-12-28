r"""Run unmodified MDM's labserver and alternate isolated Windows transfer clients.

Example: py -B tests/engine_race.py --lab PATH\labserver.exe --mdm PATH\misterdownloadmanager.exe
  --blood dist\BloodDM.exe --runs 7 --connections 8 --output results.json
Clients see identical deterministic content. No installer or changes to associations.
"""
import argparse
import contextlib
import ctypes as c
from ctypes import wintypes as wt
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import socket
import statistics
import struct
import subprocess
import tempfile
import time
import urllib.request

from large_compare import FILETIME, MEMORY_COUNTERS

CLOCK = time.perf_counter
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def sha(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@contextlib.contextmanager
def laboratory(exe, root):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host = "127.0.0.1:%d" % sock.getsockname()[1]
    base = "http://" + host
    log = root / "server.jsonl"
    server = subprocess.Popen([exe, "--bind", host, "--log-file", log], cwd=root,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        until = CLOCK() + 15
        while True:
            if server.poll() is not None:
                raise RuntimeError(server.stderr.read().decode(errors="replace"))
            try:
                with opener.open(base + "/gen/1/ready", timeout=1) as data:
                    assert len(data.read()) == 1
                break
            except OSError:
                if CLOCK() >= until:
                    raise
                time.sleep(.03)
        yield base, log
    finally:
        if server.poll() is None:
            server.terminate()
        server.wait(timeout=10)
        server.stderr.close()


def process_cost(proc):
    # Windows retains the final counters until Popen releases the process handle.
    handle = wt.HANDLE(int(proc._handle))
    times = (FILETIME * 4)()
    memory = MEMORY_COUNTERS()
    memory.cb = c.sizeof(memory)
    cpu = peak = None
    if c.windll.kernel32.GetProcessTimes(handle, *(c.byref(x) for x in times)):
        cpu = round(sum((x.high << 32) + x.low for x in times[2:]) / 10000, 2)
    if c.windll.psapi.GetProcessMemoryInfo(handle, c.byref(memory), memory.cb):
        peak = memory.peak_working_set
    return cpu, peak


@contextlib.contextmanager
def desktops(names, root, base, args):
    """Prime both real front ends with isolated profiles outside the timer."""
    if not args.desktop:
        yield
        return
    from host import send
    from windows import launch, choose, wait, close, window
    assert not window(), "another isolated Blood test window is active"
    home = root / "blood-data"
    home.mkdir()
    settings = dict(chosen=True, classic=True, folder=str(root))
    if args.connections:
        settings["limit"] = args.connections
    (home / "queue.json").write_text(json.dumps(settings), encoding="utf-8")
    env = dict(os.environ, MDM_DATA_DIR=str(root / "mdm-data"))
    mdm = subprocess.Popen([names["MDM"]], env=env, cwd=root)
    try:
        blood = launch(names["Blood"], home)
        try:
            time.sleep(3)
            assert mdm.poll() is None
            name = "prepare-mdm.bin"
            subprocess.run([names["MDM"], "/d", f"{base}/gen/4096/{name}", "/p", root, "/f", name, "/n"],
                           env=env, cwd=root, timeout=15, check=True)
            wait(lambda: (root / name).is_file() and (root / name).stat().st_size == 4096, 15)
            (root / name).unlink()
            name = "prepare-blood.bin"
            assert send(names["Blood"], home, {"op": "download", "url": f"{base}/gen/4096/{name}",
                                               "name": name, "size": 4096})
            choose(root, remember=True)
            wait(lambda: (root / name).is_file() and (root / name).stat().st_size == 4096, 15)
            (root / name).unlink()
            yield
        finally:
            if blood.poll() is None:
                close(blood)
    finally:
        if mdm.poll() is None:
            try:
                subprocess.run([names["MDM"], "/exit"], env=env, cwd=root, timeout=10)
                mdm.wait(timeout=10)
            except subprocess.TimeoutExpired:
                mdm.terminate()
                mdm.wait(timeout=10)


def run_one(app, exe, base, log, folder, idx, size, expected, args):
    is_mdm = app == "MDM"
    label = f"d{idx:03}"
    name = label + ".bin"
    path = folder / name
    assert not path.exists()
    query = "seed=17" + ("&" + args.faults if args.faults else "")
    url = f"{base}/gen/{size}/{name}?{query}"
    cmd = ([exe, "--cli", "get", "--json", url, "-o", path] if is_mdm
           else [exe, "--get", url, path])
    frame = b""
    if args.desktop:
        if is_mdm:
            cmd = [exe, "/d", url, "/p", folder, "/f", name, "/n"]
        else:
            from host import EXTENSION
            cmd = [exe, EXTENSION, "--parent-window=0"]
            data = json.dumps(dict(op="download", url=url, name=name, size=size)).encode()
            frame = struct.pack("<I", len(data)) + data
    elif args.connections:
        cmd += ["--connections", str(args.connections)] if is_mdm else [str(args.connections)]
    env = dict(os.environ, MDM_DATA_DIR=str(folder / "mdm-data"),
               BLOOD_DM_HOME=str(folder / "blood-data"))
    offset = log.stat().st_size
    t = CLOCK()
    with opener.open(f"{base}/gen/1/cal-{label}", timeout=4) as r:
        r.read()
    local = (CLOCK() + t) / 2
    with (folder / "client.log").open("w+b") as out:
        start = CLOCK()
        proc = subprocess.Popen(cmd, env=env, cwd=folder, creationflags=subprocess.CREATE_NO_WINDOW,
                                stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.PIPE if frame else subprocess.DEVNULL)
        finish = None
        try:
            if frame:
                proc.stdin.write(frame)
                proc.stdin.close()
            while CLOCK() - start <= args.timeout:
                try:
                    if path.stat().st_size == size:
                        finish = CLOCK()
                        break
                except FileNotFoundError:
                    pass
                if proc.poll() is not None and (not args.desktop or proc.returncode != 0):
                    if path.exists() and path.stat().st_size == size:
                        finish = CLOCK()
                    break
                time.sleep(.001)
            if finish is None and (proc.poll() is None or proc.returncode == 0):
                raise TimeoutError((app, args.timeout))
            code = proc.wait(timeout=15)
            exit_time = CLOCK()
            cpu, peak = process_cost(proc)
            out.seek(0)
            raw = out.read()
            stdout = raw.decode(errors="replace")
            if frame:
                assert len(raw) >= 4 and struct.unpack("<I", raw[:4])[0] == len(raw) - 4
                assert json.loads(raw[4:])["accepted"]
            if code or finish is None:
                raise RuntimeError((app, code, stdout[-950:]))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
    # A fast rename alone never qualifies for a successful sample.
    got = sha(path)
    if got != expected:
        raise RuntimeError(f"{app} hash mismatch {got}")
    path.unlink()
    time.sleep(.18)
    with log.open("rb") as records:
        records.seek(offset)
        entries = [json.loads(line) for line in records if line.strip()]
    cal = next(e for e in entries if e["path"].endswith("/cal-" + label))
    requests = [e for e in entries if e["path"].endswith("/" + name)]
    if not requests:
        raise RuntimeError((app, entries))
    if args.trace:
        for e in requests:
            print(f"  {app} {e['t_start_ms']-cal['t_start_ms']:5} {e['t_end_ms']-cal['t_start_ms']:5} "
                  f"{e.get('status')} {str(e.get('range')):26} {e['bytes_sent']:10} {e.get('outcome','')}")
    first, last = (min(e["t_start_ms"] for e in requests), max(e["t_end_ms"] for e in requests))
    startup = (local-start)*1000 + first-cal["t_start_ms"]
    elapsed = (finish-start)*1000
    sent = sum(e["bytes_sent"] for e in requests if e["method"] == "GET")
    result = dict(app=app, elapsed_ms=round(elapsed,3), exit_ms=round((exit_time-start)*1000,3),
                  startup_ms=round(startup,2), wire_ms=last-first, finish_ms=round(elapsed-startup-(last-first),2),
                  cpu_ms=cpu, peak_bytes=peak, connections=len({e["peer"] for e in requests}),
                  requests=len(requests), body_sent=sent, sha256=got)
    if args.desktop:
        # Process counters would cover only the short-lived handoff executable.
        result.pop("exit_ms")
        result.update(cpu_ms=None, peak_bytes=None)
    elif not is_mdm:
        result.update({k: int(v) for v,k in re.findall(r"(\d+) (writes|retries|peak requests|disk_ms|final_ms)", stdout)})
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--lab", type=Path, required=True)
    p.add_argument("--mdm", type=Path)
    p.add_argument("--blood", type=Path, required=True)
    p.add_argument("--before", type=Path)
    p.add_argument("--desktop", action="store_true", help="use already-running desktops with isolated profiles")
    p.add_argument("--candidate", action="append", default=[], metavar="LABEL=FILE",
                   help="add an experimental Blood build using the same --get interface")
    p.add_argument("--runs", type=int, default=7)
    p.add_argument("--warmups", type=int, default=1)
    p.add_argument("--connections", type=int, default=8, help="0 uses each app's default")
    p.add_argument("--size", type=int, default=1 << 30, help="bytes")
    p.add_argument("--faults", default="")
    p.add_argument("--timeout", type=int, default=120)
    p.add_argument("--trace", action="store_true", help="print request timing, ranges and status")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.desktop and (not args.mdm or args.connections not in (0,8) or args.before or args.candidate):
        p.error("--desktop requires --mdm and 8 connections or defaults, with no extra candidates")
    assert args.runs > 0 and args.size > 0 and 0 <= args.connections <= 32
    names = {"Blood": args.blood.resolve()}
    if args.mdm:
        names["MDM"] = args.mdm.resolve()
    if args.before:
        names["Previous"] = args.before.resolve()
    for option in args.candidate:
        name, sep, file = option.partition("=")
        if not sep or not name or name in names or name == "MDM" or not Path(file).is_file():
            p.error("Each --candidate needs a unique label and executable")
        names[name] = Path(file).resolve()
    report = dict(start=datetime.now(timezone.utc).isoformat(timespec="seconds"), size=args.size,
                  platform=platform.platform(), processor=platform.processor(), threads=os.cpu_count(),
                  desktop=args.desktop, connections=args.connections, seed=17, faults=args.faults,
                  lab_sha256=sha(args.lab), binaries={n:sha(f) for n,f in names.items()}, samples=[])
    with tempfile.TemporaryDirectory(prefix="blood-mdm-") as directory:
        root = Path(directory)
        with laboratory(args.lab.resolve(), root) as (base, log), desktops(names, root, base, args):
            with opener.open(f"{base}/gen/{args.size}/reference.bin?seed=17", timeout=60) as response:
                assert int(response.headers["Content-Length"]) == args.size
                expected = hashlib.file_digest(response, "sha256").hexdigest()
            report["reference_sha256"] = expected
            print(f"{args.size:,} bytes | {expected}", flush=True)
            for round_num in range(-args.warmups, args.runs):
                shift = round_num % len(names)
                order = list(names)[shift:] + list(names)[:shift]
                for n in order:
                    idx = len(report["samples"])
                    if args.faults:
                        # labserver counts requests globally. Give both clients
                        # the same fault phase and rotate that phase per pair.
                        # Server startup and priming are outside the timer.
                        run_dir = root / f"origin-{idx}"
                        run_dir.mkdir()
                        with laboratory(args.lab.resolve(), run_dir) as (host, journal):
                            phase = round_num % 6
                            for offset in range(phase):
                                with opener.open(f"{host}/gen/1/prime-{offset}", timeout=4) as data:
                                    data.read()
                            data = run_one(n,names[n],host,journal,root,idx,args.size,expected,args)
                            data["fault_phase"] = phase
                    else:
                        data = run_one(n,names[n],base,log,root,idx,args.size,expected,args)
                    data["round"] = round_num + 1
                    data["warmup"] = round_num < 0
                    report["samples"].append(data)
                    cpu = "" if args.desktop else f" | {data['cpu_ms']} ms CPU"
                    print(f"{round_num+1:2} {n:9} {data['elapsed_ms']:8.1f} ms{cpu} "
                          f"| {data['requests']} requests | {data['body_sent']:,} B sent", flush=True)
                    args.output.write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")
    assert not root.exists()
    medians = {}
    for n in names:
        values = [s for s in report["samples"] if not s["warmup"] and s["app"] == n]
        medians[n] = {k:statistics.median(s[k] for s in values)
                      for k,v in values[0].items() if type(v) in (int,float) and k != "round" and
                      all(s.get(k) is not None for s in values)}
        medians[n]["MiB_sec"] = round(args.size / 1048576 * 1000 / medians[n]["elapsed_ms"], 2)
    report["medians"] = medians
    args.output.write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")
    print(json.dumps(medians))


if __name__ == "__main__":
    main()
