"""Win32 test driver, restricted to Blood Download Manager's isolated test class."""
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as wt
import os
import shutil
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def copy_workspace(home):
    shutil.copy2(ROOT / "workspace.blood", home)
    shutil.copy2(ROOT / "blood-lint.json", home)
    shutil.copytree(ROOT / "vendor/bloodbridge", home / "vendor/bloodbridge")
    return shutil.copytree(ROOT / "src", home / "src")


u = c.WinDLL("user32", use_last_error=True)
g = c.WinDLL("gdi32", use_last_error=True)
u.SetProcessDPIAware()
u.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u.SendMessageW.restype = c.c_ssize_t
u.GetWindowDC.restype = wt.HDC
g.CreateCompatibleDC.restype = wt.HDC
g.CreateCompatibleDC.argtypes = [wt.HDC]
g.CreateCompatibleBitmap.restype = wt.HBITMAP
g.CreateCompatibleBitmap.argtypes = [wt.HDC, c.c_int, c.c_int]
g.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
g.SelectObject.restype = wt.HGDIOBJ
g.DeleteObject.argtypes = [wt.HGDIOBJ]
g.DeleteDC.argtypes = [wt.HDC]
u.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
u.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
g.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, c.c_void_p, c.c_void_p, wt.UINT]


def window():
    return u.FindWindowW("BloodDM.Test.v1", "Blood Download Manager")


def wait(fn, timeout=8, poll=.025):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        found = fn()
        if found:
            return found
        time.sleep(poll)
    raise AssertionError(f"Timed out waiting for {fn}, window={window()}, status={text(125)!r}, detail={text(124)!r}")


u.GetPropW.argtypes = [wt.HWND, wt.LPCWSTR]
u.GetPropW.restype = wt.HANDLE


def dialog():
    return u.GetPropW(window(), "SaveDialog") or 0


def ctrl(id):
    return u.GetDlgItem(dialog() if 190 <= id <= 199 or 390 <= id <= 396 else window(), id)


def text(id):
    buf = c.create_unicode_buffer(17000)
    u.SendMessageW(ctrl(id), 13, len(buf), c.addressof(buf))
    return buf.value


def click(id):
    assert u.IsWindowVisible(ctrl(id)), f"{id} hidden"
    u.SendMessageW(ctrl(id), 0xf5, 0, 0)


def command(id):
    assert u.PostMessageW(window(), 0x111, id, 0)


def set_text(id, value):
    buf = c.create_unicode_buffer(value)
    assert u.SendMessageW(ctrl(id), 12, 0, c.addressof(buf))


def classic():
    return bool(ctrl(301) and (u.IsWindowVisible(ctrl(301)) or u.IsWindowVisible(ctrl(330))))


def action(index=0):
    handle = ctrl(121)
    if classic():
        assert u.SendMessageW(handle, 0x186, index, 0) != -1
        command(123)
        return
    box = wt.RECT()
    u.GetClientRect(handle, c.byref(box))
    height = u.SendMessageW(handle, 0x1a1, 0, 0)
    position = (height * index + height // 2) << 16 | (box.right - 50)
    assert u.PostMessageW(handle, 0x201, 1, position)
    assert u.PostMessageW(handle, 0x202, 0, position)


def row(i=0):
    buf = c.create_unicode_buffer(4096)
    u.SendMessageW(ctrl(121), 0x189, i, c.addressof(buf))
    return buf.value


def enter(url, key=True):
    if classic() and not u.IsWindowVisible(ctrl(103)):
        click(301)
        wait(lambda: u.IsWindowVisible(ctrl(103)))
    set_text(103, url)
    if key:
        u.PostMessageW(ctrl(103), 0x100, 13, 0)
    else:
        click(104)
    wait(lambda: not text(103))


def choose(folder=None, remember=False):
    wait(lambda: u.IsWindowVisible(ctrl(194)))
    assert u.SendMessageW(ctrl(192), 0xf0, 0, 0) == 0
    if folder is not None:
        set_text(190, str(Path(folder) / Path(text(190)).name))
    if remember:
        click(192)
        assert u.SendMessageW(ctrl(192), 0xf0, 0, 0) == 1
    click(194)


@contextmanager
def unwritable_queue(home):
    """Block atomic queue replacement without blocking ticket files."""
    queue = home / "queue.json"
    saved = queue.read_bytes()
    queue.unlink()
    queue.mkdir()
    try:
        yield
    finally:
        queue.rmdir()
        queue.write_bytes(saved)


def launch(exe, profile, onboard=True):
    assert not window(), "Close the isolated test window before running this test"
    proc = subprocess.Popen([exe], cwd=profile, env=dict(os.environ, BLOOD_DM_HOME="."))
    wait(lambda: window() and u.IsWindowVisible(window()) and ctrl(121))
    if onboard and u.IsWindowVisible(ctrl(204)):
        click(204)
        wait(lambda: u.IsWindowVisible(ctrl(161)) and not u.IsWindowVisible(ctrl(204)))
    return proc


def launch_folio(exe, profile, onboard=True):
    """Exercise the optional spacious layout through its real View command."""
    proc = launch(exe, profile, onboard)
    if classic():
        command(341)
        wait(lambda: not classic() and (u.IsWindowVisible(ctrl(103)) or u.IsWindowVisible(ctrl(194))))
    return proc


def close(proc):
    if window():
        u.PostMessageW(window(), 16, 0, 0)
    assert proc.wait(timeout=18) == 0


def capture(path, hwnd=None):
    from PIL import Image
    hwnd = hwnd or window()
    assert hwnd
    r = wt.RECT()
    u.GetWindowRect(hwnd, c.byref(r))
    width, height = r.right - r.left, r.bottom - r.top
    dc = u.GetWindowDC(hwnd)
    mem = g.CreateCompatibleDC(dc)
    bitmap = g.CreateCompatibleBitmap(dc, width, height)
    old = g.SelectObject(mem, bitmap)
    assert u.PrintWindow(hwnd, mem, 2)
    g.SelectObject(mem, old)
    raw = c.create_string_buffer(width * height * 4)
    info = (c.c_int32 * 12)(40, width, -height, (32 << 16) | 1)
    assert g.GetDIBits(mem, bitmap, 0, height, raw, info, 0)
    Image.frombytes("RGB", (width, height), raw.raw, "raw", "BGRX").save(path)
    g.DeleteObject(bitmap)
    g.DeleteDC(mem)
    u.ReleaseDC(hwnd, dc)


if __name__ == "__main__":
    import sys
    capture(sys.argv[1])
    print([(i, text(i)) for i in range(100, 134) if ctrl(i) and u.IsWindowVisible(ctrl(i))])
