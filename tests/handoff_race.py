"""Exercise the shipped host deadline without rebuilding or patching BloodDM."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
import _winapi

from host import reply
from transfers import Origin
from windows import ROOT, close, ctrl, launch, text, u, wait, window


def relay(host, desktop, phase, response):
    # Separate profiles let this adapter control when the real desktop sees
    # the request. The initial window message finds no ticket in its profile.
    ticket = wait(lambda: next(host.glob("incoming-*.json"), None))
    if phase == "before":
        assert not response.result()["accepted"]
        assert not ticket.exists()
        return

    data = ticket.read_bytes()
    number = int(ticket.stem.split("-")[1])
    # The desktop takes an exclusive delete-on-close claim. An unrelated
    # reader can also block cancellation but leaves the ticket in place.
    access, flags = (0x80000000, 0x80) if phase == "locked" else (0x80010000, 0x04200080)
    claim = _winapi.CreateFile(str(ticket), access, 0, 0, 3, flags, 0)
    try:
        if phase in ("during", "locked"):
            time.sleep(5.5)
            assert not response.done(), "Host cancelled an active claim"
            if phase == "locked":
                return
        incoming = desktop / ticket.name
        incoming.write_bytes(data)
        assert u.PostMessageW(window(), 0x8004, number, 0)
        ack = incoming.with_suffix(".json.ack")
        wait(ack.exists)
        assert ack.read_text() == "accepted"
        shutil.copyfile(desktop / "queue.json", host / "queue.json")
        ack.unlink()
        if phase == "after":
            time.sleep(5.5)
            assert not response.done(), "Host cancelled a saved ticket"
        if phase != "lost":
            ticket.with_suffix(".json.ack").write_text("accepted")
    finally:
        _winapi.CloseHandle(claim)


def fixture(exe):
    u.PostMessageW.argtypes = u.SendMessageW.argtypes
    with tempfile.TemporaryDirectory() as tmp, Origin() as server, ThreadPoolExecutor(1) as worker:
        for phase in ("before", "during", "after", "lost", "locked"):
            home = Path(tmp) / phase
            host = home / "host"
            host.mkdir(parents=True)
            ledger = home / "queue.json"
            ledger.write_text(json.dumps(dict(folder=str(home), chosen=True, jobs=[])))
            name = phase + ".bin"
            msg = dict(op="download", url=server.url+"/tiny", name=name)
            expected = [] if phase in ("before", "locked") else [name]
            proc = launch(exe, home)
            try:
                response = worker.submit(reply, exe, host, msg)
                relay(host, home, phase, response)
                assert response.result()["accepted"] == bool(expected)
                assert [j["name"] for j in json.loads(ledger.read_text())["jobs"]] == expected
            finally:
                close(proc)
            assert [j["name"] for j in json.loads(ledger.read_text())["jobs"]] == expected
            proc = launch(exe, home)
            try:
                if expected:
                    wait(lambda: u.IsWindowVisible(ctrl(194)))
                    assert name in text(190)
                else:
                    assert not u.IsWindowVisible(ctrl(194))
            finally:
                close(proc)
            assert not list(home.rglob("incoming-*"))
            print(phase, expected, flush=True)


if __name__ == "__main__":
    fixture(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe")
