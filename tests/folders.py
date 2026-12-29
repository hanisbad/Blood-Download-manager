"""Exercise the session-only destination choice through the real native controls."""
import json
from pathlib import Path
import sys
import tempfile
import time

from host import send
from transfers import BODY, Origin
from windows import ROOT, capture, choose, click, close, ctrl, enter, launch_folio as launch, row, set_text, text, u, wait

exe = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe"
screens = Path(sys.argv[2]) if len(sys.argv) > 2 else None


def asking():
    return u.IsWindowVisible(ctrl(194))


def mixed_paths():
    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        target = root / "same.bin"
        proc = launch(exe, root)
        try:
            for path in (target.as_posix(), str(target)):
                enter(server.url + "/tiny/same.bin")
                wait(asking)
                set_text(190, path)
                click(195)
                wait(lambda: not asking())
            jobs = json.loads((root/"queue.json").read_text("utf8"))["jobs"]
            assert [j["name"] for j in jobs] == ["same.bin", "same (1).bin"]
            assert all(j["folder"] == tmp and j["state"] == "Paused" for j in jobs)
            assert not server.requests
        finally:
            close(proc)


mixed_paths()
with Origin() as server, tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    one = root / "First"
    two = root / "Second"
    one.mkdir()
    two.mkdir()
    proc = launch(exe, root)
    try:
        enter(server.url + "/tiny/skip.txt")
        wait(asking)
        choose(root / "missing")
        wait(lambda: "existing" in text(199))
        assert not server.requests and asking()
        click(193)
        wait(lambda: not asking())
        assert not server.requests and not list(one.iterdir())

        enter(server.url + "/tiny/one.txt")
        choose(one)
        wait(lambda: text(125) == "1 finished")
        assert (one / "one.txt").read_bytes() == BODY[:1027]
        enter(server.url + "/tiny/two.txt")
        wait(asking)
        assert not (one / "two.txt").exists()
        choose(two)
        wait(lambda: text(125) == "2 finished")
        assert (two / "two.txt").read_bytes() == BODY[:1027]

        # A burst can arrive while the user is still reading the first prompt.
        for name in ("photo.zip", "photo.zip", "draft.pdf"):
            assert send(exe, root, {"op": "download", "url": server.url + "/tiny/" + name, "name": name})
        wait(asking)
        assert "photo.zip" in text(190)
        assert all(h == "bytes=0-0" for path, h, _ in server.requests if "photo" in path or "draft" in path)
        choose(one)
        wait(lambda: asking() and (one / "photo.zip").exists())
        assert not (one / "photo (1).zip").exists()
        choose(two, remember=True)
        wait(lambda: text(125) == "5 finished")
        assert (one / "photo.zip").read_bytes() == BODY[:1027]
        assert (two / "photo.zip").read_bytes() == BODY[:1027]
        assert (two / "draft.pdf").read_bytes() == BODY[:1027]
        enter(server.url + "/tiny/draft.pdf")
        wait(lambda: text(125) == "6 finished")
        assert (two / "draft (1).pdf").read_bytes() == BODY[:1027]
        assert not asking()
        saved = json.loads((root / "queue.json").read_text())
        assert "session_folder" not in saved and saved["folder"] != str(two)
        close(proc)

        proc = launch(exe, root)
        enter(server.url + "/tiny/after.txt")
        wait(asking)
        assert u.SendMessageW(ctrl(192), 0xf0, 0, 0) == 0
        assert not (two / "after.txt").exists()
        close(proc)
        proc = launch(exe, root)
        wait(asking)
        assert "after.txt" in text(190) and "Choose folder" in row()
        click(192)
        if screens:
            time.sleep(.08)
            capture(screens / "remember.png", u.GetParent(ctrl(194)))
        click(194)
        wait(lambda: text(125) == "7 finished")
        assert (root / "Downloads" / "after.txt").read_bytes() == BODY[:1027]
        print("Folder prompt passed: invalid, cancel, per-file, burst, remember, rename, restart and pending recovery.")
    finally:
        if proc.poll() is None:
            close(proc)
