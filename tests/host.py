"""Check Chrome's wire format and the actual app queue with a private test profile."""
import json
from pathlib import Path
import os
from struct import pack, unpack
import subprocess
import sys
import tempfile

from transfers import BODY, File, Origin
from windows import ROOT, u, wait, window, text, ctrl, click, choose, capture, set_text, launch, close, unwritable_queue

EXTENSION = "chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/"


def reply(exe, home, payload):
    data = json.dumps(payload).encode()
    proc = subprocess.run([exe, EXTENSION, "--parent-window=0"],
                          env=dict(os.environ, BLOOD_DM_HOME=str(home)),
                          input=pack("<I", len(data)) + data, capture_output=True, timeout=20)
    assert proc.returncode == 0 and len(proc.stdout) >= 4, (proc.returncode, proc.stdout, proc.stderr)
    assert unpack("<I", proc.stdout[:4])[0] == len(proc.stdout) - 4
    return json.loads(proc.stdout[4:])


def send(exe, home, payload):
    return reply(exe, home, payload)["accepted"]


class Probe(File):
    def do_GET(self):
        self.server.requests.append((self.path, self.headers.get("Range"), self.headers.get("Cookie")))
        self.send_response(404)
        self.send_header("Set-Cookie", "private=1; Path=/")
        self.send_header("Content-Length", "0")
        self.end_headers()


def sessions(exe):
    def frame(op, key, payload):
        body = json.dumps(dict(v=1, op=op, id=key, idempotency_key=key, payload=payload)).encode()
        return pack("<I", len(body)) + body

    hello = frame("bridge.session", "hello", {})
    requests = (hello + frame("ping", "one", {}) +
                frame("download", "bad", {"url": "file:///x", "size": 0, "name": "x"}) +
                frame("download", "extra", {"url": "file:///x", "size": 0, "name": "x", "path": "x"}) +
                frame("ping", "two", {}))
    with tempfile.TemporaryDirectory() as home:
        def run(args, data):
            return subprocess.run([exe, *args], env=dict(os.environ, BLOOD_DM_HOME=home),
                                  input=data, capture_output=True, timeout=10)

        for args in ([EXTENSION, "--parent-window=0"], [str(Path(home)/"firefox-host.json"), "blooddm@example.invalid"]):
            proc = run(args, requests)
            assert proc.returncode == 0, proc.stderr
            data = proc.stdout
            replies = []
            while data:
                size, = unpack("<I", data[:4])
                assert 0 < size <= len(data)-4
                replies.append(json.loads(data[4:4+size]))
                data = data[4+size:]
            assert [r["id"] for r in replies] == ["hello", "one", "bad", "extra", "two"]
            assert all(r["receipt"]["key"] == r["id"] for r in replies)
            assert replies[0]["data"]["host"] == "org.blooddm.bridge"
            assert replies[0]["data"]["session"] == 1
            assert replies[1]["data"]["accepted"] and replies[1]["data"] == replies[4]["data"]
            assert replies[2]["data"]["accepted"] is False
            assert replies[3]["error"]["code"] == "bad_payload"
            assert run(args, hello + pack("<I", 65537)).returncode != 0
            invalid = frame("ping", "bad", {}).replace(b'"v": 1', b'"v": 2')
            rejected = run(args, invalid)
            assert rejected.returncode != 0 and not rejected.stdout
        # Reusing a native port must never carry a cookie to another probe.
        with Origin() as server:
            server.RequestHandlerClass = Probe
            probes = b"".join(frame("download", key, dict(url=server.url + "/" + key, size=0, name=key))
                              for key in ("first", "second"))
            assert run([EXTENSION, "--parent-window=0"], hello + probes).returncode == 0
            assert server.requests == [("/first", "bytes=0-0", None), ("/second", "bytes=0-0", None)]
        for args in ([EXTENSION, "--parent-window=x"], ["firefox-host.json", "other@example.invalid"]):
            assert run(args, hello).returncode != 0
        assert not window()
        print("BloodBridge session negotiation, ID correlation, rejection and caller checks passed")


def rejected_queue(exe):
    # Make an atomic replacement impossible, while leaving incoming tickets
    # writable. A declined browser download must stay in the browser.
    with Origin() as server, tempfile.TemporaryDirectory(prefix="blood-save-error-") as tmp:
        home = Path(tmp)
        queue = home / "queue.json"
        proc = launch(exe,home)
        try:
            click(161)
            wait(lambda: u.IsWindowVisible(ctrl(220)))
            with unwritable_queue(home):
                msg = dict(op="download", url=server.url + "/tiny/report.pdf", name="report.pdf", size=1027)
                assert not send(exe,home,msg)
                assert u.IsWindowVisible(ctrl(220)), "Declined handoff interrupted Settings"
                assert not u.IsWindowVisible(ctrl(194))
                assert not list((home / "Downloads").glob("report*"))
                assert not list(home.glob("incoming-*"))
            assert send(exe,home,msg)
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            choose(home)
            wait(lambda: (home/"report.pdf").is_file())
            assert (home/"report.pdf").read_bytes() == BODY[:1027]
            assert len(json.loads(queue.read_text(encoding="utf-8"))["jobs"]) == 1
            print("Rejected unwritable queue stayed in Settings, recovered once writes resumed")
        finally:
            close(proc)


def mixed_burst(exe):
    # Deliver four consecutive tickets to the desktop. A rejection in the
    # middle must neither acknowledge the wrong caller nor lose later jobs.
    u.PostMessageW.argtypes = u.SendMessageW.argtypes
    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        proc = launch(exe, home)
        try:
            expected = {101: "accepted", 102: "declined", 103: "accepted", 104: "accepted"}
            for number, result in expected.items():
                url = server.url + "/tiny" if result == "accepted" else "file:///bad"
                msg = dict(op="download", url=url, name=f"{number}.bin", size=1027)
                (home / f"incoming-{number}.json").write_text(json.dumps(msg))
            hwnd = window()
            for number in expected:
                assert u.PostMessageW(hwnd, 0x8004, number, 0)
            for number, result in expected.items():
                ack = home / f"incoming-{number}.json.ack"
                wait(ack.exists)
                assert ack.read_text() == result
            jobs = json.loads((home / "queue.json").read_text("utf8"))["jobs"]
            assert [j["id"] for j in jobs] == [101, 103, 104]
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            assert "101.bin" in text(190)
            print("Mixed burst kept separate replies, queue order and first prompt")
        finally:
            close(proc)


def unknown_length(exe):
    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        proc = launch(exe,home)
        try:
            assert send(exe,home,dict(op="download",url=server.url+"/chunked",name="unknown.bin",size=0))
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            assert text(394) == ""
            assert json.loads((home/"queue.json").read_text("utf8"))["jobs"][0]["total"] == 0
            choose(home)
            wait(lambda: (home/"unknown.bin").exists())
            assert (home/"unknown.bin").read_bytes() == BODY
            print("Unknown length stayed blank until the chunked transfer finished")
        finally:
            close(proc)


def main(exe):
    assert not window()
    sessions(exe)
    mixed_burst(exe)
    rejected_queue(exe)
    unknown_length(exe)
    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        fresh = reply(exe, home, {"op": "ping"})
        assert fresh["accepted"] and fresh["neutral"]
        assert not send(exe, home, {"op": "download", "url": "file:///etc"})
        assert not send(exe, home, {"op": "download", "url": server.url + "/missing"})
        assert not send(exe, home, {"op": "download", "url": server.url + "/tiny", "size": 12})
        assert not window()
        print("Ping and rejection paths passed")
        try:
            msg = {"op": "download", "url": server.url + "/range/photos.zip", "name": "photos.zip", "size": len(BODY)}
            assert send(exe, home, msg), (list(home.glob("*")), window(), text(125))
            original = window()
            wait(lambda: u.IsWindowVisible(ctrl(203)))
            assert not u.IsWindowVisible(ctrl(127)) and not u.IsWindowVisible(ctrl(194))
            click(203 if len(sys.argv) > 2 else 204)
            wait(lambda: u.IsWindowVisible(ctrl(132)))
            assert original and u.IsWindowVisible(ctrl(132))
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            assert all(header == "bytes=0-0" for _, header, _ in server.requests if header)
            if len(sys.argv) > 2:
                # Keep the screenshot neutral and avoid embedding a developer's profile.
                original_folder = text(190)
                set_text(190, str(Path(r"C:\Users\Public\Downloads") / Path(original_folder).name))
                capture(str(Path(sys.argv[2]) / "browser-folder.png"), u.GetParent(ctrl(194)))
                set_text(190, original_folder)
            choose(remember=True)
            wait(lambda: not u.IsWindowVisible(ctrl(194)))
            # An existing full window should stay full after a browser handoff.
            click(132)
            wait(lambda: not u.IsWindowVisible(ctrl(132)))
            assert send(exe, home, msg)
            wait(lambda: not u.IsWindowVisible(ctrl(132)) and window() == original)
            wait(lambda: (home / "Downloads" / "photos (1).zip").is_file(), 14)
            assert not u.IsWindowVisible(ctrl(132))
            click(165)
            wait(lambda: u.IsIconic(original))
            assert send(exe, home, msg)
            wait(lambda: not u.IsIconic(original))
            assert window() == original
            wait(lambda: (home / "Downloads" / "photos (2).zip").is_file(), 14)
            for name in ("photos.zip", "photos (1).zip", "photos (2).zip"):
                assert (home / "Downloads" / name).read_bytes() == BODY
            assert not list(home.glob("incoming-*"))
            print("Automatic start, live handoff, duplicate naming and exact bytes passed")
        finally:
            if window():
                u.PostMessageW(window(), 16, 0, 0)
                wait(lambda: not window())


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe")
