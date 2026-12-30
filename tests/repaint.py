"""Sample the actual listbox during repaint. PrintWindow forces a fresh paint and hides flashes."""
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes as wt
import json
from pathlib import Path
import sys
import tempfile

from resize import bounds, point
from windows import ROOT, close, command, ctrl, g, launch, row, u, wait, window

g.GetPixel.argtypes = [wt.HDC, wt.INT, wt.INT]
g.GetPixel.restype = wt.DWORD
g.SetPixel.argtypes = [wt.HDC, wt.INT, wt.INT, wt.DWORD]
g.SetPixel.restype = wt.DWORD


def pixel(hwnd, x, y):
    dc = u.GetWindowDC(hwnd)
    assert dc
    try:
        return g.GetPixel(dc, x, y)
    finally:
        u.ReleaseDC(hwnd, dc)


def check_resize_paint(w, grid, height):
    # Mark empty grid space that SetWindowPos can preserve at the old size.
    # Read the actual surface without forcing a repaint via PrintWindow.
    y = 6 * height + 3
    def mark():
        dc = u.GetWindowDC(grid)
        try:
            assert g.SetPixel(dc, 31, y, 0xff00ff) == 0xff00ff
        finally:
            u.ReleaseDC(grid, dc)
        return pixel(grid, 31, y) == 0xff00ff

    for zoom in (True, False):
        # The initial layout may still be painting when the grid first appears.
        wait(mark)
        command(166)
        wait(lambda: bool(u.IsZoomed(w)) == zoom)
        wait(lambda: pixel(grid, 31, y) == pixel(grid, 32, y) != 0xffffffff)


def check(exe, classic):
    layout = "Classic" if classic else "Modern"
    with tempfile.TemporaryDirectory() as tmp:
        jobs = [dict(id=i, name=f"Notes {i}.pdf", state="Finished", url="", folder=tmp,
                     total=100, done=100) for i in range(1, 6)]
        Path(tmp, "queue.json").write_text(json.dumps(dict(
            folder=tmp, jobs=jobs, chosen=True, dark=True, neutral=False, classic=classic)))
        proc = launch(exe, tmp)
        try:
            wait(lambda: u.IsWindowVisible(ctrl(121)) and "Notes" in row())
            # An installed build may apply its setup choice on first launch.
            expected = 301 if classic else 103
            if not u.IsWindowVisible(ctrl(expected)):
                command(341)
                wait(lambda: u.IsWindowVisible(ctrl(expected)))
            grid = ctrl(121)
            height = u.SendMessageW(grid, 0x1a1, 0, 0)
            w = window()
            if classic:
                check_resize_paint(w, grid, height)
            x, y, right, bottom = bounds(w)
            width, frame_height = right-x, bottom-y

            def select(index):
                pos = point(65, index*height + height//2)
                assert u.PostMessageW(grid, 0x201, 1, pos)
                assert u.PostMessageW(grid, 0x202, 0, pos)
                wait(lambda: u.SendMessageW(grid, 0x188, 0, 0) == index)

            def line(index):
                return pixel(grid, 12, (index+1)*height-1)

            select(1)
            # Selection state can change before the previous outline is erased.
            wait(lambda: line(1) != line(0) == line(2) != 0xffffffff)
            focus, normal = line(1), line(0)
            assert 0xffffffff not in (focus, normal)

            def redraw():
                for i in range(24):
                    if i % 4 == 0:
                        # Only height changes. Visible rows keep the same coordinates.
                        target = frame_height + (16 if i % 8 == 0 else 0)
                        assert u.SetWindowPos(w, 0, 0, 0, width, target, 0x16)
                    assert u.RedrawWindow(grid, None, 0, 0x105)  # invalidate, erase, update now

            samples = flashes = 0
            with ThreadPoolExecutor(1) as pool:
                work = pool.submit(redraw)
                while not work.done():
                    samples += 1
                    # In Classic also watch the empty grid below the last job.
                    flashes += line(1) != focus or line(5 if classic else 0) != normal
                work.result()
            assert samples and not flashes, (layout, flashes, samples)
            # A real focus change must still remove the old outline.
            select(0)
            wait(lambda: line(0) == focus and line(1) == normal)
            assert u.PostMessageW(grid, 0x100, 40, 0)  # Down
            wait(lambda: line(1) == focus and line(0) == normal)
            assert u.PostMessageW(grid, 0x100, 9, 0)  # Tab
            wait(lambda: line(1) == normal)
            # At a custom width, the two layouts reuse the same status label.
            # Its blank area must match the adjacent footer without a forced paint.
            status, detail = ctrl(125), ctrl(124)
            prior = pixel(detail, 12, 5)
            assert u.SetWindowPos(w, 0, 0, 0, width-12, frame_height, 0x16)
            command(341)
            wait(lambda: u.IsWindowVisible(ctrl(103 if classic else 301)))
            wait(lambda: pixel(detail, 12, 5) == pixel(status, 12, 5) != prior)
            print(f"{layout} stayed stable for {samples} samples. Mouse, Down, Tab and layout switch passed.")
        finally:
            close(proc)


if __name__ == "__main__":
    app = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe"
    for mode in (True, False):
        check(app, mode)
