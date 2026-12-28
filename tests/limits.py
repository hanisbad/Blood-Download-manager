"""Set both transfer limits using the native menus, then check real transfers."""
import ctypes as c
from ctypes import wintypes as wt
import json
from pathlib import Path
import sys
import tempfile
import time

from transfers import BODY, Origin
from windows import ROOT, choose, click, close, ctrl, enter, launch_folio as launch, row, text, u, wait, window


class ThreadInfo(c.Structure):
    _fields_ = [('size', wt.DWORD), ('flags', wt.DWORD), ('active', wt.HWND),
                ('focus', wt.HWND), ('capture', wt.HWND), ('menu', wt.HWND),
                ('move', wt.HWND), ('caret', wt.HWND), ('rect', wt.RECT)]


def select_option(id, index):
    # Send keys only to our test window's popup menu.
    hwnd = u.GetParent(ctrl(id))
    thread = u.GetWindowThreadProcessId(hwnd, None)
    info = ThreadInfo(c.sizeof(ThreadInfo))
    def menu():
        return u.GetGUIThreadInfo(thread, c.byref(info)) and info.menu == hwnd and info.flags & 0x10
    if id == 197:  # Category opens its menu directly in the dialog callback.
        assert u.PostMessageW(ctrl(id), 0xf5, 0, 0)
    else:
        click(id)
    try:
        wait(menu, 2)
        for key in [0x28]*(index+1) + [13]:
            assert u.PostMessageW(hwnd, 0x100, key, 0)
            time.sleep(.05)
        wait(lambda: not menu(), 2)
    finally:
        if menu():
            u.PostMessageW(hwnd, 0x1f, 0, 0)


def settings():
    click(161)
    wait(lambda: u.IsWindowVisible(ctrl(212)))
    click(212)
    wait(lambda: text(214) == "Transfers" and "Speed limit" in text(222))


def main(exe):
    with Origin() as origin, tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        def saved():
            return json.loads((root / "queue.json").read_text())
        proc = launch(exe, root)
        try:
            settings()
            select_option(221, 2)
            wait(lambda: saved()["limit"] == 8, 1)
            select_option(222, 6)
            wait(lambda: saved()["speed_kb"] == 10000)
            close(proc)
            proc = launch(exe, root)
            settings()
            assert text(222).endswith("10 MB/s") and text(221).endswith("8")
            click(210)
            wait(lambda: u.IsWindowVisible(ctrl(103)))
            for i, mode in enumerate(["range", "plain"]):
                with origin.lock:
                    origin.first_get = None
                start = time.perf_counter()
                enter(f"{origin.url}/{mode}/{mode}.bin")
                if not i:
                    choose(remember=True)
                # Time the cap from the server's first GET through publication.
                # Record UI and destination confirmation separately from transfer time.
                output = root / "Downloads" / (mode + ".bin")
                wait(output.is_file, 12, poll=.005)
                published = time.perf_counter()
                assert origin.first_get is not None and start <= origin.first_get <= published
                elapsed = published - origin.first_get
                wait(lambda: text(125) == f"{i+1} finished", 12)
                print(f"{mode} input to finished status {time.perf_counter()-start:.2f} s, "
                      f"input to first request {origin.first_get-start:.2f} s")
                assert output.read_bytes() == BODY
                rate = len(BODY)/elapsed/1e6
                print(f"{mode} {rate:.2f} MB/s for a 10 MB/s cap in {elapsed:.2f} s")
                assert 7 < rate <= 10.1
            assert 1 < origin.counts["range"] and origin.peak <= 8
            with origin.lock:
                origin.first_get = None
            enter(origin.url + "/range/left.bin")
            enter(origin.url + "/plain/right.bin")
            outputs = [root / "Downloads" / name for name in ("left.bin", "right.bin")]
            wait(lambda: all("%" in row(i) for i in (0, 1)))
            wait(lambda: all(path.is_file() for path in outputs), 15, poll=.005)
            elapsed = time.perf_counter() - origin.first_get
            rate = 2 * len(BODY) / elapsed / 1e6
            print(f"Shared 10 MB/s cap across two downloads measured {rate:.2f} MB/s")
            assert 7 < rate <= 10.1
            assert all(path.read_bytes() == BODY for path in outputs)
            wait(lambda: text(125) == "4 finished")
            settings()
            select_option(222, 1)
            wait(lambda: saved()["speed_kb"] == 250)
            click(210)
            wait(lambda: u.IsWindowVisible(ctrl(103)))
            enter(origin.url + "/range/live.bin")
            wait(lambda: "%" in row())
            settings()
            start = time.perf_counter()
            select_option(222, 0)
            wait(lambda: saved()["speed_kb"] == 0)
            click(210)
            wait(lambda: text(125) == "5 finished", 6)
            assert (root / "Downloads" / "live.bin").read_bytes() == BODY
            print(f"Live limit removal to completion in {time.perf_counter()-start:.2f} s, all bytes verified.")
        finally:
            if proc.poll() is None:
                close(proc)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT/"dist"/"BloodDM.exe")
