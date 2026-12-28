"""Exercise real shell drag-out to a disposable drop target. Requires an unlocked desktop."""
import ctypes as c
from ctypes import wintypes as wt
import json
from pathlib import Path
import sys
import tempfile
import time

from windows import ROOT, classic, close, command, ctrl, launch, row, u, wait, window


shell = c.WinDLL("shell32")
u.WindowFromPoint.argtypes = [wt.POINT]
u.GetAsyncKeyState.restype = c.c_short
shell.DragQueryFileW.argtypes = [wt.HANDLE, c.c_uint, wt.LPWSTR, c.c_uint]
shell.DragFinish.argtypes = [wt.HANDLE]


def drag(index):
    source = ctrl(121)
    r = wt.RECT()
    u.GetWindowRect(source, c.byref(r))
    h = u.SendMessageW(source, 0x1a1, 0, 0)
    start = wt.POINT(r.left+90, r.top+h*index+h//2)
    end = wt.POINT(r.left+min(310, r.right-r.left-80), start.y)
    target = u.CreateWindowExW(0x08000018, "STATIC", "Test drop", 0x90800101,
                               end.x-50, end.y-22, 100, 44, window(), 0, 0, 0)
    assert target
    old = wt.POINT()
    u.GetCursorPos(c.byref(old))
    try:
        u.SetWindowPos(window(), -1, 0, 0, 0, 0, 0x43)
        u.SetForegroundWindow(window())
        u.SetWindowPos(target, -1, 0, 0, 0, 0, 0x53)
        time.sleep(.12)
        wait(lambda: u.GetForegroundWindow() == window() and u.WindowFromPoint(start) == source
             and u.WindowFromPoint(end) == target, 3)
        assert not any(u.GetAsyncKeyState(key) & 0x8000 for key in (1, 2, 16, 17, 18))
        assert u.SetCursorPos(start.x, start.y)
        time.sleep(.04)
        assert u.WindowFromPoint(start) == source and u.GetForegroundWindow() == window()
        u.mouse_event(2, 0, 0, 0, 0)
        try:
            time.sleep(.16)
            for x in range(start.x+10, end.x, 16):
                assert u.WindowFromPoint(wt.POINT(x, end.y)) in (source, target)
                u.SetCursorPos(x, end.y)
                time.sleep(.018)
            assert u.WindowFromPoint(end) == target
            u.SetCursorPos(end.x, end.y)
            # Let the target dispatch the shell's drag-enter messages.
            msg = wt.MSG()
            until = time.monotonic() + .35
            while time.monotonic() < until:
                if u.PeekMessageW(c.byref(msg), target, 0, 0, 1):
                    u.DispatchMessageW(c.byref(msg))
                else:
                    time.sleep(.005)
        finally:
            u.mouse_event(4, 0, 0, 0, 0)
        msg = wt.MSG()
        until = time.monotonic() + .8
        while time.monotonic() < until:
            if u.PeekMessageW(c.byref(msg), target, 0, 0, 1):
                if msg.message == 0x233:  # WM_DROPFILES
                    path = c.create_unicode_buffer(32768)
                    try:
                        assert shell.DragQueryFileW(msg.wParam, 0, path, len(path))
                        return Path(path.value)
                    finally:
                        shell.DragFinish(msg.wParam)
                u.DispatchMessageW(c.byref(msg))
            else:
                time.sleep(.005)
    finally:
        u.SetCursorPos(old.x, old.y)
        u.DestroyWindow(target)


def main(exe):
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        path = home / "test 日本.txt"
        path.write_bytes(b"keep this file")
        jobs = [dict(id=i+1, state=state, name=name, folder=str(home), url="")
                for i, (state, name) in enumerate([("Failed", "failed.txt"),
                                                   ("Finished", "missing.txt"), ("Finished", path.name)])]
        (home / "queue.json").write_text(json.dumps(dict(folder=str(home), chosen=True, classic=True, jobs=jobs)))
        proc = launch(exe, home)
        try:
            wait(lambda: classic() and path.name in row())
            assert drag(0) == path
            assert drag(1) is None and drag(2) is None
            command(341)
            wait(lambda: not classic() and path.name in row())
            assert drag(0) == path
            command(240)
            wait(lambda: u.IsWindowVisible(ctrl(250)) and path.name in row())
            assert drag(0) == path
            assert path.read_bytes() == b"keep this file"
            print("Classic, Modern and Files shell drops passed. Missing and failed rows stayed put.")
        finally:
            close(proc)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe")
