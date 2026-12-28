"""Verify retry and checksum status, including Stop while reading a verified file."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

from large_compare import Origin, MIB, digest_for
from retry import Origin as RetryOrigin, BODY
from windows import capture, choose, click, close, command, ctrl, enter, launch, row, text, u, wait


def retry(exe, shots):
    with RetryOrigin(1,429) as server, tempfile.TemporaryDirectory(prefix="bdm-retry-") as tmp:
        profile = Path(tmp)
        proc = launch(exe,profile)
        try:
            wait(lambda: u.IsWindowVisible(ctrl(301)))
            try:
                enter(server.url)
            except AssertionError:
                print("Add URL",server.url,"button",u.IsWindowVisible(ctrl(301)),"edit",text(103),
                      "label",text(337),"prompt",u.IsWindowVisible(ctrl(194)))
                if shots:
                    capture(shots/"classic-add-failed.png")
                raise
            choose(profile)
            wait(lambda: server.count == 1)
            time.sleep(.35)
            notice = text(124)
            cells = row().split("\t")
            print("Server asked for a delay",notice,cells[2:5],flush=True)
            assert "Retrying" in notice and "Retrying" in cells[2] and cells[3:5]==["",""]
            if shots:
                capture(shots/"classic-retry.png")
            click(315)
            wait(lambda: "Retrying" in text(332))
            wait(lambda: "Finished" in row(),10)
            assert (profile/"file.bin").read_bytes()==BODY
            assert "Retrying" not in text(124) + text(332)
        finally:
            close(proc)


def check_digest(exe, shots):
    size = 512*MIB + 151
    digest = digest_for(size)
    with Origin(size) as server, tempfile.TemporaryDirectory(prefix="bdm-check-") as tmp:
        profile = Path(tmp)
        path = profile/"signed.zip"
        entry = dict(id=101,name=path.name,folder=str(profile),url=server.url,
                     sha256=digest,done=0,total=size,state="Paused")
        (profile/"queue.json").write_text(json.dumps(dict(chosen=True,classic=True,preview=True,
                                                          folder=str(profile),jobs=[entry])))
        proc = launch(exe,profile)
        try:
            wait(lambda: "Paused" in row())
            assert u.SendMessageW(ctrl(121),0x186,0,0) != -1
            command(121 | 1 << 16)
            wait(lambda: u.IsWindowEnabled(ctrl(304)))
            click(304)
            wait(lambda: "SHA-256" in text(124) or "Finished" in row() or "Failed" in row(),25,.01)
            cells=row().split("\t")
            print("Verification",text(124),cells[2:5],flush=True)
            assert "SHA-256" in text(124) and "SHA-256" in cells[2] and "SHA-256" in text(332)
            assert cells[3:5] == ["",""] and not path.exists()
            if shots:
                capture(shots/"classic-verifying.png")
            transferred = server.bytes_sent
            click(305)
            wait(lambda: "Paused" in row() or "Finished" in row() or "Failed" in row(), 5)
            assert "Paused" in row() and not path.exists(), row()
            assert "SHA-256" not in text(124)
            close(proc)
            pending = json.loads((profile/".blooddm-101.part.json").read_text())
            assert pending == dict(id=101,size=size,digest=digest), pending
            proc = launch(exe,profile)
            wait(lambda: "Paused" in row())
            assert u.SendMessageW(ctrl(121),0x186,0,0) != -1
            command(121 | 1 << 16)
            wait(lambda: u.IsWindowEnabled(ctrl(304)))
            click(304)
            wait(lambda: "Finished" in row(),20)
            print("Bytes served to resume verification",server.bytes_sent-transferred)
            assert server.bytes_sent == transferred, "Repeated an already downloaded file"
            assert "SHA-256" not in text(124)+text(332)
            with path.open("rb") as f:
                assert hashlib.file_digest(f,"sha256").hexdigest()==digest
            assert not list(profile.glob(".blooddm-*"))
        finally:
            if proc.poll() is None:
                close(proc)


if __name__ == "__main__":
    app = Path(sys.argv[1]).resolve()
    shots = Path(sys.argv[2]) if len(sys.argv)>2 else None
    retry(app, shots)
    check_digest(app, shots)
