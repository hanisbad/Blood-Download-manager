"""Native Download File Info. Exercise the real controls and local transfer engine."""
import ctypes as c
import json
from pathlib import Path
import sys
import tempfile
import time

from host import send
from limits import ThreadInfo, select_option
from resize import bounds
from transfers import BODY, Origin
from windows import (ROOT, action, capture, click, close, command, ctrl, dialog, enter,
                     launch, row, set_text, text, u, wait, window)


def focused():
    info = ThreadInfo(c.sizeof(ThreadInfo))
    assert u.GetGUIThreadInfo(u.GetWindowThreadProcessId(dialog(), None), c.byref(info))
    return info.focus


def visible():
    return dialog() and u.IsWindowVisible(dialog()) and u.IsWindowVisible(ctrl(194))


def run(exe, shots):
    with tempfile.TemporaryDirectory() as tmp, Origin() as server:
        root = Path(tmp)
        proc = launch(exe, root)
        def jobs():
            return json.loads((root/"queue.json").read_text(encoding="utf-8"))["jobs"]
        try:
            enter(server.url+"/tiny/Flowers.zip")
            wait(visible)
            d = dialog()
            assert u.GetParent(d) == window() and d != window()
            assert u.IsWindowVisible(ctrl(301)) and not u.IsWindowVisible(ctrl(103))
            assert not u.IsWindowVisible(ctrl(199))
            assert bounds(ctrl(192))[3] < bounds(ctrl(194))[1]
            assert not u.GetWindowLongW(d, -16) & 0xc00000  # no caption or frame
            assert not u.IsWindowVisible(ctrl(196)) and u.IsWindowVisible(ctrl(395))
            assert text(196) == server.url+"/tiny/Flowers.zip"
            assert text(197) == "Archives" and Path(text(190)).name == "Flowers.zip"
            # EM_POSFROMCHAR returns signed client coordinates. A one-pixel
            # initial edit can scroll the entire filename past the left edge.
            path = ctrl(190)
            left, _, right, _ = bounds(path)
            last = u.SendMessageW(path, 0x0e, 0, 0) - 1
            assert 0 <= c.c_short(u.SendMessageW(path, 0xd6, last, 0)).value < right-left
            assert text(195) == "Download Later" and text(194) == "Start Download"
            assert u.GetWindowLongW(ctrl(196), -16) & 0x800  # read only
            assert not server.requests
            wait(lambda: focused() == ctrl(194))
            assert u.PostMessageW(ctrl(194), 0x100, 9, 0)
            wait(lambda: focused() == ctrl(193))
            set_text(190, str(root / "NUL.zip"))
            click(194)
            wait(lambda: "file name" in text(199))
            assert visible() and not server.requests
            assert u.IsWindowVisible(ctrl(199)) and bounds(ctrl(192))[3] <= bounds(ctrl(199))[1]
            if shots:
                capture(shots/"file-info-error.png",d)
            target = root/"Holidays 日本.zip"
            set_text(190, str(target))
            click(395)
            wait(lambda: u.IsWindowVisible(ctrl(198)))
            if shots:
                capture(shots/"file-info-details.png",d)
            assert not u.IsWindowVisible(ctrl(199))
            assert bounds(ctrl(198))[3] < bounds(ctrl(194))[1]
            set_text(198, "Family photographs")
            select_option(197, 0)
            wait(lambda: text(197) == "Documents")
            click(195)
            wait(lambda: not visible() and "Paused" in row())
            job = jobs()[0]
            assert job["category"] == 1 and job["description"] == "Family photographs"
            assert not target.exists() and not server.requests
            action()
            wait(lambda: target.exists() and "Finished" in row())
            assert target.read_bytes() == BODY[:1027]
            print("Default focus, Tab, device name rejection, category, notes, rename and Download Later/Resume passed.")

            # Preserve dimensions across a browser handoff, even while minimized.
            w = window()
            u.SetWindowPos(w, 0, 90, 100, 940, 570, 0x14)
            before = bounds(w)
            click(165)
            wait(lambda: u.IsIconic(w))
            def receive(name):
                assert send(exe, root, dict(op="download", url=server.url+"/tiny/"+name, name=name))
                wait(visible)
                assert not u.IsIconic(w) and bounds(w) == before
            receive("Album.pdf")
            assert text(394) and text(197) == "Documents" and dialog() == d
            if shots:
                time.sleep(.1)
                capture(shots/"file-info-classic.png",d)
            retained = str(root/"Album 2026.pdf")
            set_text(190,retained)
            click(395)
            wait(lambda: u.IsWindowVisible(ctrl(198)))
            set_text(198,"Keep this")
            receive("Bundle.zip")
            assert text(190) == retained and text(198) == "Keep this"
            assert u.PostMessageW(d,16,0,0)
            wait(lambda: visible() and text(190).endswith("Bundle.zip"))
            assert not text(198) and not Path(retained).exists()
            assert u.PostMessageW(ctrl(190),0x100,13,0)
            dest = root/"Downloads"/"Bundle.zip"
            wait(lambda: dest.exists() and not visible())
            assert dest.read_bytes() == BODY[:1027] and len(jobs()) == 2
            print("Minimized handoff, preserved bounds, burst edit retention, Close/Cancel and Enter passed.")

            command(341)
            wait(lambda: u.IsWindowVisible(ctrl(103)))
            assert bounds(w) == before
            command(133)
            wait(lambda: u.IsWindowVisible(ctrl(132)))
            click(132)
            wait(lambda: not u.IsWindowVisible(ctrl(132)))
            assert bounds(w) == before
            receive("Notes.txt")
            if shots:
                time.sleep(.1)
                capture(shots/"file-info-modern.png",d)
            click(395)
            wait(lambda: u.IsWindowVisible(ctrl(198)))
            assert u.PostMessageW(ctrl(198),0x100,27,0)
            wait(lambda: not visible())
            assert len(jobs()) == 2
            print("Full/compact and Classic/Modern dimensions preserved, Escape canceled from Description.")
        finally:
            close(proc)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT/"dist"/"BloodDM.exe",
        Path(sys.argv[2]) if len(sys.argv) > 2 else None)
