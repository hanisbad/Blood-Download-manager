"""Compare the real native windows and exercise migration and appearance changes."""
import ctypes as c
from ctypes import wintypes as wt
import json
from pathlib import Path
import sys
import tempfile
import time

from windows import ROOT, capture, click, close, command, ctrl, launch, row, text, u, wait, window


def visible(i):
    return bool(u.IsWindowVisible(ctrl(i)))


def main(exe, screens):
    def shot(name):
        if screens:
            screens.mkdir(exist_ok=True, parents=True)
            time.sleep(.12)
            capture(screens / (name + ".png"))

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root / "queue.json"
        folder = r"C:\Users\Public\Downloads"
        job = dict(id=1, name="Family photos.zip", url="", folder=folder, state="Finished",
                   done=25166141, total=25166141, detail="", elapsed_ms=0)
        # An older library has no preference fields.
        path.write_text(json.dumps(dict(folder=folder, jobs=[job], limit=8, courier=True, waves=True)))
        def saved():
            return json.loads(path.read_text())
        proc = launch(exe, root, onboard=False)
        try:
            assert visible(203) and visible(204) and not visible(127) and not visible(160)
            shot("welcome")
            close(proc)
            proc = launch(exe, root, onboard=False)
            assert visible(204)
            click(204)
            wait(lambda: visible(301))
            command(341)
            wait(lambda: visible(127) and "Family photos.zip" in row())
            assert saved()["limit"] == 8 and not saved()["neutral"]
            shot("full")
            click(133)
            wait(lambda: visible(132) and not visible(180))
            assert visible(103) and visible(104) and visible(106)
            shot("compact")
            click(161)
            wait(lambda: visible(220))
            shot("compact-settings")
            click(210)
            wait(lambda: visible(132))
            click(132)
            wait(lambda: visible(180))
            click(161)
            wait(lambda: visible(220))
            shot("settings")
            click(217)
            wait(lambda: not saved()["dark"])
            click(210)
            wait(lambda: visible(103))
            shot("light")
            click(161)
            wait(lambda: visible(220))
            click(220)
            wait(lambda: saved()["neutral"])
            assert u.IsWindowEnabled(ctrl(221)) and u.IsWindowEnabled(ctrl(222))
            click(221)
            wait(lambda: not saved()["courier"] and u.IsWindowEnabled(ctrl(222)))
            if text(222).endswith("Off"):
                click(222)
                wait(lambda: text(222).endswith("On"))
            click(222)
            wait(lambda: not saved()["waves"])
            click(222)
            wait(lambda: saved()["waves"])
            click(221)
            wait(lambda: saved()["courier"] and u.IsWindowEnabled(ctrl(222)))
            assert saved()["icons"]
            click(223)
            wait(lambda: not saved()["icons"])
            click(223)
            click(224)
            wait(lambda: saved()["dense"] and saved()["icons"])
            click(212)
            wait(lambda: text(214) == "Transfers")
            click(223)
            click(224)
            wait(lambda: saved()["sound"] and saved()["pinned"])
            assert u.GetWindowLongW(window(), -20) & 8
            click(224)
            wait(lambda: not saved()["pinned"])
            shot("transfers")
            click(213)
            wait(lambda: text(214) == "Tools")
            shot("tools")
            u.PostMessageW(ctrl(213), 0x100, 27, 0)
            wait(lambda: visible(103))
            close(proc)
            proc = launch(exe, root, onboard=False)
            assert visible(103) and not visible(203) and visible(127) and text(160) == "Downloads"
            assert not saved()["dark"] and saved()["neutral"] and saved()["sound"]
            assert saved()["motion_chosen"] and saved()["waves"]
            assert u.SendMessageW(ctrl(121), 0x1a1, 0, 0) == (34*u.GetDpiForWindow(window())+48)//96
            shot("neutral")
            box = wt.RECT()
            u.GetClientRect(ctrl(121), c.byref(box))
            point = (12 << 16) | (box.right - 12)
            assert u.PostMessageW(ctrl(121), 0x201, 1, point)
            assert u.PostMessageW(ctrl(121), 0x202, 0, point)
            wait(lambda: not saved()["jobs"])
            print("First run, upgrade, compact, light/dark, neutral, settings, persistence and row removal passed.")
        finally:
            if proc.poll() is None:
                close(proc)
    with tempfile.TemporaryDirectory() as tmp:
        proc = launch(exe, Path(tmp), onboard=False)
        try:
            click(203)
            wait(lambda: visible(301))
            command(341)
            wait(lambda: visible(103))
            wait(lambda: visible(127) and text(160) == 'Downloads')
            assert json.loads((Path(tmp)/"queue.json").read_text())["neutral"]
            shot("neutral-empty")
        finally:
            close(proc)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT/"dist"/"BloodDM.exe",
         Path(sys.argv[2]) if len(sys.argv) > 2 else None)
