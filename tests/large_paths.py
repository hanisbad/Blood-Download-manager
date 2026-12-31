"""Exercise the real Add URL, pause, restart, retry and removal paths on Windows."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from large_compare import Origin, LargeFile, digest_for, pattern_bytes, MIB
from windows import (choose, click, close, command, ctrl, enter, launch, row,
                     u, wait, window)


class Observed(LargeFile):
    def do_GET(self):
        self.server.ranges.append((self.headers.get("Range"),self.headers.get("If-Range")))
        if self.server.header_delay:
            time.sleep(self.server.header_delay)
        if self.server.plain:
            del self.headers["Range"]
        super().do_GET()

    def send_header(self, key, value):
        if key == "ETag" and not self.server.tagged:
            return
        if key == "Content-Range" and self.server.bad_range:
            value = f"bytes 0-0/{self.server.size}"
        super().send_header(key, value)


def source(size, cap=0):
    s = Origin(size,cap=cap)
    s.ranges, s.plain, s.tagged, s.bad_range = [], False, True, False
    s.header_delay = 0
    s.RequestHandlerClass = Observed
    return s


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def checkpoints(exe, cases=("padded", "too-long", "changed", "wrong-tag", "grown",
                            "shrunk", "size-conflict", "bad-206", "bad-206-new-tag", "complete")):
    """Exercise final sector recovery and unsafe attempts to reuse a prefix."""
    size, prefix = 32*MIB + 79, 8*MIB
    rounded = (size + 4095) // 4096 * 4096
    digest = digest_for(size)
    for case in cases:
        remote_size = {"grown": size+8*MIB, "shrunk": size-16*MIB, "size-conflict": size+8*MIB}.get(case, size)
        written = size if case == "complete" else prefix
        with tempfile.TemporaryDirectory() as tmp, source(remote_size) as server:
            root = Path(tmp)
            server.plain = case == "changed"
            server.bad_range = case in ("bad-206", "bad-206-new-tag")
            if case == "complete":
                server.header_delay = 0.05  # Make elapsed time observable even without body reads.
            changed = case in ("changed", "wrong-tag", "grown", "shrunk", "bad-206-new-tag")
            tag = '"previous"' if changed else '"large-pattern-v1"'
            job = dict(id=91, name="saved.bin", url=server.url, folder=tmp, state="Paused",
                       done=0, total=0, elapsed_ms=400)
            (root/"queue.json").write_text(json.dumps(dict(folder=tmp, chosen=True, classic=True,
                                                           limit=1, jobs=[job])))
            (root/".blooddm-91.part.json").write_text(json.dumps(dict(id=91, tag=tag, size=size,
                                                                     aligned=True, written=[written])))
            with (root/".blooddm-91.part").open("wb") as file:
                # Deliberately wrong data must be discarded when reuse is unsafe.
                file.write(pattern_bytes(0,written) if case in ("padded", "complete") else bytes(written))
                file.truncate({"too-long": rounded+4096, "padded": rounded}.get(case, size))
            proc = launch(exe, root)
            try:
                wait(lambda: "Paused" in row())
                command(311)
                wait(lambda: "Finished" in row() or "Failed" in row(), 15)
                if case in ("too-long", "complete"):
                    assert server.ranges[0] == ("bytes=0-0", None), server.ranges
                else:
                    assert server.ranges[0] == (f"bytes={prefix}-{size-1}",tag), server.ranges
                if server.bad_range or case == "size-conflict":
                    assert "Failed" in row() and not (root/"saved.bin").exists()
                    print("PASS", case, "rejected a mismatched 206 without publishing", flush=True)
                    continue
                assert "Finished" in row(), row()
                assert sha(root/"saved.bin") == (digest if remote_size == size else digest_for(remote_size))
                if case == "padded":
                    assert len(server.ranges) == 1 and server.bytes_sent == size-prefix, server.ranges
                if case == "changed":
                    assert len(server.ranges) == 1 and server.bytes_sent == size
                if case in ("wrong-tag", "grown", "shrunk"):
                    assert server.ranges[1] == ("bytes=0-0", None), server.ranges
                if case == "complete":
                    assert len(server.ranges) == 1, server.ranges
                    saved = json.loads((root/"queue.json").read_text("utf8"))["jobs"][0]
                    assert saved["done"] == saved["total"] == size and saved["elapsed_ms"] > 400, saved
                assert not list(root.glob(".blooddm-*"))
                print("PASS", case, "verified start, resume and SHA-256", flush=True)
            finally:
                close(proc)


def active():
    data = row().split("\t")
    if len(data) > 6 and data[6] == "Failed":
        raise AssertionError(data)
    return len(data) > 6 and data[6] == "Downloading" and int(data[5]) >= 10


def select():
    assert u.SendMessageW(ctrl(121),0x186,0,0) != -1
    command(121 | (1 << 16))


def desktop(exe):
    size = 268435456 + 3691
    with tempfile.TemporaryDirectory(prefix="blood-large-ui-") as tmp, source(size,5*MIB) as server:
        root = Path(tmp)
        out = root / "destination"
        out.mkdir()
        profile = root / "queue.json"
        profile.write_text(json.dumps(dict(chosen=True,classic=True,folder=str(out),limit=8)))
        def settings():
            return json.loads(profile.read_text())
        proc = launch(exe,root)
        try:
            enter(server.url)
            choose(out)
            wait(active)
            t = time.perf_counter()
            click(305)
            wait(lambda: "Paused" in row())
            took = time.perf_counter()-t
            assert took < 3
            partial = next(out.glob("*.part"))
            journal = next(out.glob("*.part.json"))
            j = json.loads(journal.read_text())
            saved = sum(j['written'])
            assert j["aligned"] and 0 < saved < size and j["size"] == partial.stat().st_size == size
            assert settings()["jobs"][0]["done"] == saved
            assert not (out/"large.bin").exists()
            command(156)
            wait(lambda: settings()["limit"] == 16)
            close(proc)
            wait(lambda: server.active == 0)
            server.ranges.clear()
            server.cap = 0
            proc = launch(exe,root)
            wait(lambda: "Paused" in row())
            select()
            wait(lambda: u.IsWindowEnabled(ctrl(304)))
            click(304)
            wait(lambda: "Finished" in row() or "Failed" in row(),25)
            assert "Finished" in row(), row()
            assert server.ranges and server.ranges[0][0] != "bytes=0-0"
            wanted = []
            for value,validator in server.ranges:
                assert validator == j["tag"]
                m = re.fullmatch(r"bytes=(\d+)-(\d+)",value)
                assert m, value
                wanted.append((int(m[1]),int(m[2])+1))
            n = len(j["written"])
            boundaries = [((size//n)*i+min(size%n,i))//4096*4096 for i in range(n)] + [size]
            wanted.extend((boundaries[i],boundaries[i]+v) for i,v in enumerate(j["written"]) if v)
            offset = 0
            for begin,end in sorted(wanted):
                assert offset == begin and end > begin, (offset,begin,end)
                offset = end
            assert offset == size
            target = out/"large.bin"
            assert sha(target) == digest_for(size)
            assert not list(out.glob(".blooddm-*"))
            print(f"PASS stop in {took*1000:.0f} ms, restart 8 to 16, reused {saved} bytes, disjoint ranges, odd tail SHA-256")
            server.cap = 4*MIB
            enter(server.url)
            choose(out,remember=True)
            wait(active)
            click(307)
            wait(lambda: u.IsWindowVisible(ctrl(382)))
            click(382)
            wait(lambda: not u.IsWindowVisible(ctrl(381)))
            wait(active)
            click(307)
            wait(lambda: u.IsWindowVisible(ctrl(381)))
            click(381)
            wait(lambda: len(settings()["jobs"]) == 1 and not list(out.glob(".blooddm-*")))
            assert list(out.iterdir()) == [target] and sha(target) == digest_for(size)
            print("PASS active cancel, keep choice, partial cleanup, existing file unchanged")
        finally:
            if proc.poll() is None:
                close(proc)
    assert not root.exists()


def cli(exe):
    size = 64*MIB + 13
    expected = digest_for(size)
    with tempfile.TemporaryDirectory(prefix="blood-large-cli-") as tmp, source(size) as server:
        root = Path(tmp)
        target = root / "odd.dat"
        for name,plain,tagged,cap,checksum in [
            ("ranges", False, True, 8, ""),
            ("no tag",False, False, 8,""),
            ("plain",True, False, 8,""),
            ("explicit one",False, True, 1,""),
            ("digest",False, False, 16,expected),
            ("wrong digest",False, True, 8,"0"*64),
        ]:
            server.plain,server.tagged = plain,tagged
            server.ranges.clear()
            cmd = [exe,"--get",server.url,target,str(cap)]
            if checksum:
                cmd.append(checksum)
            p = subprocess.run(cmd,env=dict(os.environ,BLOOD_DM_HOME=tmp),cwd=tmp,
                               capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
            if name == "wrong digest":
                assert p.returncode == 1 and not target.exists() and b"SHA-256" in p.stdout,p.stdout
            else:
                assert not p.returncode and target.stat().st_size == size and sha(target) == expected, p.stdout
                target.unlink()
            if name in ("no tag","plain","explicit one"):
                assert len(server.ranges)==1,server.ranges
            assert not list(root.glob(".blooddm-*"))
            print("PASS",name,p.stdout.decode().strip())


if __name__ == "__main__":
    exe = Path(sys.argv[1]).resolve()
    if "--desktop" not in sys.argv:
        cli(exe)
    if "--cli" not in sys.argv:
        checkpoints(exe)
        desktop(exe)
