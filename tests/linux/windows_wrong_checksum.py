#!/usr/bin/env python3
"""W1-6c: a wrong checksum must leave zero files (Windows; also runs on Linux).

Downloads the 256 MiB fixture with a deliberately wrong sha256 into an empty
destination folder. The command must exit 1, and that folder must still be empty:
no destination, no part file, no segment or journal file.
Usage: BDM_BIN=<binary> python tests/linux/windows_wrong_checksum.py
Exit 0 = pass. No retries.
"""
import hashlib, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BIN = os.environ.get("BDM_BIN")
if not BIN or not os.path.isfile(BIN):
    print("FAIL: set BDM_BIN"); sys.exit(2)
BIN = str(Path(BIN).resolve())
SIZE = 268435456
work = Path(tempfile.mkdtemp(prefix="bdm-badsha-"))
srv = None
fail = False

def entries(d):
    return sorted(str(p.relative_to(d)) for p in d.rglob("*"))

try:
    root, out, cwd, profile, temp = [work / n for n in ("root", "out", "cwd", "profile", "tmp")]
    for d in (root, out, cwd, profile, temp):
        d.mkdir()
    fixture = root / "fixture-256mib.bin"
    subprocess.run([sys.executable, str(HERE / "lib" / "make_fixture.py"), str(fixture), str(SIZE)], check=True)
    h = hashlib.sha256()
    with fixture.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    sha = h.hexdigest()
    bad = ("1" if sha[0] == "0" else "0") + sha[1:]

    srv = subprocess.Popen([sys.executable, str(HERE / "lib" / "range_server.py"), "--root", str(root)],
                           stdout=subprocess.PIPE, text=True)
    port = srv.stdout.readline().split()[1]
    url = "http://127.0.0.1:%s/fixture-256mib.bin" % port
    env = {**os.environ, "BLOOD_DM_HOME": str(profile), "TEMP": str(temp), "TMP": str(temp), "TMPDIR": str(temp)}

    # Positive control in a separate folder: the same server and fixture can be downloaded.
    control = work / "control"
    control.mkdir()
    cp = subprocess.run([BIN, "--get", url, str(control / "good.bin"), "8", sha],
                        cwd=cwd, env=env, capture_output=True, timeout=300)
    good = control / "good.bin"
    if cp.returncode != 0 or not good.is_file() or good.stat().st_size != SIZE:
        print("FAIL control download: exit", cp.returncode, (cp.stdout + cp.stderr).decode("utf8", "replace")[:500])
        fail = True
    else:
        hc = hashlib.sha256()
        with good.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                hc.update(chunk)
        if hc.hexdigest() != sha:
            print("FAIL control download: sha256 mismatch"); fail = True
        else:
            print("PASS control download")
    shutil.rmtree(control, ignore_errors=True)

    staging = lambda: sorted(
        str(Path(d.name)) + "/" + str(Path(dp) .relative_to(d) / name)
        for d in (cwd, profile, temp)
        for dp, dns, fns in os.walk(d)
        for name in dns + fns
        if name == "download.bin" or name.startswith(".blooddm-") or name.endswith((".part", ".segment"))
    )
    before = set(staging())
    try:
        p = subprocess.run([BIN, "--get", url, str(out / "download.bin"), "8", bad],
                           cwd=cwd, env=env, capture_output=True, timeout=300)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        rc = "timeout"
        print("FAIL wrong-checksum download timed out")
    left = entries(out)
    extra = sorted(set(staging()) - before)
    # Also catch any arbitrary new file in the working directory.
    for dp, dns, fns in os.walk(cwd):
        for name in fns:
            item = "cwd/" + str((Path(dp) / name).relative_to(cwd))
            if item not in extra:
                extra.append(item)
    print("wrong checksum: exit %s, destination-folder entries %d, staging files elsewhere %d" % (rc, len(left), len(extra)))
    for name in left:
        fp = out / name
        print("  out/" + name + ((" (%d bytes)" % fp.stat().st_size) if fp.is_file() else " (directory)"))
    for name in extra:
        print("  " + name)
    if rc != 1 or left or extra:
        fail = True
except Exception as e:
    print("FAIL:", e)
    fail = True
finally:
    if srv:
        srv.terminate()
        try: srv.wait(timeout=5)
        except subprocess.TimeoutExpired: srv.kill()
    shutil.rmtree(work, ignore_errors=True)

print("W1-6c WRONG CHECKSUM CLEANUP: " + ("FAIL" if fail else "PASS"))
sys.exit(1 if fail else 0)
