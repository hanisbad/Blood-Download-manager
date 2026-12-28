"""Drag the isolated BloodDM frame by HWND. No global input or cursor motion."""
import ctypes as c
from ctypes import wintypes as wt
from pathlib import Path
import sys
import tempfile

from windows import ROOT, classic, click, close, command, ctrl, launch, u, wait, window


def bounds(hwnd):
    r = wt.RECT()
    assert u.GetWindowRect(hwnd, c.byref(r))
    return r.left, r.top, r.right, r.bottom


def point(x, y):
    return (x & 65535) | ((y & 65535) << 16)


def grip(dx, dy):
    left, top, right, bottom = bounds(window())
    inset = (5 * u.GetDpiForWindow(window()) + 48) // 96
    x = left + inset if dx < 0 else right - inset if dx else (left + right) // 2
    y = top + (inset if dx else 2) if dy < 0 else bottom - inset if dy else (top + bottom) // 2
    return x, y


def check_hit(dx, dy, expected):
    w = window()
    x, y = grip(dx, dy)
    packed = point(x, y)
    actual = u.SendMessageW(w, 0x84, 0, packed)
    assert actual == expected, (x, y, actual, expected)
    # Parent-only WM_NCHITTEST misses controls covering Classic's top corners.
    left, top, _, _ = bounds(w)
    child = u.ChildWindowFromPointEx(w, wt.POINT(x-left, y-top), 7)
    if child and child != w:
        assert u.SendMessageW(child, 0x84, 0, packed) == -1, u.GetDlgCtrlID(child)
    return x, y


def drag(dx, dy, edge):
    w = window()
    left, top, right, bottom = bounds(w)
    x, y = check_hit(dx, dy, edge)
    close_gap = right - bounds(ctrl(167))[2]
    status_gap = bottom - bounds(ctrl(124))[3]
    assert u.PostMessageW(w, 0xa1, edge, point(x, y))
    for change in (17, -23, 0):
        new = (left + min(dx, 0) * change, top + min(dy, 0) * change,
               right + max(dx, 0) * change, bottom + max(dy, 0) * change)
        ox, oy, _, _ = bounds(w)
        mouse = point(x + dx * change - ox, y + dy * change - oy)
        assert u.PostMessageW(w, 0x200 if change else 0x202, int(bool(change)), mouse)
        # Check the outer frame and the live layout before releasing the button.
        wait(lambda: bounds(w) == new and bounds(ctrl(167))[2] == new[2] - close_gap
             and bounds(ctrl(124))[3] == new[3] - status_gap)


def exercise(compact):
    w = window()
    initial = bounds(w)
    for dx, dy, edge in [(-1, 0, 10), (1, 0, 11), (0, -1, 12), (-1, -1, 13),
                         (1, -1, 14), (0, 1, 15), (-1, 1, 16), (1, 1, 17)]:
        drag(dx, dy, edge)

    # The grip must leave the centers of caption and menu buttons clickable.
    for control in ([168, 167] if classic() else [167]):
        left, top, right, bottom = bounds(ctrl(control))
        assert u.SendMessageW(ctrl(control), 0x84, 0, point((left+right)//2, (top+bottom)//2)) == 1

    # Shrinking from the top left keeps the opposite corner fixed at minimum size.
    dpi = u.GetDpiForWindow(w)
    min_w, min_h = ((n * dpi + 48) // 96 for n in ((550, 320) if compact else (630, 360)))
    left, top, right, bottom = initial
    assert u.PostMessageW(w, 0xa1, 13, point(*grip(-1, -1)))
    assert u.PostMessageW(w, 0x200, 1, point(right-left, bottom-top))
    wait(lambda: bounds(w) == (right-min_w, bottom-min_h, right, bottom))
    assert u.PostMessageW(w, 0x1f, 0, 0)  # WM_CANCELMODE
    wait(lambda: bounds(w) == initial)
    click(166)
    wait(lambda: u.IsZoomed(w))
    for direction in [(-1, -1), (1, 1), (1, 0), (0, 1)]:
        assert u.SendMessageW(w, 0x84, 0, point(*grip(*direction))) in (1, 2)
    click(166)
    wait(lambda: not u.IsZoomed(w) and bounds(w) == initial)
    check_hit(1, 1, 17)


def escape_on_negative_coordinates():
    w = window()
    assert u.SetWindowPos(w, 0, -50, -50, 0, 0, 0x15)
    initial = bounds(w)
    x, y = check_hit(-1, -1, 13)
    assert u.PostMessageW(w, 0xa1, 13, point(x, y))
    assert u.PostMessageW(w, 0x200, 1, point(x-initial[0]-40, y-initial[1]-20))
    wait(lambda: bounds(w) == (initial[0]-40, initial[1]-20, *initial[2:]))
    assert u.PostMessageW(w, 0x100, 27, 0)
    wait(lambda: bounds(w) == initial)


def main(exe):
    with tempfile.TemporaryDirectory() as home:
        proc = launch(exe, home)
        try:
            if not classic():
                command(341)
            wait(lambda: classic() and u.IsWindowVisible(ctrl(330)))
            exercise(False)
            command(341)
            wait(lambda: not classic() and u.IsWindowVisible(ctrl(103)))
            exercise(False)
            command(133)
            wait(lambda: u.IsWindowVisible(ctrl(132)))
            exercise(True)
            escape_on_negative_coordinates()
            print("Classic, Modern and compact passed all eight drags, live layout, minimum, cancel, maximize and restore.")
        finally:
            close(proc)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe")
