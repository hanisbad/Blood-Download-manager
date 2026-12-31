"""Exercise native downloads while an ordinary, unpinned window covers Blood."""
import ctypes as c
from ctypes import wintypes as wt
from pathlib import Path
from queue import Queue
import shutil
import sys
import tempfile
import threading

from host import send
from transfers import BODY, Origin
from windows import choose, click, close, command, ctrl, launch, row, text, u, wait, window


def cover_window(ready):
    # Keep pumping messages while the test driver waits for the native reply.
    hwnd = u.CreateWindowExW(0, "STATIC", "Handoff test", 0x10cf0000,
                             100, 100, 720, 480, 0, 0, 0, 0)
    ready.put(hwnd)
    msg = wt.MSG()
    while u.IsWindow(hwnd) and u.GetMessageW(c.byref(msg), 0, 0, 0) > 0:
        u.DispatchMessageW(c.byref(msg))


def above(hwnd, other):
    while hwnd:
        hwnd = u.GetWindow(hwnd, 2)  # GW_HWNDNEXT
        if hwnd == other:
            return True
    return False


def main(source):
    assert not window()
    with tempfile.TemporaryDirectory() as tmp, Origin() as server:
        home = Path(tmp)
        exe = shutil.copy2(source, home / "handoff.exe")
        proc = launch(exe, home)
        original = window()
        ready = Queue()
        thread = threading.Thread(target=cover_window, args=(ready,), daemon=True)
        thread.start()
        cover = ready.get(timeout=5)
        try:
            assert cover
            for i, state in enumerate(("settings", "normal", "maximized", "minimized", "compact", "remembered"), 1):
                if state == "settings":
                    click(161)
                    wait(lambda: u.IsWindowVisible(ctrl(210)))
                elif state == "maximized":
                    click(166)
                    wait(lambda: u.IsZoomed(original))
                elif state == "minimized":
                    click(165)
                    wait(lambda: u.IsIconic(original))
                elif state == "compact":
                    if u.IsZoomed(original):
                        click(166)
                        wait(lambda: not u.IsZoomed(original))
                    command(133)
                    wait(lambda: u.IsWindowVisible(ctrl(132)))
                # Put our own window below the cover even if Windows denies
                # foreground activation while the test process is in the background.
                u.SetWindowPos(original, 1, 0, 0, 0, 0, 0x13)
                u.SetForegroundWindow(cover)
                u.SetWindowPos(cover, 0, 0, 0, 0, 0, 0x13)
                wait(lambda: above(cover, original))
                if i == 1:
                    assert not send(exe, home, {"op": "download", "url": server.url + "/missing"})
                    assert above(cover, original) and u.IsWindowVisible(ctrl(210))
                name = f"{state}.bin"
                assert send(exe, home, {"op": "download", "url": server.url + "/tiny", "name": name})
                # The fallback raises the window by briefly toggling WS_EX_TOPMOST.
                # Wait for both operations before checking the final window state.
                wait(lambda: not u.IsIconic(original) and above(original, cover)
                     and not u.GetWindowLongW(original, -20) & 8, timeout=3)
                assert original == window()
                assert bool(u.IsZoomed(original)) == (state in ("maximized", "minimized"))
                if state != "remembered":
                    # Exercise the prompt on each window state before enabling automatic starts.
                    wait(lambda: u.IsWindowVisible(ctrl(194)))
                    prompt = u.GetParent(ctrl(194))
                    assert prompt != original and u.GetParent(prompt) == original
                    assert above(prompt, cover) and above(prompt, original)
                    assert not (home / "Downloads" / name).exists()
                    choose(remember=state == "compact")
                else:
                    assert not u.IsWindowVisible(ctrl(194))
                wait(lambda: (home / "Downloads" / name).is_file() and "Finished" in row())
                assert (home / "Downloads" / name).read_bytes() == BODY[:1027]
                assert not u.IsWindowVisible(ctrl(194)) and above(original, cover)
                print(state, "raised, foreground =", u.GetForegroundWindow() == original)
        finally:
            if cover:
                u.PostMessageW(cover, 16, 0, 0)
                thread.join(timeout=2)
            close(proc)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
