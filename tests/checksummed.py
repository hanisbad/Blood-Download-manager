"""Live HTTP tests for servers that support ranges but omit ETag and Last-Modified."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from transfers import BODY, DIGEST, File, Origin, ROOT
from windows import action, choose, close, enter, launch_folio as launch, row, text, wait

EXPECTED = base64.b64encode(bytes.fromhex(DIGEST)).decode("ascii")


class Checksummed(File):
    def do_GET(self):
        mode = self.path.split("/")[1]
        query = self.headers.get("Range", "")
        self.server.requests.append((mode, query, self.headers.get("If-Range")))
        if mode == "whole":
            query = ""
        match = re.fullmatch(r"bytes=(\d+)-(\d*)", query)
        start, end = (int(match[1]), int(match[2] or len(BODY)-1)) if match else (0, len(BODY)-1)
        end = min(end, len(BODY)-1)
        self.send_response(206 if query else 200)
        self.send_header("Content-Length", str(end-start+1))
        if query:
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(BODY)}")
        if mode in ("ok", "bad", "pause", "rotate", "whole"):
            d = EXPECTED if self.server.version == 1 else base64.b64encode(hashlib.sha256(BODY[::-1]).digest()).decode()
            self.send_header("Repr-Digest", f"sha-256=:{d}:")
        elif mode == "partial":
            self.send_header("Content-Digest", f"sha-256=:{EXPECTED}:")
        elif mode == "malformed":
            self.send_header("Repr-Digest", "sha-256=:YQ==:")
        self.end_headers()
        data = BODY if self.server.version == 1 else BODY[::-1]
        for off in range(start, end+1, 65536):
            block = data[off:min(off+65536, end+1)]
            if mode == "bad" and off == start and start > 0:
                block = bytes([block[0] ^ 1]) + block[1:]
            if mode in ("pause", "rotate") and end > 8191:
                time.sleep(.075)
            self.wfile.write(block)


def cli(exe, root, server):
    for mode in ("ok", "explicit", "bad", "malformed", "partial", "none"):
        server.requests.clear()
        file = root / f"{mode}.bin"
        cmd = [exe, "--get", f"{server.url}/{mode}", file, "8"]
        if mode == "explicit":
            cmd.append(DIGEST)
        proc = subprocess.run(cmd, capture_output=True, timeout=20)
        print(mode, proc.stdout.decode().strip(), len(server.requests), "requests")
        if mode == "bad":
            assert proc.returncode == 1 and not file.exists() and b"SHA-256" in proc.stdout
        else:
            assert proc.returncode == 0 and file.read_bytes() == BODY
            file.unlink()
        assert not list(root.glob("*.part*"))
        assert all(not r[2] for r in server.requests)
        if mode in ("ok", "explicit", "bad"):
            assert len(server.requests) > 2 and all(r[1] for r in server.requests)
        else:
            assert len(server.requests) == 1 and server.requests[0][1] == "bytes=0-"


def pending_checks(exe, server):
    # Model a restart with a full-length staged file and a pending check. Only
    # a current proof can identify it and the bytes must always be rehashed.
    for scenario in ("probe", "whole", "tampered", "changed", "no-proof"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mode = {"whole":"whole", "no-proof":"none"}.get(scenario,"ok")
            server.version = 2 if scenario == "changed" else 1
            server.requests.clear()
            entry = dict(id=91,name="checked.bin",url=f"{server.url}/{mode}/checked.bin",
                         folder=str(root),done=0,total=0,elapsed_ms=400,state="Paused")
            (root/"queue.json").write_text(json.dumps(dict(chosen=True,classic=False,
                                                          folder=str(root),jobs=[entry])))
            partial = root/".blooddm-91.part"
            marker = root/".blooddm-91.part.json"
            final = root/entry["name"]
            partial.write_bytes(BODY if scenario not in ("tampered","no-proof") else
                                bytes([BODY[0] ^ 1]) + BODY[1:])
            marker.write_text(json.dumps(dict(id=91,size=len(BODY),digest=DIGEST)))
            proc = launch(exe,root)
            try:
                wait(lambda:"Paused" in row())
                action()
                if scenario == "tampered":
                    wait(lambda:"Failed" in row())
                    assert not final.exists() and not marker.exists(), row()
                    assert len(server.requests) == 1, server.requests
                    action()
                wait(lambda:"Finished" in row() or "Failed" in row(),20)
                assert "Finished" in row(), row()
                assert server.requests[0][1] == "bytes=0-0", server.requests
                if scenario in ("probe","whole"):
                    assert len(server.requests) == 1, server.requests
                    job = json.loads((root/"queue.json").read_text("utf8"))["jobs"][0]
                    assert job["done"] == job["total"] == len(BODY) and job["elapsed_ms"] > 400, job
                else:
                    assert len(server.requests) > 1, server.requests
                assert final.read_bytes() == (BODY[::-1] if scenario=="changed" else BODY)
                assert not marker.exists() and not partial.exists()
                print("Verified pending check",scenario,len(server.requests),"requests")
            finally:
                close(proc)
    server.version = 1


def desktop(exe, server):
    for mode in ("pause", "rotate"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proc = launch(exe, root)
            try:
                server.version = 1
                enter(f"{server.url}/{mode}/package.bin")
                choose()
                wait(lambda: "%" in row() and "of" in text(124))
                action()
                wait(lambda: "Paused" in row())
                close(proc)
                journal = json.loads(next((root / "Downloads").glob("*.part.json")).read_text())
                assert journal["tag"] == "sha256:" + DIGEST
                saved = sum(journal["written"])
                assert 0 < saved < len(BODY)
                if mode == "rotate":
                    server.version = 2
                proc = launch(exe, root)
                server.requests.clear()
                action()
                wait(lambda: "finished" in text(125), timeout=20)
                target = root / "Downloads" / "package.bin"
                assert target.read_bytes() == (BODY if mode == "pause" else BODY[::-1])
                assert not list(target.parent.glob("*.part*"))
                total = sum(int(r[1].split("-")[1])-int(r[1].split("-")[0].split("=")[1])+1
                            for r in server.requests if r[1] and r[1] != "bytes=0-0")
                assert total == len(BODY) - (saved if mode == "pause" else 0), (total, saved)
                print(mode, "checkpoint bytes", saved, "requested", total, "all bytes verified")
            finally:
                if proc.poll() is None:
                    close(proc)


if __name__ == "__main__":
    exe = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe"
    with Origin() as host, tempfile.TemporaryDirectory() as tmp:
        host.RequestHandlerClass = Checksummed
        cli(exe, Path(tmp), host)
        desktop(exe, host)
        pending_checks(exe, host)
