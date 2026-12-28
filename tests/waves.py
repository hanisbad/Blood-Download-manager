"""Test animated and still frames using real transfers and isolated Windows profiles."""
import json
import ctypes as c
from pathlib import Path
import sys
import tempfile
import time

from transfers import BODY, Origin
from windows import ROOT, capture, click, choose, close, command, ctrl, enter, launch_folio as launch, row, text, u, wait


def check(exe, screens, neutral):
    def frame():
        return u.GetWindowLongW(ctrl(126), -21)

    def mascot():
        return u.GetWindowLongW(ctrl(127), -21)

    def shot(name):
        if screens:
            screens.mkdir(exist_ok=True, parents=True)
            capture(screens / (("cat-" if neutral else "drop-") + name + ".png"))

    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder = root / "Downloads"
        folder.mkdir()
        ledger = root / "queue.json"
        ledger.write_text(json.dumps(dict(folder=r".\Downloads", chosen=True, neutral=neutral,
                                          speed_kb=5000, courier=True, waves=True)))
        p = launch(exe, root)
        try:
            wait(lambda: u.IsWindowVisible(ctrl(126)) and u.IsWindowVisible(ctrl(127)))
            assert frame() == 0
            click(161)
            wait(lambda: u.IsWindowVisible(ctrl(222)))
            system = c.c_int()
            assert u.SystemParametersInfoW(0x1042, 0, c.byref(system), 0)
            assert text(222).endswith("On" if system.value else "Off")
            if not system.value:
                click(222)
                wait(lambda: text(222).endswith("On"))
            click(210)
            wait(lambda: u.IsWindowVisible(ctrl(103)))
            enter(server.url + "/range/Coastline.mp4")
            choose(remember=True)
            wait(lambda: frame() > 2 and "%" in row())
            wait(lambda: 100 < (mascot()-100000) % 1001 < 340)
            shot("early")
            first = frame()
            wait(lambda: frame() != first)
            command(136)
            wait(lambda: not json.loads(ledger.read_text())["waves"])
            time.sleep(.12)
            frozen = frame()
            time.sleep(.22)
            assert frame() == frozen
            command(136)
            wait(lambda: frame() != frozen)
            wait(lambda: 580 < (mascot()-100000) % 1001 < 800)
            shot("progress")
            wait(lambda: text(125) == "1 finished", 8)
            assert (folder/"Coastline.mp4").read_bytes() == BODY
            stop = frame()
            time.sleep(.25)
            assert stop == frame()
            shot("complete")
            print(("Water" if neutral else "Blood"), "verified motion, paused animation, progress, idle and file bytes.")
        finally:
            close(p)


if __name__ == "__main__":
    for mode in (True, False):
        check(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT/"dist"/"BloodDM.exe",
              Path(sys.argv[2]) if len(sys.argv) > 2 else None, mode)
