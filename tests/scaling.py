"""Exercise the isolated native window at multiple sizes without changing display settings."""
import ctypes as c
from ctypes import wintypes as wt
import json
from pathlib import Path
import sys
import tempfile
import time

from repaint import pixel
from resize import bounds, point
from windows import ROOT, classic, close, command, ctrl, launch, row, u, wait, window


def resize_at(dpi, width, height):
    w = window()
    # Supply a real suggested rectangle for WM_DPICHANGED. SWP_NOSENDCHANGING
    # permits an offscreen 4K test even on a smaller physical desktop.
    rect = wt.RECT(0, 0, width, height)
    u.SendMessageW(w, 0x2e0, dpi * 65537, c.addressof(rect))
    assert u.SetWindowPos(w, 0, 0, 0, width, height, 0x414)
    right_gap = 0 if classic() else (8*dpi+48)//96
    wait(lambda: bounds(ctrl(167))[2] == width-right_gap)
    assert bounds(w) == (0, 0, width, height)


def check_desktop(dpi, width, height):
    resize_at(dpi, width, height)
    px = lambda n: (n*dpi+60)//120
    wait(lambda: bounds(ctrl(168))[3] == px(38) and bounds(ctrl(330))[1] == px(38)+px(94)+2)
    assert u.SendMessageW(ctrl(121), 0x1a1, 0, 0) == px(28)
    for ids in ((168, 170, 162, 163, 164, 165, 166, 167),
                (301, 302, 303, 304, 305, 306, 307, 308, 309, 161, 310, 311, 312, 313, 314, 315)):
        end = 0
        for i in ids:
            left, top, right, bottom = bounds(ctrl(i))
            assert u.IsWindowVisible(ctrl(i)) and end <= left < right <= width, (i, end, left, right)
            assert bottom-top >= px(37)
            end = right
        assert end == width
    assert bounds(ctrl(326))[3] <= bounds(ctrl(124))[1] and u.IsWindowVisible(ctrl(326))
    assert bounds(ctrl(121))[1] == bounds(ctrl(330))[3]
    assert 'Notes' in row()
    # A 4K window fits all default English columns, including Description.
    if width == 3840:
        assert u.PostMessageW(ctrl(330), 0x100, 39, 0)
        # A second posted command is a barrier for the asynchronous key event.
        command(301)
        wait(lambda: u.IsWindowVisible(ctrl(103)))
        assert not u.GetPropW(window(), "ScrollX"), dpi
        command(334)
        wait(lambda: u.IsWindowVisible(ctrl(301)))


def resize_column(path):
    resize_at(120, 1260, 650)
    header = ctrl(330)
    start = max(77, u.GetPropW(window(), "HeadingWidth0"))
    assert u.PostMessageW(header, 0x201, 1, point(start, 12))
    assert u.PostMessageW(header, 0x200, 1, point(start+36, 12))
    assert u.PostMessageW(header, 0x202, 0, point(start+36, 12))
    wait(lambda: json.loads(path.read_text()).get("widths") == [start+36])
    resize_at(144, 3840, 2160)
    assert u.GetPropW(window(), "Col0") == start+36
    # Simulate a return to this desktop. The entire window must be reachable.
    u.SendMessageW(window(), 0x7e, 32, point(u.GetSystemMetrics(0), u.GetSystemMetrics(1)))
    wait(lambda: bounds(window())[2] <= u.GetSystemMetrics(0))
    assert bounds(window())[3] <= u.GetSystemMetrics(1)
    return start+36


def stream(dpi, width, height):
    resize_at(dpi, width, height)
    w, close_button, status, grid = window(), ctrl(167), ctrl(124), ctrl(121)
    time.sleep(.12)
    gap = width-bounds(close_button)[2]
    low = height-bounds(status)[3]
    h = u.SendMessageW(grid, 0x1a1, 0, 0)
    # The separator spans the list and stays at this position for the whole drag.
    x, y = bounds(grid)[:2]
    sample = (x+200, y+h-1)
    normal = pixel(w, *sample)
    assert normal != 0xffffffff
    assert u.PostMessageW(w, 0xa1, 17, point(width-3, height-3))
    start = time.perf_counter()
    widths = set()
    i = flashes = samples = retries = 0
    while time.perf_counter()-start < 5:
        elapsed = time.perf_counter()-start
        if i <= 120 and elapsed >= i/120:
            pos = point(width-3+8*i, height-3+4*i)
            assert u.PostMessageW(w, 0x200 if i < 120 else 0x202, int(i < 120), pos)
            i += 1
        right = bounds(close_button)[2]+gap
        if elapsed < 1:
            widths.add(right)
        samples += 1
        color = pixel(w, *sample)
        if color == 0xffffffff:
            # GetPixel returns CLR_INVALID when the DC is replaced mid-read.
            # Reacquire it once. Every valid color still has to match.
            retries += 1
            color = pixel(w, *sample)
            assert color != 0xffffffff, "Could not sample the client surface"
        flashes += color != normal
        if (i == 121 and right == width+960 and bounds(status)[3]+low == height+480
                and bounds(w) == (0, 0, width+960, height+480)):
            break
        time.sleep(.001)
    else:
        raise AssertionError("The last mouse position was lost")
    tail = time.perf_counter()-start-1
    print("Classic" if classic() else "Modern", dpi, "DPI,", len(widths), "widths,",
          round(tail*1000), "ms tail,", flashes, "separator changes in", samples, "samples,", retries, "retries")
    assert len(widths) > 3 and tail < .5 and flashes == 0


def run(exe):
    with tempfile.TemporaryDirectory() as tmp:
        jobs = [dict(id=i, name=f"Notes {i}.pdf", state="Finished", url="", folder=tmp,
                     total=100, done=100) for i in range(1, 6)]
        path = Path(tmp, "queue.json")
        path.write_text(json.dumps(dict(folder=tmp, jobs=jobs, chosen=True, classic=True, dark=True)))
        proc = launch(exe, tmp)
        try:
            if not classic():
                command(341)
            wait(lambda: classic() and "Notes" in row())
            for dpi in (96, 120, 144, 168, 192, 240):
                check_desktop(dpi, (630*dpi+48)//96, (360*dpi+48)//96)
                check_desktop(dpi, 3840, 2160)
            saved_width = resize_column(path)
            close(proc)
            proc = launch(exe, tmp)
            wait(lambda: classic() and u.GetPropW(window(), "Col0") == saved_width)
            command(347)
            wait(lambda: not u.GetPropW(window(), "Col0"))
            for mode in (True, False):
                if mode != classic():
                    command(341)
                    wait(lambda: mode == classic())
                stream(120, 900, 550)
                stream(240, 2690, 1570)
        finally:
            close(proc)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe")
