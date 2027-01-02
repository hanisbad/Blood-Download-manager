#!/usr/bin/env python3
"""W1-6b: concurrent positional writes (write_at) produce the correct file.

Behaviour check, independent of the I/O library:
- Starts N downloads at the same time (default 4), each a 256 MiB fixture fetched
  with 8 connections, so many segments are written at offsets in parallel.
- Each finished file must have the fixture's sha256 and size.
- Also runs one 32-connection download of the same fixture.

Works on Windows and Linux. Usage:
  BDM_BIN=<binary> python tests/linux/windows_write_at.py
Exit 0 = pass. No retries.
"""
import hashlib, os, subprocess, sys, tempfile, threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
BIN = os.environ.get("BDM_BIN")
if not BIN or not os.path.isfile(BIN):
    print("FAIL: set BDM_BIN"); sys.exit(2)
PARALLEL = int(os.environ.get("PARALLEL_DOWNLOADS", "4"))
SIZE = 268435456

work = Path(tempfile.mkdtemp(prefix="bdm-writeat-"))
root = work / "root"; out = work / "out"
root.mkdir(); out.mkdir()
subprocess.run([sys.executable, str(HERE / "lib" / "make_fixture.py"), str(root / "fixture-256mib.bin"), str(SIZE)], check=True)
sha = hashlib.sha256((root / "fixture-256mib.bin").read_bytes()).hexdigest()

srv = subprocess.Popen([sys.executable, str(HERE / "lib" / "range_server.py"), "--root", str(root)], stdout=subprocess.PIPE, text=True)
port = srv.stdout.readline().split()[1]
url = "http://127.0.0.1:%s/fixture-256mib.bin" % port
failures = []

def download(dest, conn, results, key):
    p = subprocess.run([BIN, "--get", url, str(dest), str(conn), sha], capture_output=True, timeout=600)
    results[key] = p.returncode

try:
    results = {}
    threads = []
    for i in range(PARALLEL):
        t = threading.Thread(target=download, args=(out / ("p%d.bin" % i), 8, results, i))
        threads.append(t)
    for t in threads: t.start()
    for t in threads: t.join()
    for i in range(PARALLEL):
        f = out / ("p%d.bin" % i)
        if results.get(i) != 0 or not f.exists():
            failures.append("parallel download %d exit %s" % (i, results.get(i))); continue
        got = hashlib.sha256(f.read_bytes()).hexdigest()
        if got != sha or f.stat().st_size != SIZE:
            failures.append("parallel download %d sha256 %s != %s" % (i, got, sha))
        else:
            print("PASS parallel download %d sha256 ok" % i)

    f = out / "conn32.bin"
    rc = subprocess.run([BIN, "--get", url, str(f), "32", sha], capture_output=True, timeout=600).returncode
    if rc != 0 or not f.exists() or hashlib.sha256(f.read_bytes()).hexdigest() != sha:
        failures.append("32-connection download failed (exit %s)" % rc)
    else:
        print("PASS 32-connection download sha256 ok")
finally:
    srv.terminate()
    import shutil; shutil.rmtree(work, ignore_errors=True)

for x in failures: print("FAIL:", x)
print("W1-6b CONCURRENT WRITE_AT: " + ("FAIL" if failures else "PASS"))
sys.exit(1 if failures else 0)
